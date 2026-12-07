"""Hosted mode (Vercel). MockEngine only.

Database tests run on SQLite, and also on Postgres when KIOSK_PG_TEST_URL points at a test server
(each test gets its own empty schema, dropped afterwards), e.g.
    KIOSK_PG_TEST_URL=postgresql://postgres:@127.0.0.1:5432/postgres python -m pytest tests/test_hosted.py
"""
import io
import os
import secrets
from datetime import timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.db as dbmod
import app.main as main
from app.budget import BudgetExceeded, BudgetGuard, DbResultCache, DbUsageLog
from app.catalog.db_catalog import DbCatalog
from app.catalog.yaml_file import DEFAULT_FILE, YamlCatalog
from app.cloud import check_device, device_keys, public_base_url
from app.db import Database
from app.engines.base import GenerationResult
from app.storage.db_storage import DbStorage

KEYS = "lobby:secret-1,store2:secret-2"
LOBBY = {"X-Kiosk-Device": "lobby", "X-Kiosk-Key": "secret-1"}
BODY = {"camera": {"device_id": "cam", "device_label": "USB cam", "rotation": 270, "mirror": False},
        "framing": {"debug_overlay": True}}


PG_URL = os.environ.get("KIOSK_PG_TEST_URL", "")


@pytest.fixture(params=["sqlite", "postgres"])
def any_db(request, tmp_path):
    """A fresh, empty database of each kind."""
    if request.param == "sqlite":
        yield Database(tmp_path / "t.sqlite")
        return
    if not PG_URL:
        pytest.skip("set KIOSK_PG_TEST_URL to also test on Postgres")
    import psycopg
    schema = "t_" + secrets.token_hex(6)
    with psycopg.connect(PG_URL, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in PG_URL else "?"
    yield Database(f"{PG_URL}{sep}options=-csearch_path%3D{schema}")
    with psycopg.connect(PG_URL, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")


class FakeBlobResponse:
    """What httpx.get returns for a product photo on the Blob CDN."""
    def __init__(self, url: str):
        self.url = url
        buf = io.BytesIO()
        Image.new("RGB", (600, 800), (200, 30, 30)).save(buf, "JPEG")
        self.content = buf.getvalue()

    def raise_for_status(self):
        return None


def blob_url(name: str) -> str:
    return f"https://store1.public.blob.vercel-storage.com/products/{name}-{secrets.token_hex(4)}.jpg"


def add_product(db, pid="top_women_1", **kw):
    data = {"name": "Silk blouse", "category": "top", "gender": "women", "type": "blouse",
            "photo_url": blob_url(pid)} | kw
    return DbCatalog(db).create(data, product_id=pid)


@pytest.fixture
def hosted(monkeypatch, any_db, tmp_path):
    """The API as it runs on Vercel: env set, a fresh database with one product, caches rebuilt.
    Product photos are 'downloaded' from Blob by a stand-in for httpx.get."""
    import app.catalog.db_catalog as dbcat
    monkeypatch.setattr(dbcat.httpx, "get", lambda url, **kw: FakeBlobResponse(url))
    monkeypatch.setattr(dbcat.tempfile, "gettempdir", lambda: str(tmp_path))
    add_product(any_db)
    monkeypatch.setenv("KIOSK_MODE", "cloud")
    monkeypatch.setenv("KIOSK_DEVICES", KEYS)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://kiosk.example.com")
    monkeypatch.setenv("CRON_SECRET", "cron-secret")
    monkeypatch.setattr(main, "CLOUD", True)
    monkeypatch.setattr(dbmod, "_db", any_db)
    for f in (main.service, main.storage, main.catalog):
        f.cache_clear()
    yield TestClient(main.app)
    for f in (main.service, main.storage, main.catalog):
        f.cache_clear()


def photo() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1024, 1536), (120, 110, 100)).save(buf, "JPEG")
    return buf.getvalue()


def generate(client, headers=None):
    return client.post("/api/generate", headers=headers or {}, data={"outfit": '["top_women_1"]'},
                       files={"photo": ("capture.jpg", photo(), "image/jpeg")})


# ---- device keys ----

def test_device_keys_parsed_and_checked(monkeypatch):
    monkeypatch.setenv("KIOSK_DEVICES", " lobby:secret-1 , bad, store2:secret-2,")
    assert device_keys() == {"lobby": "secret-1", "store2": "secret-2"}
    assert check_device("lobby", "secret-1") == "lobby"
    assert check_device("lobby", "secret-2") is None
    assert check_device("nobody", "x") is None and check_device(None, None) is None


def test_generate_needs_a_known_screen(hosted):
    assert generate(hosted).status_code == 401
    assert generate(hosted, {"X-Kiosk-Device": "lobby", "X-Kiosk-Key": "wrong"}).status_code == 401


def test_no_device_keys_configured_means_nobody_generates(hosted, monkeypatch):
    monkeypatch.delenv("KIOSK_DEVICES")
    assert generate(hosted, LOBBY).status_code == 401


# ---- full flow: generate -> https link -> image -> delete ----

