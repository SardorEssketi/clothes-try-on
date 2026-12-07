"""Try-On Kiosk API. Run from backend/:  uvicorn app.main:app --port 8000"""
from __future__ import annotations

import io
import json
import os
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw
from pydantic import BaseModel

from app.budget import BudgetExceeded, GenerationService, build_service
from app.catalog import CatalogAdapter, get_catalog
from app.cloud import captures_dir, check_device, is_cloud
from app.config import path, profile, settings
from app.engines.base import OutfitItem
from app.engines.mock_engine import MockEngine
from app.engines.openai_engine import EngineError, RateLimitStop
from app.kiosk_local import KioskLocal, camera_and_framing, save_local
from app.outfit import SlotRules, get_rules
from app.privacy import install_log_redaction, purge_all, start_purger
from app.storage import StorageAdapter, get_storage

# Real OpenAI calls only when started with the explicit flag: python -m cli.serve --real
REAL = os.environ.get("KIOSK_REAL") == "1"
# Hosted (Vercel): database instead of files, a device key on every screen. See app/cloud.py.
CLOUD = is_cloud()

install_log_redaction()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Crash recovery + 24 h retention: purge now, then every few minutes. Hosted, there is no
    # long-running process: purging runs after each generation and from the daily cron instead.
    if CLOUD:
        yield
        return
    stop = start_purger(lambda: purge_all(storage(), service().cache))
    yield
    stop.set()


app = FastAPI(title="Try-On Kiosk", lifespan=lifespan)

# The phone download page is part of the frontend build (frontend/download.html -> dist/).
DIST = path("frontend/dist")
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@lru_cache
def catalog() -> CatalogAdapter:
    return get_catalog()


@lru_cache
def rules() -> SlotRules:
    return get_rules()


@lru_cache
def service() -> GenerationService:
    svc = build_service(real=REAL)
    if not svc.is_real:
        svc.engine = MockEngine(delay_s=float(settings()["kiosk"].get("mock_delay_s", 0)))
    return svc


@lru_cache
def storage() -> StorageAdapter:
    return get_storage()


_one_at_a_time = threading.Lock()


def device_of(request: Request) -> str | None:
    """The screen's device code when its X-Kiosk-Device / X-Kiosk-Key headers match KIOSK_DEVICES."""
    return check_device(request.headers.get("x-kiosk-device"), request.headers.get("x-kiosk-key"))


def require_device(request: Request) -> str | None:
    """Hosted: only known screens may generate (each call can cost money) or change settings.
    The local kiosk has no keys: its API is on this machine (or the store Wi-Fi with --lan)."""
    if not CLOUD:
        return None
    device = device_of(request)
    if device is None:
        raise HTTPException(401, "unknown screen: open the kiosk with its device link")
    return device


def max_items() -> int:
    return int(profile()["max_items"])


@app.get("/api/health")
def health() -> dict:
    s = settings()
    out = {"ok": True, "engine": "openai" if REAL else "mock", "profile": s["profile"], "hosted": CLOUD}
    if CLOUD:
        out["database"] = _database_status()
    return out


def _database_status() -> str:
    """Hosted: "ok", or what is wrong, without the connection string or any secret."""
    from app.db import get_db
    try:
        with get_db().connect() as c:
            c.execute("SELECT 1")
        return "ok"
    except RuntimeError as e:                 # no DATABASE_URL: the message says what to set
        return f"missing: {e}"
    except Exception as e:
        return f"error: {type(e).__name__}"


def _tab_position(slot) -> tuple[int, int]:
    order = settings()["kiosk"].get("tab_order") or []
    return (order.index(slot.id) if slot.id in order else len(order), slot.layer)


def expected_generation_s() -> float:
    """How long a generation usually takes, for the estimated progress bar: the median of recent
    real runs with this model; the mock delay on the mock engine; 20 s before any real run."""
    if not REAL:
        return float(settings()["kiosk"].get("mock_delay_s", 4)) or 1.0
    t = service().log.typical_latency(profile()["model"])
    return round(t, 1) if t else 20.0


@app.get("/api/config")
def kiosk_config(request: Request) -> dict:
    """Everything the UI needs that comes from config: slots, languages, limits."""
    s = settings()
    device = device_of(request) if CLOUD else None
    return {
        "languages": s["kiosk"]["languages"],
        "default_language": s["kiosk"]["default_language"],
        "idle_reset_s": s["kiosk"]["idle_reset_s"],
        "currency": s["kiosk"]["currency"],
        "countdown_s": s["kiosk"].get("countdown_s", 3),
        **camera_and_framing(device),
        "device": device,
        "expected_generation_s": expected_generation_s(),
        "engine": "openai" if REAL else "mock",
        "hosted": CLOUD,
        "max_items": max_items(),
        "slots": [
            {"id": sl.id, "labels": sl.labels, "max_items": sl.max_items,
             "layer": sl.layer, "conflicts": sorted(rules().conflicts_of(sl.id))}
            for sl in sorted(rules().slots.values(), key=_tab_position)
        ],
    }


