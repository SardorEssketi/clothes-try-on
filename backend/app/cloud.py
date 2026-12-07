"""Hosted mode (Vercel): what differs from the kiosk PC, all read from environment variables.

Local kiosk (default): SQLite + files under data/, settings saved only from the kiosk PC itself.
Hosted (`VERCEL=1`, set by Vercel, or `KIOSK_MODE=cloud`): nothing is kept on disk between
requests, so the database (Postgres, `DATABASE_URL`) holds result images, caps, usage and each
screen's settings; the catalog is read from samples/catalog.yaml; every screen proves itself with
a device code and key (`KIOSK_DEVICES`).
"""
from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path

from app.config import path


def is_cloud() -> bool:
    return os.environ.get("VERCEL") == "1" or os.environ.get("KIOSK_MODE") == "cloud"


def database_url() -> str:
    """Postgres connection string. Neon from the Vercel Marketplace sets DATABASE_URL (and POSTGRES_URL)."""
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
    if not url:
        # The Neon integration can add a prefix to its variable names (e.g. STORAGE_DATABASE_URL).
        for name in sorted(os.environ):
            if name.endswith(("_DATABASE_URL", "_POSTGRES_URL")) and os.environ[name]:
                url = os.environ[name]
                break
    if not url:
        raise RuntimeError("Hosted mode needs a Postgres database: set DATABASE_URL (add Neon in Vercel > Storage)")
    return url


def public_base_url() -> str:
    """Where phones open result links: PUBLIC_BASE_URL, else the Vercel production domain."""
    explicit = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    if explicit:
        return explicit
    host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or os.environ.get("VERCEL_URL") or "localhost:8000"
    return f"https://{host}"


def device_keys() -> dict[str, str]:
    """KIOSK_DEVICES="lobby:<key>,store2:<key>" -> {"lobby": "<key>", ...}. Empty when unset."""
    out: dict[str, str] = {}
    for pair in os.environ.get("KIOSK_DEVICES", "").split(","):
        code, _, key = pair.strip().partition(":")
        if code and key:
            out[code.strip()] = key.strip()
    return out


def check_device(code: str | None, key: str | None) -> str | None:
    """The device code when code + key match KIOSK_DEVICES, else None."""
    if not code or not key:
        return None
    expected = device_keys().get(code)
    if expected is None or not secrets.compare_digest(expected.encode(), key.encode()):
        return None
    return code


def captures_dir() -> Path:
    """Where the camera photo lives for the duration of one call. Hosted: the only writable place is
    the temp folder, which also disappears with the function instance."""
    if is_cloud():
        return Path(tempfile.gettempdir()) / "kiosk-captures"
    return path("data/captures")