def test_generate_stores_result_in_database_with_https_link(hosted):
    r = generate(hosted, LOBBY)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["url"] == f"https://kiosk.example.com/r/{body['token']}"
    img = hosted.get(body["image_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert hosted.get(f"/api/results/{body['token']}").status_code == 200
    assert hosted.delete(f"/api/results/{body['token']}").status_code == 204
    assert hosted.get(body["image_url"]).status_code == 404


def test_catalog_comes_from_the_products_table(hosted, any_db):
    products = hosted.get("/api/catalog", params={"section": "women"}).json()["products"]
    assert [p["id"] for p in products] == ["top_women_1"]
    p = products[0]
    assert p["image_url"].startswith("https://store1.public.blob.vercel-storage.com/")
    assert p["price"] is None and p["name"]["ru"] == "Silk blouse" and p["subtype"] == "blouse"
    r = hosted.get("/api/products/top_women_1/image", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == p["image_url"]
    assert hosted.get("/api/catalog", params={"section": "men"}).json()["products"] == []


def test_hidden_products_are_not_on_the_kiosk_or_tried_on(hosted, any_db):
    DbCatalog(any_db).update("top_women_1", {"visible": False})
    assert hosted.get("/api/catalog", params={"section": "women"}).json()["products"] == []
    assert hosted.get("/api/products/top_women_1/image").status_code == 404
    assert generate(hosted, LOBBY).status_code in (400, 404)


def test_unisex_shown_in_both_sections_in_upload_order(hosted, any_db):
    add_product(any_db, "scarf_1", category="accessories", gender="unisex", type="scarf", name=None)
    women = [p["id"] for p in hosted.get("/api/catalog", params={"section": "women"}).json()["products"]]
    men = [p["id"] for p in hosted.get("/api/catalog", params={"section": "men"}).json()["products"]]
    assert women == ["top_women_1", "scarf_1"] and men == ["scarf_1"]


def test_db_catalog_crud_and_lists(any_db):
    cat = DbCatalog(any_db)
    a = cat.create({"category": "bottom", "gender": "men", "photo_url": blob_url("a"),
                    "sizes": ["S", "M"], "colours": ["black"]})
    assert a["name"] is None and a["sizes"] == ["S", "M"] and a["colours"] == ["black"] and a["visible"]
    b = cat.update(a["id"], {"name": "Jeans", "sizes": [], "visible": False, "id": "hacked", "nope": 1})
    assert b["id"] == a["id"] and b["name"] == "Jeans" and b["sizes"] == [] and not b["visible"]
    assert [r["id"] for r in cat.list_all(gender="men")] == [a["id"]] and cat.list_all(category="top") == []
    assert cat.list_products() == []                     # hidden
    assert cat.delete(a["id"])["photo_url"] == a["photo_url"] and cat.get(a["id"]) is None
    assert cat.delete(a["id"]) is None


def test_only_blob_urls_are_downloaded():
    from app.blobstore import is_blob_url
    assert is_blob_url("https://abc.public.blob.vercel-storage.com/products/x.jpg")
    for bad in ("http://abc.public.blob.vercel-storage.com/x.jpg", "https://evil.com/x.jpg",
                "https://public.blob.vercel-storage.com.evil.com/x", "https://u:p@abc.public.blob.vercel-storage.com/x",
                "file:///etc/passwd", "", None):
        assert not is_blob_url(bad), bad


# ---- per-screen settings ----

def test_settings_saved_per_screen(hosted):
    assert hosted.put("/api/kiosk/local", json=BODY).status_code == 401
    assert hosted.put("/api/kiosk/local", json=BODY, headers=LOBBY).status_code == 200
    mine = hosted.get("/api/config", headers=LOBBY).json()
    other = hosted.get("/api/config", headers={"X-Kiosk-Device": "store2", "X-Kiosk-Key": "secret-2"}).json()
    assert mine["device"] == "lobby" and mine["camera"]["rotation"] == 270 and mine["framing"]["debug_overlay"]
    assert other["device"] == "store2" and other["camera"]["rotation"] != 270


# ---- cron ----

def test_cron_purge_needs_the_secret(hosted):
    assert hosted.get("/api/cron/purge").status_code == 404
    assert hosted.get("/api/cron/purge", headers={"Authorization": "Bearer nope"}).status_code == 404
    r = hosted.get("/api/cron/purge", headers={"Authorization": "Bearer cron-secret"})
    assert r.status_code == 200 and set(r.json()) == {"results", "cache", "captures"}


def test_cron_purge_off_on_the_local_kiosk(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "cron-secret")
    r = TestClient(main.app).get("/api/cron/purge", headers={"Authorization": "Bearer cron-secret"})
    assert r.status_code == 404


# ---- building blocks ----

def test_db_storage_expiry_and_purge(any_db):
    db = any_db
    live = DbStorage(db, "https://x.test/", ttl_hours=24)
    s = live.save(b"img", "image/jpeg")
    assert s.url == f"https://x.test/r/{s.token}"
    assert live.load(s.token) == (b"img", "image/jpeg") and live.info(s.token) is not None
    dead = DbStorage(db, "https://x.test", ttl_hours=0).save(b"old", "image/jpeg")
    assert live.load(dead.token) is None and live.info(dead.token) is None
    assert live.purge_expired() == 1 and live.load(s.token) is not None
    assert live.delete(s.token) and not live.delete(s.token)


def test_db_cache_roundtrip_and_purge(any_db):
    cache = DbResultCache(any_db)
    cache.put("k", GenerationResult(image=b"jpg", mime="image/jpeg", latency_s=12.0, engine="openai", model="m"))
    hit = cache.get("k")
    assert hit.image == b"jpg" and hit.cost_usd == 0.0 and cache.get("other") is None
    assert cache.purge(3600) == 0 and cache.purge(-1) == 1 and cache.get("k") is None


def test_db_usage_log_median_latency(any_db):
    log = DbUsageLog(any_db)
    prof = {"model": "m", "quality": "low", "size": "1024x1536"}
    for lat in (10.0, 20.0, 30.0):
        log.write(label="kiosk", profile=prof, input_images=2, cache_hit=False, status="ok",
                  res=GenerationResult(image=b"", mime="image/jpeg", latency_s=lat, engine="openai", model="m"))
    log.write(label="kiosk", profile=prof, input_images=2, cache_hit=False, res=None, status="error: X")
    assert log.typical_latency("m") == 20.0 and log.typical_latency("none") is None


def test_hosted_daily_cap_without_run_cap(any_db):
    g = BudgetGuard(any_db, None, 2, timezone(timedelta(hours=5)))
    g.check(); g.record(); g.check(); g.record()
    assert g.remaining() == 0 and g.today_count() == 2
    with pytest.raises(BudgetExceeded):
        g.record()                       # the cap holds even if check() was skipped
    assert g.today_count() == 2


def test_yaml_catalog_filters_like_the_sample_catalog():
    cat = YamlCatalog(DEFAULT_FILE, "samples/products")
    women = cat.list_products(section="women")
    assert women and all(p.section in ("women", "unisex") for p in women)
    assert cat.get_product("top_women_1").name["en"] and cat.get_product("nope") is None
    assert all(p.category == "shoes" for p in cat.list_products(category="shoes"))


def test_public_base_url_falls_back_to_vercel_domain(monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "try-on.vercel.app")
    assert public_base_url() == "https://try-on.vercel.app"


def test_health_reports_database(hosted):
    assert hosted.get("/api/health").json()["database"] == "ok"


def test_prefixed_neon_variable_is_found(monkeypatch):
    from app.cloud import database_url
    for k in ("DATABASE_URL", "POSTGRES_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STORAGE_DATABASE_URL", "postgresql://u@h/db")
    assert database_url() == "postgresql://u@h/db"


def test_tables_created_by_parallel_first_requests(any_db):
    """Two first requests on a fresh database both create the tables. On Postgres that used to fail
    one of them (UniqueViolation on pg_type_typname_nsp_index, seen on Vercel)."""
    from concurrent.futures import ThreadPoolExecutor

    def first_request(_):
        BudgetGuard(any_db, None, 20)
        DbUsageLog(any_db)
        DbResultCache(any_db)
        DbStorage(any_db, "https://x.test", 24)
        return True

    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(first_request, range(8)))


def test_config_says_hosted_and_which_screen(hosted):
    assert hosted.get("/api/config").json()["hosted"] is True
    assert hosted.get("/api/config").json()["device"] is None
    assert hosted.get("/api/config", headers=LOBBY).json()["device"] == "lobby"


# ---- one-time import ----

def test_import_products_is_idempotent(any_db, monkeypatch, tmp_path, capsys):
    from cli import import_products
    monkeypatch.setenv("DATABASE_URL", str(any_db.target))
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "test-token")
    uploads = []

    def fake_upload(pathname, data, mime):
        uploads.append((pathname, mime, len(data)))
        return blob_url(pathname.replace("/", "_"))

    args = ["--hosted", "--env-file", str(tmp_path / "none.env")]
    assert import_products.main(args + ["--dry-run"], upload=fake_upload) == 0
    assert uploads == [] and DbCatalog(any_db).list_all() == []
    assert import_products.main(args, upload=fake_upload) == 0
    first = DbCatalog(any_db).list_all()
    from app.catalog.yaml_file import load_catalog_yaml
    yaml_ids = [p.id for p in load_catalog_yaml(DEFAULT_FILE, "samples/products")[0]]   # file order
    assert first and [r["id"] for r in first] == [i for i in yaml_ids if i in {r["id"] for r in first}]
    assert all(r["photo_url"].startswith("https://") and r["type"] and r["visible"] for r in first)
    assert all(p.startswith("products/") and n > 0 for p, _, n in uploads)
    n = len(uploads)
    assert import_products.main(args, upload=fake_upload) == 0       # second run: nothing new
    assert len(uploads) == n and DbCatalog(any_db).list_all() == first
    assert "already there" in capsys.readouterr().out


def test_import_needs_the_blob_token(any_db, monkeypatch, tmp_path):
    from cli import import_products
    monkeypatch.setenv("DATABASE_URL", str(any_db.target))
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    assert import_products.main(["--hosted", "--env-file", str(tmp_path / "none.env")], upload=None) == 1
