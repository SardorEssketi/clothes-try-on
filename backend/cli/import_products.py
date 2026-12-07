"""One-time import: the sample products from samples/catalog.yaml into the hosted products table,
with the cleaned-up photos from this PC, uploaded to Vercel Blob.

Run on the kiosk PC (from backend/), after Blob and Neon are connected to the Vercel project:

    vercel link --project clothes-try-on                          # once, from the project root
    vercel env pull .env.vercel --environment=production          # from the project root
    .\\.venv\\Scripts\\python -m cli.import_products --dry-run      # shows what it would do
    .\\.venv\\Scripts\\python -m cli.import_products                # imports

It reads DATABASE_URL and BLOB_READ_WRITE_TOKEN from ../.env.vercel (or --env-file).
Photo: data/products/<id>.jpg (the prepped copy made by cli.prep_products) when it exists, else the
original. The original from samples/products/ is uploaded too (original_photo_url).
Safe to run again: products already in the table (same id) are skipped, nothing is duplicated.
Products keep the catalog order (upload order on the kiosk). Name: the kiosk's default language.
"""
from __future__ import annotations

import argparse
import mimetypes
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from app.blobstore import put
from app.catalog.db_catalog import DbCatalog
from app.catalog.sample import ProductImages
from app.catalog.yaml_file import DEFAULT_FILE, load_catalog_yaml
from app.config import ROOT, path, settings
from app.db import Database


def main(argv: list[str] | None = None, upload=put) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env-file", default=str(ROOT / ".env.vercel"), help="file with DATABASE_URL and BLOB_READ_WRITE_TOKEN")
    ap.add_argument("--dry-run", action="store_true", help="list what would be imported, change nothing")
    args = ap.parse_args(argv)

    if Path(args.env_file).exists():
        load_dotenv(args.env_file, override=True)
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        print(f"DATABASE_URL not found (looked in {args.env_file} and the environment).")
        return 1
    if not args.dry_run and not os.environ.get("BLOB_READ_WRITE_TOKEN"):
        print("BLOB_READ_WRITE_TOKEN not found: connect a Blob store to the project, then pull the env again.")
        return 1

    s = settings()
    cfg = s["catalog"]
    lang = s["kiosk"]["default_language"]
    products, errors = load_catalog_yaml(DEFAULT_FILE, cfg["products_dir"])
    if errors:
        print("Catalog errors:\n  " + "\n  ".join(errors))
        return 1

    images = ProductImages()
    images.prepped_dir = path(cfg["prepped_dir"])
    catalog = DbCatalog(Database(url))
    base = datetime.now(timezone.utc)
    added = skipped = missing = 0
    for i, p in enumerate(products):
        if catalog.exists(p.id):
            skipped += 1
            continue
        photo = images.image_file(p)
        original = images.original_file(p)
        if photo is None:
            missing += 1
            print(f"  no image, not imported: {p.id}")
            continue
        if args.dry_run:
            print(f"  would import {p.id}: {photo.relative_to(ROOT)}")
            added += 1
            continue
        photo_url = upload(f"products/{p.id}.jpg", photo.read_bytes(), _mime(photo))
        original_url = None
        if original is not None and original != photo:
            original_url = upload(f"products/originals/{p.id}{original.suffix}", original.read_bytes(), _mime(original))
        catalog.create({"name": p.name.get(lang) or p.name.get("en"), "category": p.category, "gender": p.section,
                        "type": p.subtype, "photo_url": photo_url, "original_photo_url": original_url,
                        "sizes": p.sizes, "visible": True},
                       product_id=p.id, created_at=(base + timedelta(milliseconds=i)).isoformat())
        added += 1
        print(f"  imported {p.id}")
    verb = "would import" if args.dry_run else "imported"
    print(f"Done: {verb} {added}, already there {skipped}, without an image {missing}.")
    return 0


def _mime(f: Path) -> str:
    return mimetypes.guess_type(f.name)[0] or "image/jpeg"


if __name__ == "__main__":
    sys.exit(main())
