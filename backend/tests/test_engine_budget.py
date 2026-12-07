"""Milestone 1 tests. No real API calls: the OpenAI engine runs against a mock transport."""
import base64
import csv
import io
import json
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.budget.guard import CSV_FIELDS, BudgetExceeded, BudgetGuard, ResultCache, UsageLog, estimate
from app.budget.service import GenerationService
from app.config import settings
from app.engines.base import OutfitItem
from app.engines.mock_engine import MockEngine
from app.engines.openai_engine import EngineError, OpenAIEngine, RateLimitStop, cost_from_usage
from app.engines.prompt import build_prompt

PROFILE = settings()["profiles"]["test"]
RATES = settings()["pricing"]["gpt-image-2"]


def img(path: Path, size=(1600, 2400), color=(180, 120, 90)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


@pytest.fixture
def scene(tmp_path):
    person = img(tmp_path / "person.jpg")
    items = [
        OutfitItem("b1", "Blue jeans", "bottom", "jeans", "on the lower body", img(tmp_path / "b.jpg", (1000, 1000))),
        OutfitItem("t1", "White T-shirt", "top", "tshirt", "on the upper body", img(tmp_path / "t.jpg", (1200, 900))),
    ]
    return tmp_path, person, items


def fake_png() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (8, 12), (1, 2, 3)).save(buf, "JPEG")
    return base64.b64encode(buf.getvalue()).decode()


USAGE = {"input_tokens": 3000, "input_tokens_details": {"image_tokens": 2600, "text_tokens": 400},
         "output_tokens": 400, "total_tokens": 3400}


def ok_handler(captured: list):
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"data": [{"b64_json": fake_png()}], "usage": USAGE,
                                         "output_format": "jpeg"})
    return handler


def engine(handler, **kw) -> OpenAIEngine:
    return OpenAIEngine(PROFILE, RATES, api_key="sk-test", transport=httpx.MockTransport(handler),
                        sleep=lambda s: None, **kw)


def test_prompt_names_items_and_fixed_rules(scene):
    _, _, items = scene
    p = build_prompt(items)
    assert "Image 2: Blue jeans (jeans), worn on the lower body" in p
    assert "Image 3: White T-shirt (tshirt), worn on the upper body" in p
    for rule in ("face", "body shape", "pose", "background", "Add nothing else",
                 "did not select stays exactly as in the original photo"):
        assert rule in p


def test_request_person_first_downscaled_no_fidelity(scene):
    _, person, items = scene
    captured = []
    res = engine(ok_handler(captured)).generate(person, items)
    req = captured[0]
    assert str(req.url) == "https://api.openai.com/v1/images/edits"
    body = json.loads(req.content)
    assert body["model"] == "gpt-image-2" and body["quality"] == "low" and body["size"] == "1024x1536"
    assert "input_fidelity" not in body                     # omitted for gpt-image-2
    assert len(body["images"]) == 3
    sizes = []
    for im in body["images"]:
        raw = base64.b64decode(im["image_url"].split(",", 1)[1])
        sizes.append(Image.open(io.BytesIO(raw)).size)
    assert max(sizes[0]) == 1024                            # person first, ~1024 px
    assert all(max(s) <= 768 for s in sizes[1:])            # items ~768 px
    assert res.tokens["input_image_tokens"] == 2600 and res.tokens["output_tokens"] == 400
    assert res.cost_usd == pytest.approx(cost_from_usage(USAGE, RATES))
    assert res.cost_usd == pytest.approx((400 * 5 + 2600 * 8 + 400 * 30) / 1e6)


def test_key_never_in_errors(scene):
    _, person, items = scene

    def handler(request):
        return httpx.Response(400, json={"error": {"message": "bad request", "code": "invalid"}})

    with pytest.raises(EngineError) as e:
        engine(handler).generate(person, items)
    assert "sk-test" not in str(e.value) and "400" in str(e.value)


def test_rate_limit_retry_once_then_stop(scene):
    _, person, items = scene
    calls = []

    def always_429(request):
        calls.append(1)
        return httpx.Response(429, json={"error": {"message": "slow down"}})

    with pytest.raises(RateLimitStop):
        engine(always_429).generate(person, items)
    assert len(calls) == 2

    calls.clear()
    seq = iter([httpx.Response(429, json={}), None])

    def once_429(request):
        calls.append(1)
        r = next(seq)
        return r or httpx.Response(200, json={"data": [{"b64_json": fake_png()}], "usage": USAGE})

    engine(once_429).generate(person, items)
    assert len(calls) == 2


