"""Admin panel API: hosted (login, lockout, session, products, ads, Blob token function) and
on the PC (local files in data/media/, data/store.sqlite).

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


# ---- on the PC: data/store.sqlite and data/media/ ----

JPEG = bytes.fromhex("ffd8ffe0") + b"0" * 2000
MP4 = bytes.fromhex("00000018") + b"ftypmp42" + b"1" * 5000


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """The PC: no KIOSK_MODE, its own store database and media folder (both in tmp)."""
    import app.media as media
    monkeypatch.delenv("KIOSK_MODE", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setattr(main, "CLOUD", False)
    monkeypatch.setattr(dbmod, "_store", dbmod.Database(tmp_path / "store.sqlite"))
    monkeypatch.setattr(media, "media_root", lambda: tmp_path / "media")
    c = TestClient(main.app)
    signed_in(c)
    return c


def up(c, folder, data, ctype, name="x"):
    return c.post("/api/admin/upload", params={"folder": folder, "name": name}, headers=H,
                  files={"file": (name, data, ctype)})


def test_pc_admin_works_and_cookie_is_not_secure(pc, monkeypatch):
    c = TestClient(main.app)
    r = login(c)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie   # plain http on the PC
    assert c.get("/api/admin/meta", headers=H).json()["storage"] == "local"


def test_pc_upload_and_serve(pc):
    r = up(pc, "products", JPEG, "image/jpeg", "Blue coat!")
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith("/media/products/Blue-coat-") and url.endswith(".jpg")
    got = pc.get(url)
    assert got.status_code == 200 and got.content == JPEG and "immutable" in got.headers["cache-control"]
    v = up(pc, "ads", MP4, "video/mp4").json()["url"]
    part = pc.get(v, headers={"Range": "bytes=0-9"})
    assert part.status_code == 206 and part.content == MP4[:10]                      # video seeking works


def test_pc_upload_refusals(pc, monkeypatch):
    import app.media as media
    assert up(pc, "products", MP4, "video/mp4").status_code == 422                     # no videos for products
    assert up(pc, "products", b"GIF89a" + b"0" * 100, "image/jpeg").status_code == 422  # not what it says
    assert up(pc, "../etc", JPEG, "image/jpeg").status_code == 422
    monkeypatch.setitem(media.RULES, "ads", (media.IMAGE_TYPES | media.VIDEO_TYPES, 1000))
    assert up(pc, "ads", MP4, "video/mp4").status_code == 422                          # too large
    assert not list((media.media_root() / "ads").glob("*")) if (media.media_root() / "ads").exists() else True
    assert TestClient(main.app).post("/api/admin/upload", params={"folder": "ads"}, headers=H,
                                     files={"file": ("x", JPEG, "image/jpeg")}).status_code == 401


def test_pc_media_never_leaves_its_folder(pc, tmp_path):
    (tmp_path / "secret.txt").write_text("no")
    for bad in ("/media/../secret.txt", "/media/products/..%2F..%2Fsecret.txt", "/media/secret.txt", "/media/products/"):
        assert pc.get(bad).status_code == 404, bad


def test_pc_product_flow(pc, monkeypatch):
    photo = up(pc, "products", JPEG, "image/jpeg").json()["url"]
    original = up(pc, "products/originals", JPEG, "image/jpeg").json()["url"]
    assert pc.post("/api/admin/products", headers=H, json={"category": "top", "gender": "women", "photo_url": "https://evil.example/a.jpg"}).status_code == 422
    made = pc.post("/api/admin/products", headers=H, json={"category": "top", "gender": "women", "name": "Coat",
                                                            "photo_url": photo, "original_photo_url": original}).json()
    monkeypatch.setenv("KIOSK_CATALOG", "admin")
    monkeypatch.setattr(main, "_catalog", None, raising=False)
    from app.catalog import get_catalog
    monkeypatch.setattr(main, "catalog", get_catalog)
    shown = pc.get("/api/catalog").json()["products"]
    assert [p["id"] for p in shown] == [made["id"]] and shown[0]["image_url"] == photo
    assert get_catalog().image_file(get_catalog().get_product(made["id"])).read_bytes() == JPEG   # for the AI call
    assert pc.delete(f"/api/admin/products/{made['id']}", headers=H).status_code == 200
    assert pc.get(photo).status_code == 404 and pc.get(original).status_code == 404              # files deleted


def test_pc_playlist_plays_every_ad(pc):
    v = up(pc, "ads", MP4, "video/mp4").json()["url"]
    i = up(pc, "ads", JPEG, "image/jpeg").json()["url"]
    a = pc.post("/api/admin/ads", headers=H, json={"type": "video", "file_url": v, "screens": ["lobby"]}).json()
    assert a["screens"] == []                                     # the PC is one screen
    pc.post("/api/admin/ads", headers=H, json={"type": "image", "file_url": i, "duration_s": 5})
    items = TestClient(main.app).get("/api/playlist").json()["items"]        # no device key on the PC
    assert [x["type"] for x in items] == ["video", "image"] and items[1]["duration_s"] == 5
    assert pc.delete(f"/api/admin/ads/{a['id']}", headers=H).status_code == 200 and pc.get(v).status_code == 404


def test_pc_ad_mode_is_a_setting_off_by_default(monkeypatch, tmp_path):
    import app.kiosk_local as kl
    monkeypatch.delenv("KIOSK_MODE", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    assert kl.camera_and_framing()["ad_mode"] is False
    body = kl.KioskLocal(camera=kl.CameraLocal(), framing=kl.FramingLocal(), ads=kl.AdsLocal(enabled=True))
    assert kl.save_local(body)["ad_mode"] is True
    old = kl.KioskLocal.model_validate({"camera": {}, "framing": {}})        # an older screen without the switch
    assert kl.save_local(old)["ad_mode"] is False
