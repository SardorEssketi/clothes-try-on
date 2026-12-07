from app.config import path, settings
from app.storage.base import StorageAdapter, StoredResult


def get_storage() -> StorageAdapter:
    s = settings()
    cfg = s["storage"]
    if cfg["mode"] == "lan":
        from app.storage.lan import LanStorage
        return LanStorage(
            results_dir=path(cfg["results_dir"]),
            db_path=path(s["catalog"]["db_path"]),
            port=int(cfg["port"]),
            ttl_hours=int(cfg["link_ttl_hours"]),
        )
    raise ValueError(f"Unknown storage mode: {cfg['mode']}")


__all__ = ["StorageAdapter", "StoredResult", "get_storage"]
