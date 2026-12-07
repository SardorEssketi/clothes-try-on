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


@pytest.fixture
def hosted(monkeypatch, any_db):
    """The API as it runs on Vercel: env set, database = a fresh SQLite file, caches rebuilt."""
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


def test_catalog_comes_from_yaml_without_seeding(hosted):
    products = hosted.get("/api/catalog", params={"section": "women"}).json()["products"]
    assert any(p["id"] == "top_women_1" for p in products)
    r = hosted.get("/api/products/top_women_1/image")
    assert r.status_code == 200 and "s-maxage" in r.headers["cache-control"]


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
