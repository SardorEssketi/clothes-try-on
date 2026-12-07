"""samples/catalog.yaml -> Product list. Used by cli.seed_catalog (into SQLite) and, when hosted,
read directly by YamlCatalog (no database seeding step on Vercel)."""
from __future__ import annotations

from pathlib import Path

import yaml

from app.catalog.base import CatalogAdapter, Product, Section
from app.catalog.sample import ProductImages
from app.config import ROOT


def load_catalog_yaml(file: Path, products_dir: str) -> tuple[list[Product], list[str]]:
    """(products, errors). Every product is sample data unless the row says `sample: false`."""
    from app.outfit import get_rules
    with open(file, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    rules = get_rules()
    products, errors = [], []
    for row in data["products"]:
        if row["category"] not in rules.slots:
            errors.append(f"{row['id']}: unknown slot {row['category']!r}")
            continue
        if row["section"] not in ("men", "women", "unisex"):
            errors.append(f"{row['id']}: bad section {row['section']!r}")
            continue
        products.append(Product(
            id=row["id"], name=row["name"], category=row["category"], subtype=row["subtype"],
            section=row["section"], price=int(row["price"]), sizes=[str(s) for s in row["sizes"]],
            image_path=f"{products_dir}/{row['image']}",
            is_sample=bool(row.get("sample", True)),
            image_source=str(row.get("image_source", "commons")),
        ))
    return products, errors


class YamlCatalog(ProductImages, CatalogAdapter):
    """Read-only catalog straight from the YAML file, in memory. Same filtering and image lookup
    as SampleCatalog (prepped image if present, else the original)."""

    def __init__(self, file: Path, products_dir: str, prepped_dir: Path | None = None):
        products, errors = load_catalog_yaml(file, products_dir)
        if errors:
            raise ValueError("catalog errors: " + "; ".join(errors))
        self.products = sorted(products, key=lambda p: (p.category, p.section, p.id))
        self.by_id = {p.id: p for p in products}
        self.prepped_dir = prepped_dir

    def list_products(self, section: Section | None = None, category: str | None = None) -> list[Product]:
        out = self.products
        if section in ("men", "women"):
            out = [p for p in out if p.section in (section, "unisex")]
        elif section == "unisex":
            out = [p for p in out if p.section == "unisex"]
        if category:
            out = [p for p in out if p.category == category]
        return list(out)

    def get_product(self, product_id: str) -> Product | None:
        return self.by_id.get(product_id)


DEFAULT_FILE = ROOT / "samples" / "catalog.yaml"