@app.get("/api/playlist")
def playlist(request: Request) -> dict:
    """The ads this screen plays while nobody is using it, in order. The kiosk fetches it with its
    settings and products about once a minute. Hosted: per screen (device key required). The PC is
    one screen and plays every ad."""
    from app.ads import Ads
    from app.db import get_store_db
    ads = Ads(get_store_db())
    if CLOUD:
        screen = require_device(request)
        chosen = ads.for_screen(screen)
    else:
        screen, chosen = "pc", ads.list()
    items = [{"id": a["id"], "type": a["type"], "url": a["file_url"], "duration_s": a["duration_s"]} for a in chosen]
    return {"screen": screen, "items": items}


@app.get("/media/{name:path}")
def media_file(name: str):
    """PC: uploaded product photos and ad files (data/media/). Names never change, so they may be
    cached for good; video seeking works (range requests)."""
    from app.media import local_path
    f = None if CLOUD else local_path("/media/" + name)
    if f is None:
        raise HTTPException(404, "Not Found")
    return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"})


from app.admin import router as admin_router  # noqa: E402

app.include_router(admin_router)


@app.put("/api/kiosk/local")
def kiosk_local(body: KioskLocal, request: Request) -> dict:
    """Saved from the hidden settings screen. Only the kiosk machine itself may change it: with
    --lan the API is reachable from the Wi-Fi, and nobody there should be able to touch the camera.
    Hosted: saved for the screen whose device key came with the request."""
    if CLOUD:
        return save_local(body, require_device(request))
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(403, "settings can only be changed on the kiosk itself")
    return save_local(body)


@app.get("/api/catalog")
def list_catalog(section: str | None = Query(None, pattern="^(men|women|unisex)$")) -> dict:
    """Products for a section, plus which slots have any (tabs for empty slots are hidden).
    Products without an image yet are left out: they cannot be shown or tried on."""
    items = [p for p in catalog().list_products(section=section) if catalog().has_image(p)]
    return {
        "products": [p.to_dict() | {"image_url": catalog().image_url(p)} for p in items],
        "slots_with_products": sorted({p.category for p in items}),
    }


@app.get("/api/products/{product_id}/image")
def product_image(product_id: str):
    p = catalog().get_product(product_id)
    if p is None:
        raise HTTPException(404, "unknown product")
    if CLOUD:                                  # hosted: the photo is on the Blob CDN
        if not catalog().has_image(p):
            raise HTTPException(404, "no image")
        return RedirectResponse(catalog().image_url(p), status_code=307)
    f = catalog().image_file(p)
    if f is not None:
        # Hosted: let the CDN keep product images, so they are not served by the function each time.
        return FileResponse(f, headers={"Cache-Control": "public, max-age=3600, s-maxage=86400"} if CLOUD else None)
    return Response(_placeholder(p.category, p.name.get("en", p.id)), media_type="image/png")


def _placeholder(slot: str, label: str) -> bytes:
    img = Image.new("RGB", (600, 600), (232, 228, 222))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, 579, 579], outline=(180, 172, 160), width=4)
    d.text((48, 260), slot.upper(), fill=(90, 84, 76))
    d.text((48, 300), label[:40], fill=(90, 84, 76))
    d.text((48, 340), "image missing", fill=(150, 140, 130))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class OutfitAdd(BaseModel):
    outfit: list[str]
    product_id: str


class OutfitRemove(BaseModel):
    outfit: list[str]
    product_id: str


def _load(ids: list[str]):
    out = []
    for i in ids:
        p = catalog().get_product(i)
        if p is None:
            raise HTTPException(404, f"unknown product {i}")
        out.append(p)
    return out


@app.post("/api/outfit/add")
def outfit_add(body: OutfitAdd) -> dict:
    """Apply slot rules. Returns the new outfit (ids) and notice codes for the UI."""
    product = _load([body.product_id])[0]
    new, notices = rules().add(_load(body.outfit), product, max_items())
    return {"outfit": [p.id for p in new], "notices": [n.to_dict() for n in notices]}


@app.post("/api/outfit/remove")
def outfit_remove(body: OutfitRemove) -> dict:
    return {"outfit": [p.id for p in rules().remove(_load(body.outfit), body.product_id)], "notices": []}


