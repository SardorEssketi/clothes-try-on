"""Database storage (hosted mode): result images live in the database for the link's lifetime.

Nothing survives on a Vercel function's disk, so the image goes in a table next to its token and
expiry. Results are small (one 1024x1536 JPEG, a few hundred KB) and deleted after 24 h, so the
table stays small. Links point at the public HTTPS domain, so they open on mobile data too.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from app.db import Database, as_bytes
from app.storage.base import StorageAdapter, StoredResult


class DbStorage(StorageAdapter):
    def __init__(self, db: Database, base_url: str, ttl_hours: int):
        self.db = db
        self.base_url = base_url.rstrip("/")
        self.ttl = timedelta(hours=ttl_hours)
        with db.connect() as c:
            c.create_table(f"CREATE TABLE IF NOT EXISTS result_images (token TEXT PRIMARY KEY, image {db.blob_type} NOT NULL,"
                      " mime TEXT NOT NULL, expires_at TEXT NOT NULL)")

    def _link(self, token: str, expires: datetime) -> StoredResult:
        return StoredResult(token=token, url=f"{self.base_url}/r/{token}", expires_at=expires)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def save(self, image: bytes, mime: str) -> StoredResult:
        token = secrets.token_urlsafe(16)
        expires = datetime.now(timezone.utc) + self.ttl
        with self.db.connect() as c:
            c.execute("INSERT INTO result_images (token, image, mime, expires_at) VALUES (?, ?, ?, ?)",
                      (token, image, mime, expires.isoformat()))
        return self._link(token, expires)

    def load(self, token: str) -> tuple[bytes, str] | None:
        with self.db.connect() as c:
            row = c.execute("SELECT image, mime FROM result_images WHERE token = ? AND expires_at > ?",
                            (token, self._now())).fetchone()
        return (as_bytes(row["image"]), row["mime"]) if row else None

    def info(self, token: str) -> StoredResult | None:
        with self.db.connect() as c:
            row = c.execute("SELECT expires_at FROM result_images WHERE token = ? AND expires_at > ?",
                            (token, self._now())).fetchone()
        return self._link(token, datetime.fromisoformat(row["expires_at"])) if row else None

    def delete(self, token: str) -> bool:
        with self.db.connect() as c:
            return c.execute("DELETE FROM result_images WHERE token = ?", (token,)).rowcount > 0

    def purge_expired(self) -> int:
        with self.db.connect() as c:
            return c.execute("DELETE FROM result_images WHERE expires_at <= ?", (self._now(),)).rowcount
