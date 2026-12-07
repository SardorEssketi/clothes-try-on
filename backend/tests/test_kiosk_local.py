"""Hidden settings screen: camera / debug choices saved per machine, defaults from config."""
from fastapi.testclient import TestClient

import app.kiosk_local as kl
from app.main import app

client = TestClient(app)
BODY = {"camera": {"device_id": "abc", "device_label": "USB cam", "rotation": 90, "mirror": False},
        "framing": {"debug_overlay": True}}


def test_defaults_come_from_config(monkeypatch, tmp_path):
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    c = client.get("/api/config").json()
    for k in ("margin", "min_visibility", "hold_s", "debug_overlay"):
        assert k in c["framing"]
    assert c["camera"]["rotation"] in (0, 90, 270)


def test_saved_choices_win_and_survive(monkeypatch, tmp_path):
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    r = client.put("/api/kiosk/local", json=BODY)
    assert r.status_code == 200
    c = client.get("/api/config").json()
    assert c["camera"]["rotation"] == 90 and c["camera"]["mirror"] is False and c["framing"]["debug_overlay"] is True
    assert "margin" in c["framing"]                       # tolerances still from config


def test_bad_rotation_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    bad = {**BODY, "camera": {**BODY["camera"], "rotation": 45}}
    assert client.put("/api/kiosk/local", json=bad).status_code == 422


def test_only_the_kiosk_itself_can_save(monkeypatch, tmp_path):
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    phone = TestClient(app, client=("192.168.1.50", 5000))
    assert phone.put("/api/kiosk/local", json=BODY).status_code == 403
    assert not (tmp_path / "data" / "kiosk_local.json").exists()


def test_broken_local_file_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setattr(kl, "path", lambda rel: tmp_path / rel)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "kiosk_local.json").write_text("{not json", encoding="utf-8")
    assert client.get("/api/config").status_code == 200
