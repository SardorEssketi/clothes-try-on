import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.engines import MockEngine, OutfitItem, get_engine
from app.main import app

client = TestClient(app)


def test_health_defaults_to_mock():
    r = client.get("/api/health").json()
    assert r["engine"] == "mock" and r["profile"] == "test"


def test_engine_factory_is_mock_without_flag():
    assert isinstance(get_engine(), MockEngine)


def test_catalog_two_per_slot_per_section():
    slots = [s["id"] for s in client.get("/api/config").json()["slots"]]
    for section in ("men", "women"):
        products = client.get("/api/catalog", params={"section": section}).json()["products"]
        for slot in slots:
            n = sum(1 for p in products if p["category"] == slot)
            assert n >= 2, f"{section}/{slot} has {n}"


def test_outfit_add_conflict_notice():
    r = client.post("/api/outfit/add", json={"outfit": ["top_women_1", "bottom_women_1"],
                                            "product_id": "one_piece_women_1"}).json()
    assert r["outfit"] == ["one_piece_women_1"]
    assert r["notices"][0]["code"] == "replaced_conflict"


def test_product_image_placeholder_or_file():
    r = client.get("/api/products/top_men_1/image")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/")


def test_mock_engine_returns_image(tmp_path: Path):
    person = tmp_path / "p.jpg"
    Image.new("RGB", (400, 800), (200, 150, 120)).save(person)
    item = OutfitItem("x", "Test top", "top", "tshirt", "on the upper body", tmp_path / "missing.jpg")
    res = MockEngine().generate(person, [item])
    assert res.cost_usd == 0 and res.engine == "mock"
    assert Image.open(io.BytesIO(res.image)).size == (1024, 1536)


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (600, 900), (120, 110, 100)).save(buf, "JPEG")
    return buf.getvalue()


def test_generate_on_mock_returns_link_and_deletes_capture(monkeypatch):
    import app.main as m
    from app.config import path
    from app.engines.mock_engine import MockEngine as ME
    m.service.cache_clear()
    monkeypatch.setattr(m, "REAL", False)
    svc = m.service()
    svc.engine = ME()                         # no artificial delay in tests
    r = client.post("/api/generate", files={"photo": ("p.jpg", _jpeg(), "image/jpeg")},
                    data={"outfit": '["top_men_1", "bottom_men_1"]'})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "mock" and body["url"].endswith(f"/r/{body['token']}")
    img = client.get(body["image_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert not any(path("data/captures").glob("*.jpg"))     # visitor photo not kept
    assert svc.guard.run_count == 0                          # mock never counts against caps


def test_generate_rejects_conflicting_outfit():
    r = client.post("/api/generate", files={"photo": ("p.jpg", _jpeg(), "image/jpeg")},
                    data={"outfit": '["top_women_1", "one_piece_women_1"]'})
    assert r.status_code == 400


def test_unknown_result_token_is_404():
    assert client.get("/r/nope").status_code == 404


def test_products_without_an_image_are_hidden_and_rejected():
    import json
    from app.main import catalog
    shown = {p["id"] for p in client.get("/api/catalog").json()["products"]}
    missing = [p.id for p in catalog().list_products() if catalog().image_file(p) is None]
    assert shown and not (shown & set(missing))
    if missing:
        photo = (Path(__file__).resolve().parents[2] / "samples" / "people" / "man.jpg").read_bytes()
        r = client.post("/api/generate", files={"photo": ("p.jpg", photo, "image/jpeg")},
                        data={"outfit": json.dumps([missing[0]])})
        assert r.status_code == 400
