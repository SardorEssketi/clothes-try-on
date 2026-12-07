"""Admin panel API (hosted only): login, lockout, session, products, Blob token function.

Runs on SQLite, and on Postgres too when KIOSK_PG_TEST_URL is set (see test_hosted.py).
No real Blob calls: deleting files is replaced by a recorder.
"""
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.admin as admin
import app.db as dbmod
import app.main as main
from app.catalog.db_catalog import DbCatalog
from tests.test_hosted import KEYS, add_product, any_db, blob_url  # noqa: F401  (fixture)

PASSWORD = "correct horse battery staple"
H = {"X-Admin-Request": "1"}
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def deleted(monkeypatch):
    """Blob files the API asked to delete."""
    calls: list[str] = []
    import app.blobstore as blobstore
    monkeypatch.setattr(blobstore, "delete", lambda urls: calls.extend(u for u in urls if u) or len(calls))
    return calls


@pytest.fixture
def api(monkeypatch, any_db, deleted):
    monkeypatch.setenv("KIOSK_MODE", "cloud")
    monkeypatch.setenv("KIOSK_DEVICES", KEYS)
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setattr(main, "CLOUD", True)
    monkeypatch.setattr(dbmod, "_db", any_db)
    for f in (main.service, main.storage, main.catalog):
        f.cache_clear()
    yield TestClient(main.app, base_url="https://testserver")
    for f in (main.service, main.storage, main.catalog):
        f.cache_clear()


def login(client, password=PASSWORD, ip="1.2.3.4"):
    return client.post("/api/admin/login", json={"password": password}, headers=H | {"X-Real-IP": ip})


def signed_in(client):
    assert login(client).status_code == 200
    return client


NEW = {"name": "Linen shirt", "category": "top", "gender": "men", "type": "shirt",
       "photo_url": "https://s1.public.blob.vercel-storage.com/products/a-x1.jpg",
       "original_photo_url": "https://s1.public.blob.vercel-storage.com/products/a-orig-x1.jpg",
       "sizes": ["M", "L", "M", " "], "colours": ["white"]}


# ---- local mode: nothing there ----