def test_max_items_enforced(scene):
    tmp, person, items = scene
    with pytest.raises(EngineError):
        engine(ok_handler([])).generate(person, items * 4)    # 8 > 6


def service(tmp: Path, eng, per_run=5, per_day=20) -> GenerationService:
    return GenerationService(eng, PROFILE, BudgetGuard(tmp / "b.sqlite", per_run, per_day),
                             ResultCache(tmp / "cache"), UsageLog(tmp / "usage.csv"))


def test_cache_prevents_paying_twice(scene):
    tmp, person, items = scene
    captured = []
    svc = service(tmp, engine(ok_handler(captured)))
    a = svc.generate(person, items, "a")
    b = svc.generate(person, items, "b")
    assert len(captured) == 1 and not a.cache_hit and b.cache_hit
    assert svc.guard.run_count == 1
    rows = list(csv.DictReader(open(tmp / "usage.csv", encoding="utf-8")))
    assert [r["status"] for r in rows] == ["ok", "cache"]
    assert rows[0]["input_image_tokens"] == "2600" and float(rows[0]["cost_usd"]) > 0
    # no prompt, no image data in the log
    assert all("data:image" not in v and "Image 2" not in v for r in rows for v in r.values())


def test_caps_per_run_and_per_day(scene):
    tmp, person, items = scene
    svc = service(tmp, engine(ok_handler([])), per_run=2, per_day=3)
    for c in [(10, 10, 10), (20, 20, 20)]:
        svc.generate(img(tmp / f"p{c[0]}.jpg", color=c), items)
    with pytest.raises(BudgetExceeded, match="per-run"):
        svc.generate(img(tmp / "p3.jpg", color=(30, 30, 30)), items)
    svc2 = service(tmp, engine(ok_handler([])), per_run=5, per_day=3)   # same day, new run
    svc2.generate(img(tmp / "p4.jpg", color=(40, 40, 40)), items)
    with pytest.raises(BudgetExceeded, match="daily"):
        svc2.generate(img(tmp / "p5.jpg", color=(50, 50, 50)), items)


def test_mock_engine_costs_nothing_and_skips_caps(scene):
    tmp, person, items = scene
    svc = service(tmp, MockEngine(), per_run=0, per_day=0)
    out = svc.generate(person, items)
    assert out.result.cost_usd == 0 and svc.guard.run_count == 0


def test_estimate_counts_input_images(scene):
    _, _, items = scene
    s = settings()
    est = estimate([items, items + items], PROFILE, s["pricing"], s["estimate"])
    assert est.calls == 2 and est.input_images == 3 + 5
    per_img = s["estimate"]["input_image_tokens_per_image"] * 8 / 1e6
    assert est.per_call[1] - est.per_call[0] == pytest.approx(2 * per_img)


# ---- Milestone 3: face drift check with one regeneration ----
from app.quality.face_drift import DriftResult, FaceDriftChecker


class ScriptedChecker(FaceDriftChecker):
    """Returns the given similarities in order; passes at >= 0.6."""
    def __init__(self, sims):
        self.sims = list(sims)
        self.calls = 0

    def check(self, person_image, result_image):
        s = self.sims[self.calls]
        self.calls += 1
        return DriftResult(ok=s >= 0.6, similarity=s, detail="scripted")


FINAL = dict(PROFILE, face_drift="regenerate")       # "final" behaviour on the cheap test settings


def drift_service(tmp, eng, checker, per_run=5, profile=FINAL):
    return GenerationService(eng, profile, BudgetGuard(tmp / "b.sqlite", per_run, 20),
                             ResultCache(tmp / "cache"), UsageLog(tmp / "usage.csv"), drift=checker)


def test_no_regeneration_when_face_kept(scene):
    tmp, person, items = scene
    captured = []
    out = drift_service(tmp, engine(ok_handler(captured)), ScriptedChecker([0.9])).generate(person, items)
    assert out.attempts == 1 and len(captured) == 1


def test_drift_regenerates_once_and_keeps_closer_result(scene):
    tmp, person, items = scene
    captured = []
    svc = drift_service(tmp, engine(ok_handler(captured)), ScriptedChecker([0.3, 0.8]))
    out = svc.generate(person, items, "x")
    assert out.attempts == 2 and len(captured) == 2 and out.drift.similarity == 0.8
    assert svc.guard.run_count == 2                       # the regeneration is a paid call and counts
    rows = list(csv.DictReader(open(tmp / "usage.csv", encoding="utf-8")))
    assert [r["status"] for r in rows] == ["ok", "regen"] and rows[1]["label"] == "x/regen"


