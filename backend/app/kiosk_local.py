"""Per-machine kiosk settings saved from the hidden settings screen (camera, debug overlay).

config/settings.yaml holds the defaults; what was changed on a screen wins over the defaults.
Local kiosk: data/kiosk_local.json on this machine. Hosted: one row per screen (device code) in
the database. Only these keys can be changed from the screen.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.cloud import is_cloud
from app.config import path, settings

LOCAL_FILE = "data/kiosk_local.json"


class CameraLocal(BaseModel):
    device_id: str = Field("", max_length=512)
    device_label: str = Field("", max_length=256)
    rotation: Literal[0, 90, 270] = 0
    mirror: bool = True


class FramingLocal(BaseModel):
    debug_overlay: bool = False


class AdsLocal(BaseModel):
    enabled: bool = False           # PC: ad mode (ads while nobody is there); hosted: always on


class KioskLocal(BaseModel):
    camera: CameraLocal
    framing: FramingLocal
    ads: AdsLocal = AdsLocal()


def _device_table(c) -> None:
    c.create_table("CREATE TABLE IF NOT EXISTS kiosk_devices (device TEXT PRIMARY KEY, data TEXT NOT NULL)")


def _local(device: str | None = None) -> dict[str, Any]:
    if is_cloud():
        if not device:
            return {}
        from app.db import get_db
        with get_db().connect() as c:
            _device_table(c)
            row = c.execute("SELECT data FROM kiosk_devices WHERE device = ?", (device,)).fetchone()
        try:
            return json.loads(row["data"]) if row else {}
        except ValueError:
            return {}
    f = path(LOCAL_FILE)
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}                   # a broken file falls back to the defaults


def camera_and_framing(device: str | None = None) -> dict[str, Any]:
    """Defaults from settings.yaml with this machine's (hosted: this screen's) saved changes on top."""
    s = settings()
    local = _local(device)
    camera = {**s["camera"], **local.get("camera", {})}
    framing = {**s["framing"], **local.get("framing", {})}
    ad_mode = True if is_cloud() else bool(local.get("ads", {}).get("enabled", False))
    return {"camera": camera, "framing": framing, "ad_mode": ad_mode}


def save_local(data: KioskLocal, device: str | None = None) -> dict[str, Any]:
    if is_cloud():
        from app.db import get_db
        with get_db().connect() as c:
            _device_table(c)
            c.execute("INSERT INTO kiosk_devices (device, data) VALUES (?, ?)"
                      " ON CONFLICT (device) DO UPDATE SET data = excluded.data",
                      (device, json.dumps(data.model_dump())))
        return camera_and_framing(device)
    f = path(LOCAL_FILE)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data.model_dump(), indent=2), encoding="utf-8")
    tmp.replace(f)                  # atomic: a crash never leaves half a file
    return camera_and_framing()
