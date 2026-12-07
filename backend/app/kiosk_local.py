"""Per-machine kiosk settings saved from the hidden settings screen (camera, debug overlay).

config/settings.yaml holds the defaults; data/kiosk_local.json holds what was changed on this
machine and wins over the defaults. Only these keys can be changed from the screen.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import path, settings

LOCAL_FILE = "data/kiosk_local.json"


class CameraLocal(BaseModel):
    device_id: str = Field("", max_length=512)
    device_label: str = Field("", max_length=256)
    rotation: Literal[0, 90, 270] = 0
    mirror: bool = True


class FramingLocal(BaseModel):
    debug_overlay: bool = False


class KioskLocal(BaseModel):
    camera: CameraLocal
    framing: FramingLocal


def _local() -> dict[str, Any]:
    f = path(LOCAL_FILE)
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}                   # a broken file falls back to the defaults


def camera_and_framing() -> dict[str, Any]:
    """Defaults from settings.yaml with this machine's saved changes on top."""
    s = settings()
    local = _local()
    camera = {**s["camera"], **local.get("camera", {})}
    framing = {**s["framing"], **local.get("framing", {})}
    return {"camera": camera, "framing": framing}


def save_local(data: KioskLocal) -> dict[str, Any]:
    f = path(LOCAL_FILE)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data.model_dump(), indent=2), encoding="utf-8")
    tmp.replace(f)                  # atomic: a crash never leaves half a file
    return camera_and_framing()