@app.post("/api/generate")
def generate(request: Request, photo: UploadFile = File(...), outfit: str = Form(...)) -> dict:
    """One try-on. The captured photo is written to a temp file only for the call, then deleted."""
    require_device(request)
    try:
        ids = json.loads(outfit)
        assert isinstance(ids, list) and all(isinstance(i, str) for i in ids)
    except (ValueError, AssertionError):
        raise HTTPException(400, "outfit must be a JSON list of product ids")
    products = _load(ids)
    errors = rules().validate(products, max_items())
    if errors:
        raise HTTPException(400, "; ".join(errors))
    try:
        items = [OutfitItem(product_id=p.id, name=p.name.get("en") or p.subtype or p.category, slot=p.category,
                            subtype=p.subtype, worn=rules().worn(p), image=catalog().image_file(p))
                 for p in rules().layered(products)]
    except httpx.HTTPError:                    # hosted: a product photo could not be downloaded from Blob
        raise HTTPException(502, "a product photo could not be loaded")
    if any(i.image is None for i in items):
        raise HTTPException(400, "a selected product has no image")

    captures = captures_dir()
    captures.mkdir(parents=True, exist_ok=True)
    capture = captures / f"{secrets.token_hex(8)}.jpg"
    try:
        capture.write_bytes(photo.file.read())
        with _one_at_a_time:                     # one generation at a time
            out = service().generate(capture, items, label="kiosk")
    except BudgetExceeded as e:
        raise HTTPException(429, str(e))
    except RateLimitStop:
        raise HTTPException(503, "rate limited by the image provider")
    except EngineError as e:
        raise HTTPException(502, str(e))
    finally:
        capture.unlink(missing_ok=True)          # never keep the visitor's photo

    stored = storage().save(out.result.image, out.result.mime)
    if CLOUD:
        _purge_quietly()
    return {"token": stored.token, "url": stored.url, "image_url": f"/r/{stored.token}/image",
            "expires_at": stored.expires_at.isoformat(), "latency_s": round(out.result.latency_s, 2),
            "engine": out.result.engine, "attempts": out.attempts}


def _purge_quietly() -> None:
    try:
        purge_all(storage(), service().cache)
    except Exception as e:                     # never fail a visitor's result over housekeeping
        import logging
        logging.getLogger("kiosk.privacy").warning("privacy purge failed: %s", type(e).__name__)


@app.get("/api/cron/purge")
def cron_purge(request: Request) -> dict:
    """Hosted: Vercel's daily cron (vercel.json) deletes expired results and old cache entries.
    Vercel sends `Authorization: Bearer <CRON_SECRET>`; without CRON_SECRET set, this does nothing."""
    secret = os.environ.get("CRON_SECRET", "")
    sent = request.headers.get("authorization", "")
    if not CLOUD or not secret or not secrets.compare_digest(sent.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(404)
    return purge_all(storage(), service().cache)


# ---- visitor's result: download page (QR target), image, details, delete now ----
# Every response: not cached, not indexed, no referrer leaks the link.
PRIVATE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer",
           "X-Content-Type-Options": "nosniff"}
PAGE_CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")


@app.get("/r/{token}")
def result_page(token: str):
    """The page the QR code opens on the visitor's phone (uz/ru/en). 404 when expired or unknown;
    the same page then says the link has expired."""
    page = DIST / "download.html"
    html = page.read_text(encoding="utf-8") if page.exists() else (
        "<!doctype html><meta charset=utf-8><p>Download page not built: run <code>npm run build</code> in frontend/.")
    status = 200 if storage().info(token) else 404
    return HTMLResponse(html, status_code=status, headers=PRIVATE | {"Content-Security-Policy": PAGE_CSP})


@app.get("/r/{token}/image")
def result_image(token: str, download: bool = False):
    found = storage().load(token)
    if found is None:
        raise HTTPException(404, "This link has expired or does not exist.", headers=PRIVATE)
    data, mime = found
    headers = dict(PRIVATE)
    if download:
        ext = {"image/png": "png", "image/webp": "webp"}.get(mime, "jpg")
        headers["Content-Disposition"] = f'attachment; filename="try-on-{datetime.now():%Y-%m-%d}.{ext}"'
    return Response(data, media_type=mime, headers=headers)


@app.get("/api/results/{token}")
def result_info(token: str) -> Response:
    info = storage().info(token)
    if info is None:
        raise HTTPException(404, "expired", headers=PRIVATE)
    body = json.dumps({"expires_at": info.expires_at.isoformat()})
    return Response(body, media_type="application/json", headers=PRIVATE)


@app.delete("/api/results/{token}")
def result_delete(token: str) -> Response:
    """The visitor's "Delete now": removes the image at once; the link stops working."""
    storage().delete(token)
    return Response(status_code=204, headers=PRIVATE)


@app.get("/api/dev/test-photo/{name}")
def dev_test_photo(name: str):
    """Dev only, MockEngine only: a sample person photo for machines without a camera."""
    if REAL or name not in {"man", "woman"}:
        raise HTTPException(404)
    f = path("samples/people") / f"{name}.jpg"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})
