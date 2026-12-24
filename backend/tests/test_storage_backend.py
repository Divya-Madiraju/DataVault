"""Unit tests for local object storage backend and path-traversal guards."""

import io
from pathlib import Path

import pytest

from app.core.exceptions import BadRequestError, NotFoundError
from app.storage.base import validate_storage_key
from app.storage.local import LocalStorageBackend


@pytest.mark.unit
def test_validate_storage_key_blocks_traversal() -> None:
    assert validate_storage_key("org1/ds1/v1/data.csv") == "org1/ds1/v1/data.csv"
    for bad in ("../secret", "org1/../../etc/passwd", "a\x00b", "bad key with spaces"):
        with pytest.raises(BadRequestError):
            validate_storage_key(bad)


@pytest.mark.unit
def test_local_storage_stream_roundtrip_and_delete(tmp_path: Path) -> None:
    backend = LocalStorageBackend(tmp_path / "store")
    payload = b"id,name\n1,Alice\n2,Bob\n" * 100
    written = backend.put_stream("org/ds/v1/file.csv", io.BytesIO(payload))
    assert written == len(payload)
    assert backend.exists("org/ds/v1/file.csv") is True

    chunks = list(backend.iter_chunks("org/ds/v1/file.csv", chunk_size=128))
    assert len(chunks) > 1
    assert b"".join(chunks) == payload
    assert backend.read_bytes("org/ds/v1/file.csv", max_bytes=10) == payload[:10]

    backend.delete("org/ds/v1/file.csv")
    assert backend.exists("org/ds/v1/file.csv") is False
    with pytest.raises(NotFoundError):
        backend.read_bytes("org/ds/v1/file.csv")
