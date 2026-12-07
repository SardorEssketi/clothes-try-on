"""Run the product image prep on catalog images (originals stay as they are).

    python -m cli.prep_products            # every product with an image
    python -m cli.prep_products ID ...     # only these products

Writes <prepped_dir>/<id>.jpg (config: catalog.prepped_dir). Lists products whose original
background is not white: those still need background removal.
"""
from __future__ import annotations

import sys

from app.catalog import get_catalog
from app.config import path, settings
from app.imaging.product_prep import get_background_remover, prep_product


def prep(ids: list[str] | None = None) -> tuple[int, list[str], list[str]]:
    s = settings()
    cfg = s["product_prep"]
    out_dir = path(s["catalog"]["prepped_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = get_catalog()
    products = catalog.list_products()
    if ids:
        products = [p for p in products if p.id in ids]
    done, not_white, missing = 0, [], []
    remover = get_background_remover(cfg.get("background_removal"))
    for p in products:
        src = catalog.original_file(p)
        if src is None:
            missing.append(p.id)
            continue
        im, white = prep_product(src, int(cfg["size"]), float(cfg["margin"]), int(cfg["white_threshold"]), remover)
        im.save(out_dir / f"{p.id}.jpg", "JPEG", quality=90, optimize=True)
        done += 1
        if not white:
            not_white.append(p.id)
    return done, not_white, missing


def main() -> int:
    done, not_white, missing = prep(sys.argv[1:] or None)
    print(f"Prepped {done} product images into {settings()['catalog']['prepped_dir']}/.")
    if missing:
        print(f"No original image yet ({len(missing)}): {', '.join(missing)}")
    if not_white:
        print(f"Background is not plain white ({len(not_white)}), needs background removal: {', '.join(not_white)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
