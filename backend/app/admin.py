"""Admin panel API: one owner, one password. On the PC and hosted.

Login: the password from env ADMIN_PASSWORD, compared in constant time. After 5 wrong tries from
one address that address is locked out for 15 minutes (counted in the database, so it holds across
serverless instances). A correct login sets a session cookie: HttpOnly, SameSite=Strict (and Secure
when hosted: the PC is plain http on localhost or the shop Wi-Fi), 12 hours, signed with a key derived from ADMIN_PASSWORD (changing the password signs everyone out).
api/blob-upload.js checks the same cookie before it lets the browser upload a file to Blob.

Every admin endpoint checks the session, and also needs the header X-Admin-Request: 1 (a page on
another site cannot send it without a CORS preflight, which this server refuses), on top of
SameSite=Strict.

Where things are kept: hosted, Postgres and Vercel Blob (the browser uploads straight to Blob); on
the PC, data/store.sqlite and data/media/ (the browser uploads to POST /api/admin/upload).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator

from app.cloud import device_keys, is_cloud
from app.db import get_store_db
from app.media import is_file_url

COOKIE = "kiosk_admin"
SESSION_S = 12 * 3600
MAX_TRIES = 5
LOCK_S = 15 * 60
MIN_PASSWORD = 12
ADMIN_LOCK = 0x61646D696E          # "admin": the failed-tries count-then-update

router = APIRouter(prefix="/api/admin")


# ---- password and session ----

def _password() -> str:
    return os.environ.get("ADMIN_PASSWORD", "")


def _session_key(password: str) -> bytes:
    return hmac.new(password.encode(), b"kiosk-admin-session-v1", hashlib.sha256).digest()


def password_ok(given: str) -> bool:
    """Constant-time comparison (hashes first, so the length does not leak either)."""
    want = _password()
    a = hashlib.sha256(given.encode()).digest()
    b = hashlib.sha256(want.encode()).digest()
    return bool(want) and hmac.compare_digest(a, b)


def make_session(now: float | None = None) -> str:
    exp = int((now or time.time()) + SESSION_S)
    body = f"{exp}.{secrets.token_hex(16)}"
    sig = hmac.new(_session_key(_password()), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def session_ok(value: str | None, now: float | None = None) -> bool:
    if not value or not _password():
        return False
    parts = value.split(".")
    if len(parts) != 3 or not parts[0].isdigit():
        return False
    body = f"{parts[0]}.{parts[1]}"
    want = hmac.new(_session_key(_password()), body.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, parts[2]) and int(parts[0]) > (now or time.time())


def _client_ip(request: Request) -> str:
    # On Vercel x-real-ip / x-forwarded-for are set by the platform, not by the browser.
    ip = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return ip or (request.client.host if request.client else "unknown")


# ---- lockout (database) ----

LOCKOUT_SCHEMA = "CREATE TABLE IF NOT EXISTS admin_logins (ip TEXT PRIMARY KEY, failures INTEGER NOT NULL, locked_until TEXT)"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def locked_for(ip: str) -> int:
    """Seconds this address is still locked out (0 = may try)."""
    with get_store_db().connect() as c:
        c.create_table(LOCKOUT_SCHEMA)
        r = c.execute("SELECT locked_until FROM admin_logins WHERE ip = ?", (ip,)).fetchone()
    if not r or not r["locked_until"]:
        return 0
    left = (datetime.fromisoformat(r["locked_until"]) - _now()).total_seconds()
    return max(0, int(left) + 1) if left > 0 else 0


def record_failure(ip: str) -> int:
    """Count a wrong password; returns the lock time started (0 if not locked yet)."""
    with get_store_db().connect() as c:
        c.create_table(LOCKOUT_SCHEMA)
        c.lock(ADMIN_LOCK)
        r = c.execute("SELECT failures, locked_until FROM admin_logins WHERE ip = ?", (ip,)).fetchone()
        failures = 1
        if r and not (r["locked_until"] and datetime.fromisoformat(r["locked_until"]) <= _now()):
            failures = r["failures"] + 1
        locked = (_now() + timedelta(seconds=LOCK_S)).isoformat() if failures >= MAX_TRIES else None
        c.execute("INSERT INTO admin_logins (ip, failures, locked_until) VALUES (?, ?, ?) "
                  "ON CONFLICT (ip) DO UPDATE SET failures = excluded.failures, locked_until = excluded.locked_until",
                  (ip, 0 if locked else failures, locked))
    return LOCK_S if locked else 0


def clear_failures(ip: str) -> None:
    with get_store_db().connect() as c:
        c.create_table(LOCKOUT_SCHEMA)
        c.execute("DELETE FROM admin_logins WHERE ip = ?", (ip,))


# ---- guards ----

def same_site_request(request: Request) -> None:
    if request.headers.get("x-admin-request") != "1":
        raise HTTPException(403, "missing X-Admin-Request header")


def require_admin(request: Request) -> None:
    same_site_request(request)
    if not session_ok(request.cookies.get(COOKIE)):
        raise HTTPException(401, "not signed in")


# ---- login / logout ----

class LoginBody(BaseModel):
    password: str = Field(max_length=500)


@router.post("/login", dependencies=[Depends(same_site_request)])
def login(body: LoginBody, request: Request, response: Response) -> dict:
    if len(_password()) < MIN_PASSWORD:
        raise HTTPException(503, f"ADMIN_PASSWORD is not set (or shorter than {MIN_PASSWORD} characters)")
    ip = _client_ip(request)
    wait = locked_for(ip)
    if wait:
        raise HTTPException(429, {"message": "too many wrong passwords", "retry_after_s": wait})
    if not password_ok(body.password):
        started = record_failure(ip)
        if started:
            raise HTTPException(429, {"message": "too many wrong passwords", "retry_after_s": started})
        raise HTTPException(401, "wrong password")
    clear_failures(ip)
    response.set_cookie(COOKIE, make_session(), max_age=SESSION_S, httponly=True, secure=is_cloud(),
                        samesite="strict", path="/")
    return {"ok": True}


@router.post("/logout", dependencies=[Depends(same_site_request)])
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/", secure=is_cloud(), httponly=True, samesite="strict")
    return {"ok": True}


@router.get("/session", dependencies=[Depends(require_admin)])
def session() -> dict:
    return {"ok": True}


# ---- what the forms offer ----

def screens() -> list[str]:
    """Screen codes from KIOSK_DEVICES (never the keys)."""
    return sorted(device_keys())


@router.get("/meta", dependencies=[Depends(require_admin)])
def meta() -> dict:
    from app.main import _tab_position, rules
    slots = [{"id": s.id, "labels": s.labels} for s in sorted(rules().slots.values(), key=_tab_position)]
    return {"categories": slots, "genders": ["women", "men", "unisex"], "screens": screens(),
            "types": type_suggestions(),
            # Where uploads go, and whether they can: hosted needs the Blob store connected.
            "storage": "blob" if is_cloud() else "local",
            "blob": bool(os.environ.get("BLOB_READ_WRITE_TOKEN")) if is_cloud() else True}


def type_suggestions() -> dict[str, list[str]]:
    """Product types to suggest per category: those already used, plus the sample catalog's.
    (Accessory types like scarf, belt or watch decide where the item is worn.)"""
    from app.catalog.yaml_file import DEFAULT_FILE, load_catalog_yaml
    from app.main import rules
    out: dict[str, set[str]] = {c: set() for c in rules().slots}
    for p in load_catalog_yaml(DEFAULT_FILE, ".")[0]:
        out.setdefault(p.category, set()).add(p.subtype)
    for r in _catalog().list_all():
        if r["type"]:
            out.setdefault(r["category"], set()).add(r["type"])
    out.setdefault("accessories", set()).update(rules().subtype_worn)
    return {c: sorted(t for t in v if t) for c, v in out.items()}


# ---- products ----

def _catalog():
    from app.catalog.db_catalog import DbCatalog
    return DbCatalog(get_store_db())


def _category_ids() -> set[str]:
    from app.main import rules
    return set(rules().slots)


def _clean_list(v: list[str] | None) -> list[str]:
    out = []
    for x in v or []:
        x = str(x).strip()
        if x and x not in out:
            out.append(x[:40])
    return out[:30]


def _valid_gender(v: str | None) -> str | None:
    if v is not None and v not in ("women", "men", "unisex"):
        raise ValueError("gender must be women, men or unisex")
    return v


def _valid_blob(v: str | None) -> str | None:
    if v and not is_file_url(v):
        raise ValueError("must be an uploaded file (Vercel Blob hosted, /media/ on the PC)")
    return v or None


def _stripped(v: str | None) -> str | None:
    return (v or "").strip() or None


class ProductIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    category: str
    gender: str
    type: str | None = Field(default=None, max_length=60)
    photo_url: str
    original_photo_url: str | None = None
    colours: list[str] | None = None
    sizes: list[str] | None = None
    visible: bool = True

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        return _valid_gender(v)

    @field_validator("photo_url", "original_photo_url")
    @classmethod
    def _blob(cls, v):
        return _valid_blob(v)

    @field_validator("name", "type")
    @classmethod
    def _strip(cls, v):
        return _stripped(v)

    @field_validator("colours", "sizes")
    @classmethod
    def _lists(cls, v):
        return _clean_list(v)


class ProductPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    category: str | None = None
    gender: str | None = None
    type: str | None = Field(default=None, max_length=60)
    photo_url: str | None = None
    original_photo_url: str | None = None
    colours: list[str] | None = None
    sizes: list[str] | None = None
    visible: bool | None = None

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        return _valid_gender(v)

    @field_validator("photo_url", "original_photo_url")
    @classmethod
    def _blob(cls, v):
        return _valid_blob(v)

    @field_validator("name", "type")
    @classmethod
    def _strip(cls, v):
        return _stripped(v)

    @field_validator("colours", "sizes")
    @classmethod
    def _lists(cls, v):
        return _clean_list(v) if v is not None else v


def _check_category(category: str | None) -> None:
    if category is not None and category not in _category_ids():
        raise HTTPException(422, f"unknown category {category!r}")


def delete_files(urls: list[str | None]) -> None:
    """Delete stored files; a failure is logged, never shown as a failed delete (the row is gone)."""
    from app import media
    try:
        media.delete(urls)
    except Exception as e:                                 # noqa: BLE001
        print(f"[admin] could not delete files: {type(e).__name__}")


@router.get("/products", dependencies=[Depends(require_admin)])
def list_products(category: str | None = None, gender: str | None = None) -> dict:
    return {"products": _catalog().list_all(category=category or None, gender=gender or None)}


@router.post("/products", dependencies=[Depends(require_admin)])
def create_product(body: ProductIn) -> dict:
    _check_category(body.category)
    return _catalog().create(body.model_dump())


@router.patch("/products/{product_id}", dependencies=[Depends(require_admin)])
def update_product(product_id: str, body: ProductPatch) -> dict:
    changes = body.model_dump(exclude_unset=True)
    for k in ("category", "gender", "photo_url", "visible"):       # NOT NULL columns
        if k in changes and changes[k] is None:
            del changes[k]
    _check_category(changes.get("category"))
    cat = _catalog()
    old = cat.get(product_id)
    if old is None:
        raise HTTPException(404, "unknown product")
    new = cat.update(product_id, changes)
    kept = {new["photo_url"], new["original_photo_url"]}
    delete_files([u for u in (old["photo_url"], old["original_photo_url"]) if u and u not in kept])
    return new


@router.delete("/products/{product_id}", dependencies=[Depends(require_admin)])
def delete_product(product_id: str) -> dict:
    row = _catalog().delete(product_id)
    if row is None:
        raise HTTPException(404, "unknown product")
    delete_files([row["photo_url"], row["original_photo_url"]])
    return {"ok": True, "deleted": product_id}


# ---- ads playlist ----

def _ads():
    from app.ads import Ads
    return Ads(get_store_db())


def _check_screens(screens: list[str] | None) -> list[str]:
    """Screen codes from KIOSK_DEVICES; empty = every screen. The PC is one screen: always empty."""
    if not is_cloud():
        return []
    chosen = sorted(set(screens or []))
    unknown = set(chosen) - set(device_keys())
    if unknown:
        raise HTTPException(422, f"unknown screens: {unknown and sorted(unknown)}")
    return chosen


def _check_duration(type_: str, duration_s: float | None) -> float | None:
    from app.ads import DEFAULT_IMAGE_S, MAX_IMAGE_S, MIN_IMAGE_S
    if type_ == "video":
        return None                                   # videos play to the end
    d = DEFAULT_IMAGE_S if duration_s is None else float(duration_s)
    if not MIN_IMAGE_S <= d <= MAX_IMAGE_S:
        raise HTTPException(422, f"image duration must be {MIN_IMAGE_S:g} to {MAX_IMAGE_S:g} seconds")
    return d


class AdIn(BaseModel):
    type: str
    file_url: str
    duration_s: float | None = None
    screens: list[str] = []

    @field_validator("type")
    @classmethod
    def _type(cls, v):
        if v not in ("video", "image"):
            raise ValueError("type must be video or image")
        return v

    @field_validator("file_url")
    @classmethod
    def _blob(cls, v):
        if not is_file_url(v):
            raise ValueError("must be an uploaded file (Vercel Blob hosted, /media/ on the PC)")
        return v


class AdPatch(BaseModel):
    duration_s: float | None = None
    screens: list[str] | None = None


class AdOrder(BaseModel):
    ids: list[str] = Field(max_length=500)


@router.get("/ads", dependencies=[Depends(require_admin)])
def list_ads() -> dict:
    return {"ads": _ads().list()}


@router.post("/ads", dependencies=[Depends(require_admin)])
def create_ad(body: AdIn) -> dict:
    return _ads().create(body.type, body.file_url, _check_duration(body.type, body.duration_s), _check_screens(body.screens))


@router.patch("/ads/{ad_id}", dependencies=[Depends(require_admin)])
def update_ad(ad_id: str, body: AdPatch) -> dict:
    ads = _ads()
    ad = ads.get(ad_id)
    if ad is None:
        raise HTTPException(404, "unknown ad")
    sent = body.model_dump(exclude_unset=True)
    duration = _check_duration(ad["type"], body.duration_s) if "duration_s" in sent else None
    screens = _check_screens(body.screens) if "screens" in sent else None
    return ads.update(ad_id, duration, screens, set_duration="duration_s" in sent and ad["type"] == "image",
                      set_screens="screens" in sent)


@router.put("/ads/order", dependencies=[Depends(require_admin)])
def reorder_ads(body: AdOrder) -> dict:
    return {"ads": _ads().reorder(body.ids)}


@router.delete("/ads/{ad_id}", dependencies=[Depends(require_admin)])
def delete_ad(ad_id: str) -> dict:
    row = _ads().delete(ad_id)
    if row is None:
        raise HTTPException(404, "unknown ad")
    delete_files([row["file_url"]])
    return {"ok": True, "deleted": ad_id}


# ---- uploads on the PC (hosted: the browser uploads straight to Blob, api/blob-upload.js) ----

@router.post("/upload", dependencies=[Depends(require_admin)])
def upload(request: Request, folder: str, name: str = "file", file: UploadFile = File(...)) -> dict:
    """One product photo or ad file into data/media/. Type checked by its first bytes, size by
    counting while copying (15 MB images, 100 MB videos)."""
    if is_cloud():
        raise HTTPException(404, "Not Found")
    from app import media
    try:
        return {"url": media.save(folder, name, file.content_type or "", file.file)}
    except media.Refused as e:
        raise HTTPException(422, str(e)) from None
