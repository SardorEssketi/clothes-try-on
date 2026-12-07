"""Load samples/catalog.yaml into the SQLite sample catalog and report missing images.

Usage (from backend/):
    python -m cli.seed_catalog                   # load / update the sample products
    python -m cli.seed_catalog --remove-samples  # delete every product marked as sample data

Every product from samples/catalog.yaml is stored with is_sample = 1, and with its
image_source (commons | generated | provided), so all of it can be removed in one step
when the real store catalog is connected.
"""
from __future__ import annotations

import sys

import yaml

from app.catalog.base import Product
from app.catalog.sample import SampleCatalog
from app.config import ROOT, path, settings
from app.outfit import get_rules


def main() -> int:
    cfg = settings()["catalog"]
    if "--remove-samples" in sys.argv[1:]:
        n = SampleCatalog(path(cfg["db_path"])).remove_samples()
        print(f"Removed {n} sample products from {cfg['db_path']}.")
        return 0
    products_dir = cfg["products_dir"]
    with open(ROOT / "samples" / "catalog.yaml", encoding="utf-8") as f:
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
    if errors:
        print("Catalog errors:\n  " + "\n  ".join(errors))
        return 1

    catalog = SampleCatalog(path(cfg["db_path"]))
    catalog.upsert(products)
    missing = [p.image_path for p in products if catalog.image_file(p) is None]
    print(f"Loaded {len(products)} products into {cfg['db_path']}.")
    if missing:
        print(f"{len(missing)} product images not found yet (the UI shows a placeholder):")
        for m in missing:
            print(f"  {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
