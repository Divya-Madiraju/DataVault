"""Local filesystem storage backend for development and automated testing."""

import io
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from app.core.exceptions import NotFoundError, StorageError
from app.storage.base import StorageBackend, validate_storage_key


class LocalStorageBackend(StorageBackend):
    """Stores dataset objects safely inside a confined root directory."""

    def __init__(self, root_path: str | Path) -> None:
        self.root = Path(root_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        safe_key = validate_storage_key(key)
        candidate = (self.root / safe_key).resolve()
        if self.root not in candidate.parents and candidate != self.root:
            raise StorageError("Resolved storage path escapes storage root.")
        return candidate

    def put_stream(
        self, key: str, stream: BinaryIO, *, content_type: str = "application/octet-stream"
    ) -> int:
        _ = content_type
        dest = self._resolve(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        try:
            with dest.open("wb") as handle:
                while True:
                    chunk = stream.read(1_048_576)
                    if not chunk:
                        break
                    handle.write(chunk)
                    written += len(chunk)
            return written
        except OSError as exc:
            raise StorageError(f"Failed to write storage object: {exc}") from exc

    def put_bytes(
        self, key: str, data: bytes, *, content_type: str = "application/octet-stream"
    ) -> int:
        return self.put_stream(key, io.BytesIO(data), content_type=content_type)

    def iter_chunks(self, key: str, chunk_size: int = 1_048_576) -> Iterator[bytes]:
        path = self._resolve(key)
        if not path.is_file():
            raise NotFoundError("Stored dataset object not found.")
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    def read_bytes(self, key: str, *, max_bytes: int | None = None) -> bytes:
        path = self._resolve(key)
        if not path.is_file():
            raise NotFoundError("Stored dataset object not found.")
        with path.open("rb") as handle:
            return handle.read(max_bytes) if max_bytes is not None else handle.read()

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.is_file():
            path.unlink()
