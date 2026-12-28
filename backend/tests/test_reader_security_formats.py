"""Unit tests for ingestion security guards (ZIP bombs, traversal, spoofing) and readers."""

import io
import zipfile

import pandas as pd
import pytest

from app.core.exceptions import BadRequestError, PayloadTooLargeError, UnsupportedMediaError
from app.processing.readers import inspect_dataset_bytes, load_dataframe_from_bytes
from app.storage.ingestion import inspect_bytes_upload, inspect_zip_safety


def _build_zip(entries: dict[str, bytes], compress: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compress) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


@pytest.mark.unit
def test_zip_traversal_disallowed_members_and_bomb_ratio_rejected() -> None:
    traversal = _build_zip({"../../etc/passwd.csv": b"id\n1\n"})
    with pytest.raises(BadRequestError, match="Unsafe path"):
        inspect_zip_safety(io.BytesIO(traversal))

    win_traversal = _build_zip({"foo\\..\\bar.csv": b"id\n1\n"})
    with pytest.raises(BadRequestError, match="Unsafe path"):
        inspect_zip_safety(io.BytesIO(win_traversal))

    bad_member = _build_zip({"payload.exe": b"binary"})
    with pytest.raises(UnsupportedMediaError, match="Unsupported file type"):
        inspect_zip_safety(io.BytesIO(bad_member))

    too_many = _build_zip({f"f{i}.csv": b"a\n1\n" for i in range(6)})
    with pytest.raises(BadRequestError, match="maximum allowed file count"):
        inspect_zip_safety(io.BytesIO(too_many), max_files=5)

    # Highly compressible repeated bytes trigger decompression bomb ratio defense
    bomb_payload = _build_zip({"bomb.csv": b"0" * 50_000})
    with pytest.raises(BadRequestError, match="compression ratio"):
        inspect_zip_safety(io.BytesIO(bomb_payload), max_compression_ratio=10.0)

    over_size = _build_zip({"big.csv": b"1" * 1000}, compress=zipfile.ZIP_STORED)
    with pytest.raises(PayloadTooLargeError, match="uncompressed content"):
        inspect_zip_safety(io.BytesIO(over_size), max_uncompressed_bytes=500)


@pytest.mark.unit
def test_spoofed_executables_and_magic_header_mismatches_rejected() -> None:
    with pytest.raises(UnsupportedMediaError, match="Executable"):
        inspect_bytes_upload("fake.csv", b"MZ\x90\x00evil-pe")

    with pytest.raises(UnsupportedMediaError, match="Executable"):
        inspect_bytes_upload("fake.json", b"\x7fELF\x02\x01\x01\x00")

    with pytest.raises(UnsupportedMediaError, match="Executable"):
        inspect_bytes_upload("script.txt", b"#!/bin/sh\nrm -rf /\n")

    with pytest.raises(UnsupportedMediaError, match="Parquet"):
        inspect_bytes_upload("spoof.parquet", b"not-parquet-bytes")

    with pytest.raises(UnsupportedMediaError, match="Compressed binary"):
        inspect_bytes_upload("gzipped.csv", b"\x1f\x8b\x08\x00dummy")


@pytest.mark.unit
def test_supported_readers_xlsx_jsonl_json_txt_and_zip_roundtrip() -> None:
    # XLSX roundtrip
    xlsx_buf = io.BytesIO()
    pd.DataFrame({"sku": ["A1", "A2"], "qty": [10, 20]}).to_excel(
        xlsx_buf, index=False, engine="openpyxl"
    )
    xlsx_df = load_dataframe_from_bytes(xlsx_buf.getvalue(), "xlsx")
    assert list(xlsx_df["sku"]) == ["A1", "A2"]

    # JSONL with max_rows truncation
    jsonl_bytes = b'{"id": 1, "name": "a"}\n{"id": 2, "name": "b"}\n{"id": 3, "name": "c"}\n'
    jsonl_df = load_dataframe_from_bytes(jsonl_bytes, "jsonl", max_rows=2)
    assert len(jsonl_df) == 2

    # Nested JSON array
    json_df = load_dataframe_from_bytes(b'{"records": [{"k": 1}, {"k": 2}]}', "json")
    assert len(json_df) == 2 and list(json_df["k"]) == [1, 2]

    # TXT skips blank lines
    txt_df = load_dataframe_from_bytes(b"alpha\n\nbeta\n", "txt")
    assert list(txt_df["text"]) == ["alpha", "beta"]

    # Safe ZIP wrapping inner CSV
    zip_bytes = _build_zip({"inner/clean.csv": b"id,score\n1,99.5\n2,88.0\n"})
    meta = inspect_bytes_upload("archive.zip", zip_bytes)
    assert meta.zip_members == ["inner/clean.csv"]
    total_rows, col_count, cols, _ = inspect_dataset_bytes(zip_bytes, "zip")
    assert total_rows == 2
    assert col_count == 2
    assert [c["inferred_type"] for c in cols] == ["integer", "float"]