def test_drift_twice_keeps_better_of_two_never_a_third_call(scene):
    tmp, person, items = scene
    captured = []
    out = drift_service(tmp, engine(ok_handler(captured)), ScriptedChecker([0.4, 0.2])).generate(person, items)
    assert out.attempts == 2 and len(captured) == 2 and out.drift.similarity == 0.4


def test_no_regeneration_when_cap_reached(scene):
    tmp, person, items = scene
    captured = []
    out = drift_service(tmp, engine(ok_handler(captured)), ScriptedChecker([0.1]), per_run=1).generate(person, items)
    assert out.attempts == 1 and len(captured) == 1         # cap respected, first result kept


def test_default_checker_measures_nothing(scene):
    tmp, person, items = scene
    captured = []
    svc = GenerationService(engine(ok_handler(captured)), PROFILE, BudgetGuard(tmp / "b.sqlite", 5, 20),
                            ResultCache(tmp / "cache"), UsageLog(tmp / "usage.csv"))
    out = svc.generate(person, items)
    assert out.attempts == 1 and out.drift.similarity is None


def test_profiles_set_the_drift_behaviour():
    assert settings()["profiles"]["test"]["face_drift"] == "measure"
    assert settings()["profiles"]["final"]["face_drift"] == "regenerate"


def test_test_profile_measures_and_logs_but_never_regenerates(scene):
    tmp, person, items = scene
    captured = []
    out = drift_service(tmp, engine(ok_handler(captured)), ScriptedChecker([0.1]), profile=PROFILE).generate(person, items)
    assert out.attempts == 1 and len(captured) == 1 and out.drift.similarity == 0.1
    rows = list(csv.DictReader(open(tmp / "usage.csv", encoding="utf-8")))
    assert rows[0]["face_similarity"] == "0.1000"


def test_old_csv_gets_the_new_column(tmp_path):
    old = tmp_path / "usage.csv"
    old.write_text("timestamp,label,status\n2026-12-01T10:00:00,x,ok\n", encoding="utf-8")
    UsageLog(old)
    rows = list(csv.DictReader(open(old, encoding="utf-8")))
    assert "face_similarity" in rows[0] and rows[0]["label"] == "x"


MODELS = Path(__file__).resolve().parents[2] / "models" / "face"
PEOPLE = Path(__file__).resolve().parents[2] / "samples" / "people"


@pytest.mark.skipif(not (MODELS / "face_recognition_sface_2021dec.onnx").exists(), reason="face models not downloaded")
def test_sface_same_vs_different_person():
    from app.quality.face_drift import SFaceChecker
    c = SFaceChecker(MODELS / "face_detection_yunet_2023mar.onnx", MODELS / "face_recognition_sface_2021dec.onnx", 0.40)
    man, woman = (PEOPLE / "man.jpg").read_bytes(), (PEOPLE / "woman.jpg").read_bytes()
    assert c.similarity(man, man) > 0.95
    assert c.similarity(man, woman) < 0.40
    assert c.check(PEOPLE / "man.jpg", woman).ok is False
    blank = Path(__file__).parent / "_blank.jpg"
    from PIL import Image
    Image.new("RGB", (300, 450), "white").save(blank)
    try:
        r = c.check(PEOPLE / "man.jpg", blank.read_bytes())
        assert r.ok and r.similarity is None            # no face: never regenerate on a guess
    finally:
        blank.unlink()


def test_typical_latency_is_the_median_of_real_runs(tmp_path):
    from app.budget.guard import typical_latency
    f = tmp_path / "usage.csv"
    UsageLog(f)
    rows = [("openai", "m", "ok", "0", "10"), ("openai", "m", "ok", "0", "30"), ("openai", "m", "regen", "0", "20"),
            ("openai", "m", "cache", "1", "0"), ("mock", "m", "ok", "0", "1"), ("openai", "other", "ok", "0", "99")]
    with open(f, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, CSV_FIELDS)
        for e, m, st, ch, lat in rows:
            w.writerow({"engine": e, "model": m, "status": st, "cache_hit": ch, "latency_s": lat})
    assert typical_latency(f, "m") == 20.0
    assert typical_latency(f, "none") is None
