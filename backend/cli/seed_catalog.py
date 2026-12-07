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

from app.catalog.sample import SampleCatalog
from app.catalog.yaml_file import load_catalog_yaml
from app.config import ROOT, path, settings


def main() -> int:
    cfg = settings()["catalog"]
    if "--remove-samples" in sys.argv[1:]:
        n = SampleCatalog(path(cfg["db_path"])).remove_samples()
        print(f"Removed {n} sample products from {cfg['db_path']}.")
        return 0
    products, errors = load_catalog_yaml(ROOT / "samples" / "catalog.yaml", cfg["products_dir"])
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
