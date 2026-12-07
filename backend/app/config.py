"""Loads config/settings.yaml and config/slots.yaml. Secrets come from .env only."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"

load_dotenv(ROOT / ".env")


def _load(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache
def settings() -> dict[str, Any]:
    return _load("settings.yaml")


@lru_cache
def slots_config() -> dict[str, Any]:
    return _load("slots.yaml")


def path(rel: str) -> Path:
    """Resolve a path from settings relative to the project root."""
    p = Path(rel)
    return p if p.is_absolute() else ROOT / p


def profile(name: str | None = None) -> dict[str, Any]:
    s = settings()
    return s["profiles"][name or s["profile"]]
