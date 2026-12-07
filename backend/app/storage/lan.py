"""LAN storage: results on local disk, served by this backend to phones on the same Wi-Fi."""
from __future__ import annotations

import secrets
import socket
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.storage.base import StorageAdapter, StoredResult

EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def lan_ip() -> str:
    """The address other devices on the Wi-Fi reach this machine at (no traffic is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class LanStorage(StorageAdapter):
    def __init__(self, results_dir: Path, db_path: Path, port: int, ttl_hours: int):
        self.dir = results_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.port = port
        self.ttl = timedelta(hours=ttl_hours)
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS results ("
                " token TEXT PRIMARY KEY, file TEXT NOT NULL, mime TEXT NOT NULL,"
                " expires_at TEXT NOT NULL)"
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def save(self, image: bytes, mime: str) -> StoredResult:
        token = secrets.token_urlsafe(16)
        f = self.dir / f"{token}{EXT.get(mime, '.bin')}"
        f.write_bytes(image)
        expires = datetime.now(timezone.utc) + self.ttl
        with self._conn() as c:
            c.execute("INSERT INTO results VALUES (?,?,?,?)", (token, f.name, mime, expires.isoformat()))
        return StoredResult(token=token, url=f"http://{lan_ip()}:{self.port}/r/{token}", expires_at=expires)

    def _row(self, token: str) -> tuple[str, str, datetime] | None:
        """(file, mime, expires_at) of a live result, else None."""
        with self._conn() as c:
            row = c.execute("SELECT file, mime, expires_at FROM results WHERE token = ?", (token,)).fetchone()
        if not row:
            return None
        expires = datetime.fromisoformat(row[2])
        if expires <= datetime.now(timezone.utc) or not (self.dir / row[0]).exists():
            return None
        return row[0], row[1], expires

    def load(self, token: str) -> tuple[bytes, str] | None:
        row = self._row(token)
        return ((self.dir / row[0]).read_bytes(), row[1]) if row else None

    def info(self, token: str) -> StoredResult | None:
        row = self._row(token)
        if not row:
            return None
        return StoredResult(token=token, url=f"http://{lan_ip()}:{self.port}/r/{token}", expires_at=row[2])

    def delete(self, token: str) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT file FROM results WHERE token = ?", (token,)).fetchone()
            if not row:
                return False
            (self.dir / row[0]).unlink(missing_ok=True)
            c.execute("DELETE FROM results WHERE token = ?", (token,))
        return True

    def purge_expired(self, stray_grace_s: float = 300) -> int:
        """Expired results, plus files no row points to (e.g. after a crash mid-save) once they
        are older than `stray_grace_s` (so a save in progress is never touched)."""
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as c:
            rows = c.execute("SELECT token, file FROM results WHERE expires_at <= ?", (now,)).fetchall()
            for _, name in rows:
                (self.dir / name).unlink(missing_ok=True)
            c.execute("DELETE FROM results WHERE expires_at <= ?", (now,))
            known = {r[0] for r in c.execute("SELECT file FROM results")}
        removed = len(rows)
        cutoff = time.time() - stray_grace_s
        for f in self.dir.iterdir():
            if f.is_file() and f.name not in known and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
        return removed
