"""Milestone 4: download page, 24 h deletion, nothing sensitive in logs."""
import io
import logging
import os
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.budget.guard import ResultCache
from app.privacy import RedactTokens, purge_captures, redact
from app.storage.lan import LanStorage


def jpeg() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (64, 96), (200, 150, 120)).save(b, "JPEG")
    return b.getvalue()


def age(f, seconds):
    t = time.time() - seconds
    os.utime(f, (t, t))


# ---- storage: 24 h links, delete now, crash leftovers ----

def test_link_works_then_delete_now_removes_it(tmp_path):
    st = LanStorage(tmp_path / "res", tmp_path / "db.sqlite", 8000, 24)
    r = st.save(jpeg(), "image/jpeg")
    assert st.info(r.token) and st.load(r.token)
    assert st.delete(r.token) is True
    assert st.info(r.token) is None and st.load(r.token) is None
    assert not any((tmp_path / "res").iterdir())


def test_expired_result_is_unreachable_and_purged(tmp_path):
    st = LanStorage(tmp_path / "res", tmp_path / "db.sqlite", 8000, 0)    # expires at once
    r = st.save(jpeg(), "image/jpeg")
    assert st.load(r.token) is None and st.info(r.token) is None
    assert st.purge_expired() == 1
    assert not any((tmp_path / "res").iterdir())


def test_stray_files_removed_after_grace_only(tmp_path):
    st = LanStorage(tmp_path / "res", tmp_path / "db.sqlite", 8000, 24)
    live = st.save(jpeg(), "image/jpeg")
    old, fresh = tmp_path / "res" / "old.jpg", tmp_path / "res" / "fresh.jpg"
    old.write_bytes(b"x"); fresh.write_bytes(b"x"); age(old, 3600)
    assert st.purge_expired() == 1
    assert not old.exists() and fresh.exists() and st.load(live.token)   # live link untouched


def test_cache_and_captures_purged_by_age(tmp_path):
    cache = ResultCache(tmp_path / "cache")
    a, b = tmp_path / "cache" / "a.jpg", tmp_path / "cache" / "b.jpg"
    a.write_bytes(b"x"); b.write_bytes(b"x"); age(a, 25 * 3600)
    assert cache.purge(24 * 3600) == 1 and not a.exists() and b.exists()


def test_leftover_captures_purged(monkeypatch, tmp_path):
    import app.privacy as pv
    monkeypatch.setattr(pv, "captures_dir", lambda: tmp_path / "data" / "captures")
    d = tmp_path / "data" / "captures"; d.mkdir(parents=True)
    (d / "old.jpg").write_bytes(b"x"); age(d / "old.jpg", 600); (d / "new.jpg").write_bytes(b"x")
    assert purge_captures(300) == 1 and (d / "new.jpg").exists()


# ---- logs ----

def test_tokens_are_redacted_from_access_log_lines():
    tok = "Abc_123-xyzLONGTOKEN"
    assert redact(f'GET /r/{tok}?l=ru HTTP/1.1') == "GET /r/<token>?l=ru HTTP/1.1"
    assert redact(f"/r/{tok}/image?download=1") == "/r/<token>/image?download=1"
    assert redact(f"DELETE /api/results/{tok}") == "DELETE /api/results/<token>"
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", f"/r/{tok}", "1.1", 200), None)
    RedactTokens().filter(rec)
    assert tok not in rec.getMessage() and "/r/<token>" in rec.getMessage()


# ---- API: download page, image, delete now, headers ----

def test_download_page_flow_and_no_sensitive_logs(monkeypatch, caplog):
    import app.main as m
    from app.engines.mock_engine import MockEngine
    m.service.cache_clear()
    monkeypatch.setattr(m, "REAL", False)
    m.service().engine = MockEngine()
    client = TestClient(m.app)
    caplog.set_level(logging.DEBUG)

    r = client.post("/api/generate", files={"photo": ("p.jpg", jpeg(), "image/jpeg")},
                    data={"outfit": '["top_men_1"]'})
    assert r.status_code == 200, r.text
    body = r.json()
    tok = body["token"]
    assert body["image_url"] == f"/r/{tok}/image"

    page = client.get(f"/r/{tok}")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    for h, v in {"cache-control": "no-store", "x-robots-tag": "noindex, nofollow", "referrer-policy": "no-referrer"}.items():
        assert page.headers[h] == v
    assert "default-src 'self'" in page.headers["content-security-policy"]

    info = client.get(f"/api/results/{tok}")
    assert info.status_code == 200 and "expires_at" in info.json() and info.headers["cache-control"] == "no-store"
    img = client.get(f"/r/{tok}/image?download=1")
    assert img.status_code == 200 and img.headers["content-disposition"].startswith("attachment;")

    assert client.delete(f"/api/results/{tok}").status_code == 204
    assert client.get(f"/r/{tok}").status_code == 404          # page then says "expired"
    assert client.get(f"/r/{tok}/image").status_code == 404
    assert client.get(f"/api/results/{tok}").status_code == 404

    # Server-side log lines only (the test's own HTTP client logs its request URLs).
    text = " | ".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert tok not in text                                       # links never logged
    assert "/9j/" not in text and "\xff\xd8" not in text          # no image data (base64 / raw JPEG)


def test_purge_runs_when_the_server_starts(monkeypatch):
    import app.main as m
    calls = []
    monkeypatch.setattr(m, "purge_all", lambda *a: calls.append(1) or {})
    with TestClient(m.app):                      # runs the startup (lifespan)
        for _ in range(50):
            if calls:
                break
            time.sleep(0.02)
    assert calls, "startup purge did not run"
