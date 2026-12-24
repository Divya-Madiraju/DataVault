"""Abstract interface and key validation helpers for dataset object storage."""

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import BinaryIO

from app.core.exceptions import BadRequestError

_SAFE_KEY_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9/_\-.]{0,490}$")


def validate_storage_key(key: str) -> str:
    """Validate an object storage key and reject path traversal attempts."""
    normalized = key.replace("\\", "/").lstrip("/")
    if not normalized or ".." in normalized.split("/") or "\x00" in normalized:
        raise BadRequestError("Invalid storage object key.")
    if not _SAFE_KEY_PATTERN.match(normalized):
        raise BadRequestError("Storage object key contains disallowed characters.")
    return normalized


class StorageBackend(ABC):
    """Contract implemented by local filesystem and S3-compatible backends."""

    @abstractmethod
    def put_stream(
        self, key: str, stream: BinaryIO, *, content_type: str = "application/octet-stream"
    ) -> int:
        """Persist stream bytes under key and return total bytes written."""

    @abstractmethod
    def put_bytes(
        self, key: str, data: bytes, *, content_type: str = "application/octet-stream"
    ) -> int:
        """Persist raw bytes under key and return length."""

    @abstractmethod
    def iter_chunks(self, key: str, chunk_size: int = 1_048_576) -> Iterator[bytes]:
        """Stream object bytes in bounded chunks."""

    @abstractmethod
    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        """Read object bytes (optionally capped)."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if object exists."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete object if present."""
