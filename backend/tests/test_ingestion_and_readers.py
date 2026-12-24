"""Unit and security tests for file ingestion guards and chunked format readers."""

import io
import json
import zipfile

import pytest

from app.core.exceptions import BadRequestError, PayloadTooLargeError, UnsupportedMediaError
from app.processing.readers import inspect_dataset_bytes, load_dataframe_from_bytes
from app.storage.ingestion import (
    detect_format,
    inspect_bytes_upload,
    inspect_zip_safety,
    verify_magic_bytes,
)


@pytest.mark.unit
def test_format_detection_and_magic_byte_rejection() -> None:
    assert detect_format("sales.csv") == "csv"
    assert detect_format("events.ndjson") == "jsonl"
    with pytest.raises(UnsupportedMediaError):
        detect_format("malware.exe")
    with pytest.raises(UnsupportedMediaError):
        verify_magic_bytes("csv", b"MZ\x90\x00fake")
    with pytest.raises(UnsupportedMediaError):
        verify_magic_bytes("parquet", b"NOT_PARQUET")


@pytest.mark.security
def test_zip_safety_rejects_traversal_and_disallowed_members() -> None:
    buf_trav = io.BytesIO()
    with zipfile.ZipFile(buf_trav, "w") as zf:
        zf.writestr("../../etc/passwd", "root:x:0:0")
    with pytest.raises(BadRequestError, match="Unsafe path"):
        inspect_zip_safety(buf_trav)

    buf_exe = io.BytesIO()
    with zipfile.ZipFile(buf_exe, "w") as zf:
        zf.writestr("payload.sh", "#!/bin/sh\necho pwn")
    with pytest.raises(UnsupportedMediaError):
        inspect_zip_safety(buf_exe)

    buf_big = io.BytesIO()
    with zipfile.ZipFile(buf_big, "w") as zf:
        zf.writestr("big.csv", "a,b\n" + "1,2\n" * 500)
    with pytest.raises(PayloadTooLargeError):
        inspect_zip_safety(buf_big, max_uncompressed_bytes=100)


@pytest.mark.unit
def test_csv_json_jsonl_txt_zip_readers_and_schema_inference() -> None:
    csv_bytes = b"id,amount,active,created_at\n1,12.5,true,2026-01-01\n2,99.0,false,2026-01-02\n"
    rows, cols, schema, schema_hash = inspect_dataset_bytes(csv_bytes, "csv")
    assert rows == 2 and cols == 4 and len(schema_hash) == 64
    types = {c["name"]: c["inferred_type"] for c in schema}
    assert types["id"] == "integer"
    assert types["amount"] == "float"
    assert types["active"] == "boolean"
    assert types["created_at"] == "datetime"

    json_bytes = json.dumps([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]).encode("utf-8")
    assert len(load_dataframe_from_bytes(json_bytes, "json")) == 2

    jsonl_bytes = b'{"a": 1}\n{"a": 2}\n{"a": 3}\n'
    assert len(load_dataframe_from_bytes(jsonl_bytes, "jsonl", max_rows=2)) == 2

    txt_bytes = b"first log line\nsecond log line\n"
    assert len(load_dataframe_from_bytes(txt_bytes, "txt")) == 2

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("data.csv", csv_bytes)
    inspection = inspect_bytes_upload("bundle.zip", zbuf.getvalue())
    assert inspection.zip_members == ["data.csv"]
    assert len(load_dataframe_from_bytes(zbuf.getvalue(), "zip")) == 2
