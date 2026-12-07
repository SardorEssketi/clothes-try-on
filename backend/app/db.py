"""One small SQL layer for both places the backend runs.

Local kiosk: SQLite file (data/kiosk.sqlite). Hosted: Postgres (DATABASE_URL). SQL is written once
with `?` placeholders and portable syntax (ON CONFLICT ... DO UPDATE works in both); rows can be
read by column name in both. Binary columns use `blob_type` (BLOB / BYTEA).
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence


SCHEMA_LOCK = 0x736368656D61          # "schema": any table creation
BUDGET_LOCK = 0x6B696F736B           # "kiosk": the daily cap's count-then-insert


class Conn:
    def __init__(self, raw: Any, pg: bool):
        self.raw = raw
        self.pg = pg

    def execute(self, sql: str, args: Sequence[Any] = ()):
        if self.pg:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, tuple(args))

    def executemany(self, sql: str, rows: list[Sequence[Any]]) -> None:
        if self.pg:
            with self.raw.cursor() as cur:
                cur.executemany(sql.replace("?", "%s"), [tuple(r) for r in rows])
        else:
            self.raw.executemany(sql, rows)

    def create_table(self, sql: str) -> None:
        """CREATE TABLE IF NOT EXISTS, safe when two requests do it at once. Postgres is not: two
        first requests on a fresh database both create the table and one fails
        (UniqueViolation on pg_type_typname_nsp_index), so creation is serialised by a lock."""
        self.lock(SCHEMA_LOCK)
        self.execute(sql)

    def lock(self, key: int) -> None:
        """Serialise a check-then-insert across concurrent requests. Postgres: an advisory lock
        held until the transaction ends. SQLite: take the database write lock now (BEGIN
        IMMEDIATE) instead of at the first write, so a read-then-write cannot interleave."""
        if self.pg:
            self.raw.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
        elif not self.raw.in_transaction:
            self.raw.execute("BEGIN IMMEDIATE")


class Database:
    def __init__(self, target: str | Path):
        self.target = target
        self.pg = isinstance(target, str) and target.startswith(("postgres://", "postgresql://"))
        if not self.pg:
            Path(target).parent.mkdir(parents=True, exist_ok=True)

    @property
    def blob_type(self) -> str:
        return "BYTEA" if self.pg else "BLOB"

    @contextmanager
    def connect(self) -> Iterator[Conn]:
        """One transaction: committed on success, rolled back on error, always closed."""
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(self.target, row_factory=dict_row) as raw:   # commits / rolls back
                yield Conn(raw, pg=True)
        else:
            raw = sqlite3.connect(self.target)
            raw.row_factory = sqlite3.Row
            try:
                with raw:                                                       # commits / rolls back
                    yield Conn(raw, pg=False)
            finally:
                raw.close()


def as_bytes(value: Any) -> bytes:
    return bytes(value) if value is not None else b""


_db: Database | None = None


def get_db() -> Database:
    """Postgres when hosted, else the local SQLite file from settings."""
    global _db
    if _db is None:
        from app.cloud import database_url, is_cloud
        from app.config import path, settings
        _db = Database(database_url() if is_cloud() else path(settings()["catalog"]["db_path"]))
    return _db


_store: Database | None = None
STORE_FILE = "data/store.sqlite"


def get_store_db() -> Database:
    """The owner's data: products, ads, admin sign-in lockouts. Hosted: the same Postgres as the
    rest. On the PC: its own file, data/store.sqlite (data/kiosk.sqlite already has a `products`
    table of the old sample catalog, which the tests still use)."""
    global _store
    from app.cloud import is_cloud
    if is_cloud():
        return get_db()
    if _store is None:
        from app.config import path
        _store = Database(path(STORE_FILE))
    return _store
