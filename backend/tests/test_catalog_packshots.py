"""Sample flag, product image prep and packshot requests. No real API calls."""
import json

import httpx
from PIL import Image

from app.catalog.base import Product
from app.catalog.sample import SampleCatalog
from app.config import settings
from app.engines.openai_engine import GENERATIONS_URL, ImagesClient
from app.engines.packshot import PackshotGenerator, estimate_per_image, packshot_cache_key, packshot_prompt
from app.imaging.product_prep import prep_product
from tests.test_engine_budget import USAGE, fake_png

PROFILE = settings()["packshot"]


def product(pid, sample=True, source="generated", image="samples/products/x.jpg"):
    return Product(pid, {"uz": pid, "ru": pid, "en": pid}, "top", "tshirt", "unisex", 1, ["M"], image, sample, source)


def test_sample_flag_round_trip_and_removal(tmp_path):
    cat = SampleCatalog(tmp_path / "k.sqlite")
    cat.upsert([product("a"), product("b", sample=False, source="store")])
    a = cat.get_product("a")
    assert a.is_sample and a.image_source == "generated"
    assert cat.remove_samples() == 1
    assert cat.get_product("a") is None and cat.get_product("b") is not None


def test_old_table_gets_new_columns(tmp_path):
    import sqlite3
    db = tmp_path / "old.sqlite"
    with sqlite3.connect(db) as c:   # first version of the table, without the new columns
        c.execute("CREATE TABLE products (id TEXT PRIMARY KEY, name_uz TEXT NOT NULL, name_ru TEXT NOT NULL,"
                  " name_en TEXT NOT NULL, category TEXT NOT NULL, subtype TEXT NOT NULL, section TEXT NOT NULL,"
                  " price INTEGER NOT NULL, sizes TEXT NOT NULL, image_path TEXT NOT NULL)")
        c.execute("INSERT INTO products VALUES ('old','o','o','o','top','tshirt','men',1,'[]','x.jpg')")
    cat = SampleCatalog(db)
    assert cat.get_product("old").is_sample is False


def test_image_file_prefers_prepped(tmp_path):
    prepped = tmp_path / "prepped"
    prepped.mkdir()
    cat = SampleCatalog(tmp_path / "k.sqlite", prepped_dir=prepped)
    p = product("p1", image=str(tmp_path / "orig.jpg"))
    Image.new("RGB", (10, 10)).save(tmp_path / "orig.jpg")
    assert cat.image_file(p) == tmp_path / "orig.jpg"
    Image.new("RGB", (10, 10)).save(prepped / "p1.jpg")
    assert cat.image_file(p) == prepped / "p1.jpg"
    assert cat.original_file(p) == tmp_path / "orig.jpg"


def test_prep_trims_white_border_and_centres_on_square(tmp_path):
    src = tmp_path / "item.png"
    im = Image.new("RGB", (800, 1200), (255, 255, 255))
    im.paste((20, 40, 160), (100, 700, 300, 1100))          # small item, off-centre, near the bottom
    im.save(src)
    out, white = prep_product(src, size=1024, margin=0.08)
    assert white and out.size == (1024, 1024)
    bbox = out.convert("L").point(lambda v: 255 if v < 245 else 0).getbbox()
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    assert abs(cx - 512) < 4 and abs(cy - 512) < 4          # centred
    assert bbox[1] > 60 and bbox[3] < 1024 - 60             # margin kept on the long side


def test_prep_flags_non_white_background(tmp_path):
    src = tmp_path / "photo.jpg"
    Image.new("RGB", (600, 900), (90, 110, 70)).save(src)
    out, white = prep_product(src)
    assert not white and out.size == (1024, 1024)


def test_packshot_request_is_text_only_generation():
    captured = []

    def handler(request):
        captured.append(request)
        return httpx.Response(200, json={"data": [{"b64_json": fake_png()}], "usage": USAGE, "output_format": "jpeg"})

    client = ImagesClient(settings()["pricing"][PROFILE["model"]], api_key="sk-test",
                          transport=httpx.MockTransport(handler), sleep=lambda s: None)
    prompt = packshot_prompt("a plain white crew-neck T-shirt", "top")
    res = PackshotGenerator(PROFILE, client).generate(prompt)
    req = captured[0]
    assert str(req.url) == GENERATIONS_URL
    body = json.loads(req.content)
    assert body["model"] == "gpt-image-2.6-sunburst" and body["quality"] == "low" and body["size"] == "1024x1536"
    assert "images" not in body and body["n"] == 1 and body["output_format"] == "jpeg"
    assert "sk-test" not in req.content.decode()
    assert res.cost_usd > 0 and res.engine == "openai-packshot"
    for rule in ("alone", "plain pure white background", "No person, no mannequin"):
        assert rule in prompt
    assert "front view" in prompt and "pair" in packshot_prompt("white sneakers", "shoes")


def test_packshot_estimate_and_cache_key():
    s = settings()
    per = estimate_per_image(PROFILE, s["pricing"])                      # 2.6: assumed output tokens
    assert abs(per - (664 * 30 / 1e6 + 150 * 5 / 1e6)) < 1e-9
    old = dict(PROFILE, model="gpt-image-2")                                # documented per-image price
    assert abs(estimate_per_image(old, s["pricing"]) - (0.005 + 150 * 5 / 1e6)) < 1e-9
    a = packshot_cache_key("x", PROFILE)
    assert a == packshot_cache_key("x", PROFILE) and a != packshot_cache_key("y", PROFILE)


def test_catalog_yaml_basics_cover_the_request():
    import yaml
    from app.config import ROOT
    rows = yaml.safe_load((ROOT / "samples" / "catalog.yaml").read_text(encoding="utf-8"))["products"]
    for r in rows:
        assert set(r["name"]) == {"uz", "ru", "en"} and r["subtype"] and r["sizes"] and r["price"] > 0
        if r.get("image_source") == "generated":
            assert r.get("look"), r["id"]
    sub = lambda sec: {r["subtype"] for r in rows if r["section"] in (sec, "unisex") and r.get("image_source") == "generated"}
    for sec in ("men", "women"):
        assert {"tshirt", "polo", "shirt", "hoodie", "sweater", "jeans", "chinos", "trousers", "shorts",
                "jacket", "blazer", "sneakers"} <= sub(sec), sec
    assert "skirt" in sub("women")
