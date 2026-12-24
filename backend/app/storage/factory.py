"""Factory selecting configured StorageBackend implementation."""

from app.core.config import Settings, get_settings
from app.storage.base import StorageBackend
from app.storage.local import LocalStorageBackend
from app.storage.s3 import S3StorageBackend


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Instantiate StorageBackend matching application settings."""
    cfg = settings or get_settings()
    if cfg.storage_backend == "s3":
        return S3StorageBackend(cfg)
    return LocalStorageBackend(cfg.local_storage_path)
