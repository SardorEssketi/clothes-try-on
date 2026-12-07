"""Ads playlist (hosted mode): videos and images the kiosk shows while nobody is using it.

Table `ads`: id, type (video/image), file_url (Vercel Blob), duration_s (images; videos play to
the end), position (playlist order), screens (JSON list of screen codes; empty = every screen),
created_at. The owner manages it in the admin panel; each screen fetches its own playlist.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from typing import Any

from app.db import Database

SCHEMA = """CREATE TABLE IF NOT EXISTS ads (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL CHECK (type IN ('video','image')),
    file_url    TEXT NOT NULL,
    duration_s  DOUBLE PRECISION,
    position    INTEGER NOT NULL,
    screens     TEXT,               -- JSON list of screen codes, or NULL = all screens
    created_at  TEXT NOT NULL
)"""

ADS_LOCK = 0x616473                  # "ads": next-position read-then-insert, reorder
DEFAULT_IMAGE_S = 8.0
MIN_IMAGE_S, MAX_IMAGE_S = 2.0, 300.0


def _screens_out(v: str | None) -> list[str]:
    return json.loads(v) if v else []


def _screens_in(v: list[str] | None) -> str | None:
    return json.dumps(sorted(set(v))) if v else None


class Ads:
    def __init__(self, db: Database):
        self.db = db
        with db.connect() as c:
            c.create_table(SCHEMA)

    @staticmethod
    def row(r: Any) -> dict[str, Any]:
        return {"id": r["id"], "type": r["type"], "file_url": r["file_url"], "duration_s": r["duration_s"],
                "position": r["position"], "screens": _screens_out(r["screens"]), "created_at": r["created_at"]}

    def list(self) -> list[dict[str, Any]]:
        with self.db.connect() as c:
            return [self.row(r) for r in c.execute("SELECT * FROM ads ORDER BY position, created_at").fetchall()]

    def get(self, ad_id: str) -> dict[str, Any] | None:
        with self.db.connect() as c:
            r = c.execute("SELECT * FROM ads WHERE id = ?", (ad_id,)).fetchone()
        return self.row(r) if r else None

    def for_screen(self, screen: str) -> list[dict[str, Any]]:
        """The playlist one screen plays, in order."""
        return [a for a in self.list() if not a["screens"] or screen in a["screens"]]

    def create(self, type_: str, file_url: str, duration_s: float | None, screens: list[str] | None) -> dict[str, Any]:
        ad_id = secrets.token_hex(8)
        with self.db.connect() as c:
            c.lock(ADS_LOCK)
            r = c.execute("SELECT COALESCE(MAX(position), -1) AS p FROM ads").fetchone()
            c.execute("INSERT INTO ads (id, type, file_url, duration_s, position, screens, created_at) VALUES (?,?,?,?,?,?,?)",
                      (ad_id, type_, file_url, duration_s, int(r["p"]) + 1, _screens_in(screens),
                       datetime.now(timezone.utc).isoformat()))
        return self.get(ad_id)  # type: ignore[return-value]

    def update(self, ad_id: str, duration_s: float | None = None, screens: list[str] | None = None,
               set_duration: bool = False, set_screens: bool = False) -> dict[str, Any] | None:
        with self.db.connect() as c:
            if set_duration:
                c.execute("UPDATE ads SET duration_s = ? WHERE id = ?", (duration_s, ad_id))
            if set_screens:
                c.execute("UPDATE ads SET screens = ? WHERE id = ?", (_screens_in(screens), ad_id))
        return self.get(ad_id)

    def reorder(self, ids: list[str]) -> list[dict[str, Any]]:
        """New order: the given ids first, in that order; any others keep their relative order after."""
        with self.db.connect() as c:
            c.lock(ADS_LOCK)
            current = [r["id"] for r in c.execute("SELECT id FROM ads ORDER BY position, created_at").fetchall()]
            order = [i for i in dict.fromkeys(ids) if i in current] + [i for i in current if i not in ids]
            c.executemany("UPDATE ads SET position = ? WHERE id = ?", [(n, i) for n, i in enumerate(order)])
        return self.list()

    def delete(self, ad_id: str) -> dict[str, Any] | None:
        row = self.get(ad_id)
        if row:
            with self.db.connect() as c:
                c.execute("DELETE FROM ads WHERE id = ?", (ad_id,))
        return row
