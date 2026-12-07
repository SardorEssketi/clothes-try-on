from app.catalog.base import CatalogAdapter, Product
from app.cloud import is_cloud
from app.config import path, settings


def get_catalog() -> CatalogAdapter:
    cfg = settings()["catalog"]
    if is_cloud():
        from app.catalog.yaml_file import DEFAULT_FILE, YamlCatalog
        return YamlCatalog(DEFAULT_FILE, cfg["products_dir"], prepped_dir=path(cfg["prepped_dir"]))
    if cfg["adapter"] == "sample":
        from app.catalog.sample import SampleCatalog
        return SampleCatalog(path(cfg["db_path"]), prepped_dir=path(cfg["prepped_dir"]))
    raise ValueError(f"Unknown catalog adapter: {cfg['adapter']}")


__all__ = ["CatalogAdapter", "Product", "get_catalog"]
