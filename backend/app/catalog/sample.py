"""SampleCatalog: SQLite table + local image folder."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.catalog.base import CatalogAdapter, Product, Section
from app.config import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id         TEXT PRIMARY KEY,
    name_uz    TEXT NOT NULL,
    name_ru    TEXT NOT NULL,
    name_en    TEXT NOT NULL,
    category   TEXT NOT NULL,
    subtype    TEXT NOT NULL,
    section    TEXT NOT NULL CHECK (section IN ('men','women','unisex')),
    price      INTEGER NOT NULL,
    sizes      TEXT NOT NULL,          -- JSON array
    image_path TEXT NOT NULL,
    is_sample  INTEGER NOT NULL DEFAULT 0,   -- 1 = sample data, see remove_samples()
    image_source TEXT NOT NULL DEFAULT ''    -- commons | generated | provided | store
);
"""

# Columns added after the first version of the table (added in place on start-up).
MIGRATIONS = {
    "is_sample": "ALTER TABLE products ADD COLUMN is_sample INTEGER NOT NULL DEFAULT 0",
    "image_source": "ALTER TABLE products ADD COLUMN image_source TEXT NOT NULL DEFAULT ''",
}

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


class ProductImages:
    """Image lookup shared by the catalogs: the prepped image if it exists, else the original."""
    prepped_dir: Path | None = None

    def prepped_file(self, product: Product) -> Path | None:
        if self.prepped_dir is None:
            return None
        f = self.prepped_dir / f"{product.id}.jpg"
        return f if f.exists() else None

    def image_file(self, product: Product) -> Path | None:
        """The prepped image if it exists, else the original (any common image extension)."""
        prepped = self.prepped_file(product)
        if prepped is not None:
            return prepped
        return self.original_file(product)

    def original_file(self, product: Product) -> Path | None:
        p = ROOT / product.image_path
        if p.exists():
            return p
        for ext in IMAGE_EXTS:
            alt = p.with_suffix(ext)
            if alt.exists():
                return alt
        return None


class SampleCatalog(ProductImages, CatalogAdapter):
    def __init__(self, db_path: Path, prepped_dir: Path | None = None):
        self.db_path = db_path
        self.prepped_dir = prepped_dir      # output of the product image prep (cli.prep_products)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)
            have = {r["name"] for r in c.execute("PRAGMA table_info(products)")}
            for col, sql in MIGRATIONS.items():
                if col not in have:
                    c.execute(sql)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _row(r: sqlite3.Row) -> Product:
        return Product(
            id=r["id"],
            name={"uz": r["name_uz"], "ru": r["name_ru"], "en": r["name_en"]},
            category=r["category"],
            subtype=r["subtype"],
            section=r["section"],
            price=r["price"],
            sizes=json.loads(r["sizes"]),
            image_path=r["image_path"],
            is_sample=bool(r["is_sample"]),
            image_source=r["image_source"],
        )

    def upsert(self, products: list[Product]) -> None:
        with self._conn() as c:
            c.executemany(
                "INSERT OR REPLACE INTO products (id, name_uz, name_ru, name_en, category, subtype, section,"
                " price, sizes, image_path, is_sample, image_source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    (p.id, p.name["uz"], p.name["ru"], p.name["en"], p.category, p.subtype,
                     p.section, p.price, json.dumps(p.sizes), p.image_path, int(p.is_sample), p.image_source)
                    for p in products
                ],
            )

    def remove_samples(self) -> int:
        """Delete every product marked as sample data. Returns how many were removed."""
        with self._conn() as c:
            return c.execute("DELETE FROM products WHERE is_sample = 1").rowcount

    def list_products(self, section: Section | None = None, category: str | None = None) -> list[Product]:
        q, args = "SELECT * FROM products WHERE 1=1", []
        if section in ("men", "women"):
            q += " AND section IN (?, 'unisex')"
            args.append(section)
        elif section == "unisex":
            q += " AND section = 'unisex'"
        if category:
            q += " AND category = ?"
            args.append(category)
        q += " ORDER BY category, section, id"
        with self._conn() as c:
            return [self._row(r) for r in c.execute(q, args)]

    def get_product(self, product_id: str) -> Product | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self._row(r) if r else None
