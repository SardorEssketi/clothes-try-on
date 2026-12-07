from app.catalog.base import CatalogAdapter, Product
from app.cloud import is_cloud
from app.config import path, settings


def get_catalog() -> CatalogAdapter:
    cfg = settings()["catalog"]
    if is_cloud():
        # Hosted: the products the owner manages in the admin panel (cli.import_products loads the samples).
        from app.catalog.db_catalog import DbCatalog
        from app.db import get_db
        return DbCatalog(get_db())
    if cfg["adapter"] == "sample":
        from app.catalog.sample import SampleCatalog
        return SampleCatalog(path(cfg["db_path"]), prepped_dir=path(cfg["prepped_dir"]))
    raise ValueError(f"Unknown catalog adapter: {cfg['adapter']}")


__all__ = ["CatalogAdapter", "Product", "get_catalog"]