def test_admin_api_does_not_exist_on_the_pc(monkeypatch):
    monkeypatch.delenv("KIOSK_MODE", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    c = TestClient(main.app, base_url="https://testserver")
    assert c.post("/api/admin/login", json={"password": PASSWORD}, headers=H).status_code == 404
    assert c.get("/api/admin/products", headers=H).status_code == 404


# ---- login ----

def test_every_admin_endpoint_needs_a_session(api):
    for method, url in [("get", "/api/admin/session"), ("get", "/api/admin/meta"), ("get", "/api/admin/products"),
                        ("post", "/api/admin/products"), ("patch", "/api/admin/products/x"),
                        ("delete", "/api/admin/products/x")]:
        assert getattr(api, method)(url, headers=H).status_code == 401, url


def test_login_sets_a_strict_httponly_secure_cookie(api):
    r = login(api)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie and "max-age=43200" in cookie
    assert PASSWORD not in r.headers["set-cookie"]
    assert api.get("/api/admin/session", headers=H).status_code == 200


def test_header_required_even_with_a_session(api):
    signed_in(api)
    assert api.get("/api/admin/products").status_code == 403
    assert api.post("/api/admin/login", json={"password": PASSWORD}).status_code == 403


def test_wrong_password_and_lockout_after_five(api):
    for _ in range(4):
        assert login(api, "nope").status_code == 401
    r = login(api, "nope")                                    # 5th wrong try locks
    assert r.status_code == 429 and r.json()["detail"]["retry_after_s"] > 800
    assert login(api).status_code == 429                      # even the right password, while locked
    assert login(api, ip="5.6.7.8").status_code == 200        # another address is not locked


def test_lockout_ends_and_success_resets_the_count(api, monkeypatch):
    for _ in range(4):
        login(api, "nope")
    assert login(api).status_code == 200                      # resets
    for _ in range(4):
        assert login(api, "nope").status_code == 401          # 4 more allowed again
    assert login(api, "nope").status_code == 429
    later = admin._now() + admin.timedelta(seconds=admin.LOCK_S + 5)
    monkeypatch.setattr(admin, "_now", lambda: later)
    assert login(api).status_code == 200


def test_no_or_short_password_means_no_login(api, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD")
    assert login(api, "").status_code == 503
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    assert login(api, "short").status_code == 503


def test_logout_and_password_change_end_the_session(api, monkeypatch):
    signed_in(api)
    api.post("/api/admin/logout", headers=H)
    assert api.get("/api/admin/session", headers=H).status_code == 401
    signed_in(api)
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD + " changed")
    assert api.get("/api/admin/session", headers=H).status_code == 401


def test_session_values(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    s = admin.make_session()
    assert admin.session_ok(s)
    assert not admin.session_ok(s, now=time.time() + admin.SESSION_S + 1)     # expired
    exp, nonce, sig = s.split(".")
    assert not admin.session_ok(f"{int(exp) + 999}.{nonce}.{sig}")             # tampered expiry
    assert not admin.session_ok(f"{exp}.{nonce}.{'0' * len(sig)}")
    for bad in ("", "x", "a.b.c", None):
        assert not admin.session_ok(bad)


# ---- products ----

def test_meta_lists_categories_genders_and_screen_codes_only(api):
    m = signed_in(api).get("/api/admin/meta", headers=H).json()
    assert {c["id"] for c in m["categories"]} >= {"top", "bottom", "shoes", "accessories"}
    assert m["genders"] == ["women", "men", "unisex"] and m["screens"] == ["lobby", "store2"]
    assert "secret" not in json.dumps(m)


def test_product_create_list_filter_edit_hide(api):
    signed_in(api)
    r = api.post("/api/admin/products", json=NEW, headers=H)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["sizes"] == ["M", "L"] and p["visible"] and p["type"] == "shirt"
    assert [x["id"] for x in api.get("/api/admin/products", params={"gender": "men"}, headers=H).json()["products"]] == [p["id"]]
    assert api.get("/api/admin/products", params={"category": "shoes"}, headers=H).json()["products"] == []
    kiosk = api.get("/api/catalog", params={"section": "men"}).json()["products"]
    assert [k["id"] for k in kiosk] == [p["id"]]
    r = api.patch(f"/api/admin/products/{p['id']}", json={"visible": False, "name": "  "}, headers=H)
    assert r.json()["visible"] is False and r.json()["name"] is None
    assert api.get("/api/catalog", params={"section": "men"}).json()["products"] == []


def test_product_validation(api):
    signed_in(api)
    for bad in ({"category": "hats"}, {"gender": "kids"}, {"photo_url": "https://evil.com/x.jpg"},
                {"original_photo_url": "http://s1.public.blob.vercel-storage.com/x.jpg"}, {"name": "x" * 121}):
        assert api.post("/api/admin/products", json=NEW | bad, headers=H).status_code == 422, bad
    pid = api.post("/api/admin/products", json=NEW, headers=H).json()["id"]
    assert api.patch(f"/api/admin/products/{pid}", json={"category": "hats"}, headers=H).status_code == 422
    assert api.patch(f"/api/admin/products/{pid}", json={"category": None}, headers=H).json()["category"] == "top"
    assert api.patch("/api/admin/products/none", json={"name": "x"}, headers=H).status_code == 404


def test_replacing_the_photo_deletes_the_old_files(api, deleted):
    signed_in(api)
    p = api.post("/api/admin/products", json=NEW, headers=H).json()
    new_photo = "https://s1.public.blob.vercel-storage.com/products/a-x2.jpg"
    api.patch(f"/api/admin/products/{p['id']}", json={"photo_url": new_photo}, headers=H)
    assert deleted == [NEW["photo_url"]]                     # the original stays: still used
    api.patch(f"/api/admin/products/{p['id']}", json={"name": "Renamed"}, headers=H)
    assert deleted == [NEW["photo_url"]]


def test_delete_removes_row_and_both_files(api, deleted):
    signed_in(api)
    p = api.post("/api/admin/products", json=NEW, headers=H).json()
    assert api.delete(f"/api/admin/products/{p['id']}", headers=H).json()["deleted"] == p["id"]
    assert sorted(deleted) == sorted([NEW["photo_url"], NEW["original_photo_url"]])
    assert api.get("/api/admin/products", headers=H).json()["products"] == []
    assert api.delete(f"/api/admin/products/{p['id']}", headers=H).status_code == 404


def test_delete_still_succeeds_when_blob_fails(api, monkeypatch):
    import app.blobstore as blobstore

    def boom(urls):
        raise RuntimeError("blob down")
    monkeypatch.setattr(blobstore, "delete", boom)
    signed_in(api)
    p = api.post("/api/admin/products", json=NEW, headers=H).json()
    assert api.delete(f"/api/admin/products/{p['id']}", headers=H).status_code == 200


def test_upload_order_is_creation_order(api):
    signed_in(api)
    ids = [api.post("/api/admin/products", json=NEW | {"name": f"n{i}"}, headers=H).json()["id"] for i in range(3)]
    assert [p["id"] for p in api.get("/api/admin/products", headers=H).json()["products"]] == ids


# ---- the Node.js upload-token function shares the session ----

NODE_CHECK = r"""
const [mod, cookie, pathname, header] = process.argv.slice(1)
const { POST } = await import(mod)
const req = (p, h) => new Request('https://x.test/api/blob-upload', { method: 'POST',
  headers: { cookie: `kiosk_admin=${cookie}`, 'content-type': 'application/json', ...(h ? { 'x-admin-request': '1' } : {}) },
  body: JSON.stringify({ type: 'blob.generate-client-token', payload: { pathname: p, clientPayload: null, multipart: false } }) })
const r = await POST(req(pathname, header === '1'))
const body = await r.json()
console.log(JSON.stringify({ status: r.status, token: Boolean(body.clientToken), error: body.error ?? null }))
"""


def run_node(cookie: str, pathname: str, header: bool = True, password: str = PASSWORD) -> dict:
    node = shutil.which("node")
    if not node or not (ROOT / "node_modules" / "@vercel" / "blob").exists():
        pytest.skip("node and the root node_modules (npm ci) are needed")
    mod = (ROOT / "api" / "blob-upload.js").as_uri()
    env = {"ADMIN_PASSWORD": password, "BLOB_READ_WRITE_TOKEN": "vercel_blob_rw_teststore_" + "a" * 30,
           "PATH": str(Path(node).parent), "SYSTEMROOT": "C:\\Windows"}
    out = subprocess.run([node, "--input-type=module", "-e", NODE_CHECK, mod, cookie, pathname, "1" if header else "0"],
                         capture_output=True, text=True, env=env, timeout=60, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_node_upload_function_accepts_a_python_session(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    s = admin.make_session()
    assert run_node(s, "products/shirt.jpg") == {"status": 200, "token": True, "error": None}
    assert run_node(s, "ads/spring.mp4")["token"]


def test_node_upload_function_refuses(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    s = admin.make_session()
    assert run_node("1.2.3", "products/x.jpg")["status"] == 401                  # forged
    assert run_node(s, "products/x.jpg", header=False)["status"] == 401          # no header
    assert run_node(s, "products/x.jpg", password="another password!")["status"] == 401
    assert run_node(s, "secrets/x.jpg")["status"] == 400                          # wrong folder
    assert run_node(s, "products/../x.jpg")["status"] == 400


# ---- ads ----

VIDEO = "https://s1.public.blob.vercel-storage.com/ads/spring-x1.mp4"
IMAGE = "https://s1.public.blob.vercel-storage.com/ads/sale-x1.jpg"
LOBBY = {"X-Kiosk-Device": "lobby", "X-Kiosk-Key": "secret-1"}
STORE2 = {"X-Kiosk-Device": "store2", "X-Kiosk-Key": "secret-2"}


def add_ad(api, **kw):
    r = api.post("/api/admin/ads", json={"type": "image", "file_url": IMAGE} | kw, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def test_ads_need_a_session(api):
    for method, url in [("get", "/api/admin/ads"), ("post", "/api/admin/ads"), ("patch", "/api/admin/ads/x"),
                        ("put", "/api/admin/ads/order"), ("delete", "/api/admin/ads/x")]:
        assert getattr(api, method)(url, headers=H).status_code == 401, url


def test_ad_create_defaults_and_validation(api):
    signed_in(api)
    img = add_ad(api)
    vid = add_ad(api, type="video", file_url=VIDEO, duration_s=99)
    assert img["duration_s"] == 8 and img["screens"] == [] and img["position"] == 0
    assert vid["duration_s"] is None and vid["position"] == 1          # videos play to the end
    for bad in ({"type": "gif"}, {"file_url": "https://evil.com/a.jpg"}, {"duration_s": 1},
                {"duration_s": 301}, {"screens": ["nope"]}):
        assert api.post("/api/admin/ads", json={"type": "image", "file_url": IMAGE} | bad, headers=H).status_code == 422, bad


def test_ad_edit_duration_and_screens(api):
    signed_in(api)
    img = add_ad(api)
    vid = add_ad(api, type="video", file_url=VIDEO)
    r = api.patch(f"/api/admin/ads/{img['id']}", json={"duration_s": 12.5, "screens": ["store2", "lobby", "lobby"]}, headers=H)
    assert r.json()["duration_s"] == 12.5 and r.json()["screens"] == ["lobby", "store2"]
    assert api.patch(f"/api/admin/ads/{img['id']}", json={"screens": []}, headers=H).json()["screens"] == []
    assert api.patch(f"/api/admin/ads/{vid['id']}", json={"duration_s": 5}, headers=H).json()["duration_s"] is None
    assert api.patch(f"/api/admin/ads/{img['id']}", json={"duration_s": 0.5}, headers=H).status_code == 422
    assert api.patch("/api/admin/ads/none", json={"duration_s": 5}, headers=H).status_code == 404


def test_ad_reorder(api):
    signed_in(api)
    a, b, c = (add_ad(api)["id"] for _ in range(3))
    r = api.put("/api/admin/ads/order", json={"ids": [c, a, "ghost"]}, headers=H)
    assert [x["id"] for x in r.json()["ads"]] == [c, a, b]
    assert [x["position"] for x in api.get("/api/admin/ads", headers=H).json()["ads"]] == [0, 1, 2]


def test_ad_delete_removes_file(api, deleted):
    signed_in(api)
    ad = add_ad(api, type="video", file_url=VIDEO)
    assert api.delete(f"/api/admin/ads/{ad['id']}", headers=H).status_code == 200
    assert deleted == [VIDEO] and api.get("/api/admin/ads", headers=H).json()["ads"] == []
    assert api.delete(f"/api/admin/ads/{ad['id']}", headers=H).status_code == 404


def test_each_screen_gets_its_own_playlist(api):
    signed_in(api)
    everywhere = add_ad(api)
    lobby_only = add_ad(api, type="video", file_url=VIDEO, screens=["lobby"])
    assert api.get("/api/playlist").status_code == 401                       # no screen key
    lobby = api.get("/api/playlist", headers=LOBBY).json()
    other = api.get("/api/playlist", headers=STORE2).json()
    assert [i["id"] for i in lobby["items"]] == [everywhere["id"], lobby_only["id"]]
    assert [i["id"] for i in other["items"]] == [everywhere["id"]]
    assert lobby["items"][1] == {"id": lobby_only["id"], "type": "video", "url": VIDEO, "duration_s": None}


def test_playlist_does_not_exist_on_the_pc(monkeypatch):
    monkeypatch.setattr(main, "CLOUD", False)
    assert TestClient(main.app).get("/api/playlist", headers=LOBBY).status_code == 404


def test_parallel_ad_creates_get_distinct_positions(api, any_db):
    from concurrent.futures import ThreadPoolExecutor

    from app.ads import Ads
    ads = Ads(any_db)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda i: ads.create("image", IMAGE, 8, None), range(6)))
    assert sorted(a["position"] for a in ads.list()) == list(range(6))


def test_vercel_page_policies():
    """The hosted pages' headers: the kiosk may connect only to itself and Blob (this also stops
    MediaPipe's usage logging); the admin page is never framed or cached; the Python function
    does not ship the Node upload function or node_modules."""
    import json
    from pathlib import Path
    cfg = json.loads((Path(__file__).resolve().parents[2] / "vercel.json").read_text(encoding="utf-8"))
    heads = {h["source"]: {x["key"]: x["value"] for x in h["headers"]} for h in cfg["headers"]}
    for src in ("/", "/index.html"):
        csp = heads[src]["Content-Security-Policy"]
        assert csp.startswith("connect-src 'self'") and "https://*.public.blob.vercel-storage.com" in csp
        assert "googleapis" not in csp and "*" not in csp.replace("https://*.public", "")
    for src in ("/admin", "/admin.html"):
        assert heads[src]["X-Frame-Options"] == "DENY" and heads[src]["Cache-Control"] == "no-store"
    assert {"source": "/admin", "destination": "/admin.html"} in cfg["rewrites"]
    excluded = cfg["functions"]["api/index.py"]["excludeFiles"]
    assert "node_modules/**" in excluded and "api/blob-upload.js" in excluded
