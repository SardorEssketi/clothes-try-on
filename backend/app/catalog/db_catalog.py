"""Products in the database (hosted mode): what the owner manages in the admin panel.

The kiosk sees only visible products, in upload order. Photos live in Vercel Blob; the kiosk
loads them straight from the Blob CDN, and the try-on call downloads them once per function
instance (cached in the temp folder).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from app.blobstore import is_blob_url
from app.catalog.base import CatalogAdapter, Product, Section
from app.db import Database

GENDERS = ("men", "women", "unisex")

SCHEMA = """CREATE TABLE IF NOT EXISTS products (
    id                 TEXT PRIMARY KEY,
    name               TEXT,
    category           TEXT NOT NULL,
    gender             TEXT NOT NULL CHECK (gender IN ('men','women','unisex')),
    type               TEXT,
    photo_url          TEXT NOT NULL,
    original_photo_url TEXT,
    colours            TEXT,            -- JSON list or NULL
    sizes              TEXT,            -- JSON list or NULL
    visible            INTEGER NOT NULL DEFAULT 1,
    created_at         TEXT NOT NULL
)"""

FIELDS = ("name", "category", "gender", "type", "photo_url", "original_photo_url", "colours", "sizes", "visible")


_last = datetime.min.replace(tzinfo=timezone.utc)


def _now() -> str:
    """Creation time, strictly later than the last one made here: two products added within one
    clock tick still keep the order they were added in (the kiosk lists them by it)."""
    global _last
    _last = max(datetime.now(timezone.utc), _last + timedelta(microseconds=1))
    return _last.isoformat()


def _list_in(v: Any) -> str | None:
    return json.dumps([str(x) for x in v]) if v else None


def _list_out(v: str | None) -> list[str]:
    return json.loads(v) if v else []


class DbCatalog(CatalogAdapter):
    def __init__(self, db: Database, cache_dir: Path | None = None):
        self.db = db
        self.cache_dir = cache_dir or Path(tempfile.gettempdir()) / "kiosk-products"
        with db.connect() as c:
            c.create_table(SCHEMA)

    # ---- rows ----

    @staticmethod
    def row_dict(r: Any) -> dict[str, Any]:
        """A product as the admin panel sees it."""
        return {"id": r["id"], "name": r["name"], "category": r["category"], "gender": r["gender"],
                "type": r["type"], "photo_url": r["photo_url"], "original_photo_url": r["original_photo_url"],
                "colours": _list_out(r["colours"]), "sizes": _list_out(r["sizes"]),
                "visible": bool(r["visible"]), "created_at": r["created_at"]}

    @staticmethod
    def _product(r: Any) -> Product:
        """A product as the kiosk sees it. One name for every language (empty = the UI shows the
        category); no price."""
        name = r["name"] or ""
        return Product(id=r["id"], name={"uz": name, "ru": name, "en": name}, category=r["category"],
                       subtype=r["type"] or "", section=r["gender"], price=None, sizes=_list_out(r["sizes"]),
                       image_path=r["photo_url"], image_source="store", colours=_list_out(r["colours"]))

    # ---- kiosk (CatalogAdapter) ----

    def list_products(self, section: Section | None = None, category: str | None = None) -> list[Product]:
        q, args = "SELECT * FROM products WHERE visible = 1", []
        if section in ("men", "women"):
            q += " AND gender IN (?, 'unisex')"
            args.append(section)
        elif section == "unisex":
            q += " AND gender = 'unisex'"
        if category:
            q += " AND category = ?"
            args.append(category)
        q += " ORDER BY created_at, id"
        with self.db.connect() as c:
            return [self._product(r) for r in c.execute(q, args).fetchall()]

    def get_product(self, product_id: str) -> Product | None:
        with self.db.connect() as c:
            r = c.execute("SELECT * FROM products WHERE id = ? AND visible = 1", (product_id,)).fetchone()
        return self._product(r) if r else None

    def has_image(self, product: Product) -> bool:
        from app.media import local_path
        return is_blob_url(product.image_path) or local_path(product.image_path) is not None

    def image_url(self, product: Product) -> str:
        return product.image_path

    def image_file(self, product: Product) -> Path | None:
        """The photo for the try-on call: on the PC the file in data/media/; hosted, downloaded from
        Blob once, then reused."""
        from app.media import local_path
        url = product.image_path
        if (f := local_path(url)) is not None:
            return f
        if not is_blob_url(url):
            return None
        f = self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".img")
        if not f.exists():
            r = httpx.get(url, timeout=30, follow_redirects=False)
            r.raise_for_status()
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".part")
            tmp.write_bytes(r.content)
            tmp.replace(f)
        return f

    # ---- admin ----

    def list_all(self, category: str | None = None, gender: str | None = None) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM products WHERE 1=1", []
        if category:
            q += " AND category = ?"
            args.append(category)
        if gender:
            q += " AND gender = ?"
            args.append(gender)
        q += " ORDER BY created_at, id"
        with self.db.connect() as c:
            return [self.row_dict(r) for r in c.execute(q, args).fetchall()]

    def get(self, product_id: str) -> dict[str, Any] | None:
        with self.db.connect() as c:
            r = c.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self.row_dict(r) if r else None

    def exists(self, product_id: str) -> bool:
        return self.get(product_id) is not None

    def create(self, data: dict[str, Any], product_id: str | None = None, created_at: str | None = None) -> dict[str, Any]:
        pid = product_id or secrets.token_hex(8)
        with self.db.connect() as c:
            c.execute("INSERT INTO products (id, name, category, gender, type, photo_url, original_photo_url,"
                      " colours, sizes, visible, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (pid, data.get("name") or None, data["category"], data["gender"], data.get("type") or None,
                       data["photo_url"], data.get("original_photo_url") or None, _list_in(data.get("colours")),
                       _list_in(data.get("sizes")), int(data.get("visible", True)), created_at or _now()))
        return self.get(pid)  # type: ignore[return-value]

    def update(self, product_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        sets, args = [], []
        for k, v in changes.items():
            if k not in FIELDS:
                continue
            if k in ("colours", "sizes"):
                v = _list_in(v)
            elif k == "visible":
                v = int(bool(v))
            elif k in ("name", "type", "original_photo_url"):
                v = v or None
            sets.append(f"{k} = ?")
            args.append(v)
        if sets:
            with self.db.connect() as c:
                c.execute(f"UPDATE products SET {', '.join(sets)} WHERE id = ?", (*args, product_id))
        return self.get(product_id)

    def delete(self, product_id: str) -> dict[str, Any] | None:
        """Delete the row; returns what it was (so the caller can delete its files)."""
        row = self.get(product_id)
        if row:
            with self.db.connect() as c:
                c.execute("DELETE FROM products WHERE id = ?", (product_id,))
        return row
