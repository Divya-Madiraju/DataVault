"""Unit tests for storage key traversal defense, chunked streaming, and factory selection."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.storage.base import validate_storage_key
from app.storage.factory import get_storage_backend
from app.storage.local import LocalStorageBackend
from app.storage.s3 import S3StorageBackend


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "/",
        "../secret.csv",
        "orgs/../escape.csv",
        "orgs\\..\\escape.csv",
        "orgs/file\x00.csv",
        "orgs/bad$char.csv",
        "../",
    ],
)
def test_validate_storage_key_rejects_traversal_and_unsafe_chars(bad_key: str) -> None:
    with pytest.raises(BadRequestError):
        validate_storage_key(bad_key)


@pytest.mark.unit
def test_local_storage_streaming_bounds_not_found_and_idempotent_delete(tmp_path: Path) -> None:
    store = LocalStorageBackend(tmp_path)
    key = "/orgs/o1/datasets/d1/v1_data.csv"

    assert store.exists(key) is False
    with pytest.raises(NotFoundError):
        store.read_bytes("orgs/missing/object.csv")
    with pytest.raises(NotFoundError):
        list(store.iter_chunks("orgs/missing/object.csv"))

    payload = b"0123456789ABCDEF"
    written = store.put_bytes(key, payload)
    assert written == len(payload)
    assert store.exists(key) is True

    chunks = list(store.iter_chunks(key, chunk_size=5))
    assert chunks == [b"01234", b"56789", b"ABCDE", b"F"]
    assert store.read_bytes(key, max_bytes=6) == b"012345"

    # Normalized leading slash resolves safely inside root
    assert (tmp_path / "orgs/o1/datasets/d1/v1_data.csv").is_file()

    store.delete(key)
    assert store.exists(key) is False
    # Repeating delete does not raise
    store.delete(key)


@pytest.mark.unit
def test_storage_factory_selects_local_or_s3_backend(tmp_path: Path) -> None:
    local_cfg = Settings(
        app_env="test",
        storage_backend="local",
        local_storage_path=str(tmp_path / "obj"),
    )
    assert isinstance(get_storage_backend(local_cfg), LocalStorageBackend)

    s3_cfg = Settings(
        app_env="test",
        storage_backend="s3",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="minio",
        s3_secret_key="miniosecret",
        s3_bucket_name="datavault-test",
    )
    assert isinstance(get_storage_backend(s3_cfg), S3StorageBackend)
