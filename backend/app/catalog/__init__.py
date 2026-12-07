import os

from app.catalog.base import CatalogAdapter, Product
from app.cloud import is_cloud
from app.config import path, settings


def get_catalog() -> CatalogAdapter:
    """`admin`: the products the owner manages in the admin panel (hosted always; on the PC from
    data/store.sqlite, filled once by cli.import_products). `sample`: catalog.yaml, as before.
    KIOSK_CATALOG overrides settings.yaml (the tests use the sample catalog)."""
    cfg = settings()["catalog"]
    adapter = os.environ.get("KIOSK_CATALOG") or cfg["adapter"]
    if is_cloud() or adapter == "admin":
        from app.catalog.db_catalog import DbCatalog
        from app.db import get_store_db
        return DbCatalog(get_store_db())
    if adapter == "sample":
        from app.catalog.sample import SampleCatalog
        return SampleCatalog(path(cfg["db_path"]), prepped_dir=path(cfg["prepped_dir"]))
    raise ValueError(f"Unknown catalog adapter: {adapter}")


__all__ = ["CatalogAdapter", "Product", "get_catalog"]
