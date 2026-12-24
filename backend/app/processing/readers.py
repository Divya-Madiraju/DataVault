"""Chunked dataframe readers and schema inference across supported dataset formats."""

import hashlib
import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.exceptions import BadRequestError, UnprocessableError


def infer_logical_type(series: pd.Series) -> str:
    """Map a pandas Series dtype to a normalized DataVault logical column type."""
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    non_null = series.dropna()
    if non_null.empty:
        return "null"
    if pd.api.types.is_string_dtype(series) or series.dtype == object:
        sample = non_null.head(50).astype(str)
        numeric_coerced = pd.to_numeric(sample, errors="coerce")
        if numeric_coerced.notna().all():
            return "float" if sample.str.contains(r"\.").any() else "integer"
        try:
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() >= 0.85 and sample.str.contains(r"[-/:]").mean() >= 0.85:
                return "datetime"
        except Exception:
            return "string"
    return "string"


def extract_schema(df: pd.DataFrame) -> tuple[list[dict[str, Any]], str]:
    """Extract normalized column schema descriptors and deterministic SHA-256 hash."""
    columns: list[dict[str, Any]] = []
    for idx, col in enumerate(df.columns):
        series = df[col]
        non_null = series.dropna().head(5).astype(str).tolist()
        columns.append(
            {
                "name": str(col),
                "position": idx,
                "inferred_type": infer_logical_type(series),
                "nullable": bool(series.isna().any()),
                "sample_values": [v[:120] for v in non_null],
            }
        )
    canonical = json.dumps(
        [(c["name"], c["inferred_type"]) for c in columns],
        sort_keys=False,
    )
    schema_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return columns, schema_hash


def iter_dataframe_chunks_from_bytes(
    data: bytes,
    file_format: str,
    *,
    chunk_size: int = 5000,
    max_rows: int | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield bounded DataFrame chunks from stored bytes without duplicating full copies."""
    emitted = 0
    fmt = file_format.lower()

    if fmt == "zip":
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            members = [i for i in zf.infolist() if not i.is_dir()]
            if not members:
                raise BadRequestError("ZIP archive contains no readable data files.")
            member = members[0]
            member_ext = Path(member.filename).suffix.lower().lstrip(".")
            if member_ext == "ndjson":
                member_ext = "jsonl"
            inner_bytes = zf.read(member.filename)
            yield from iter_dataframe_chunks_from_bytes(
                inner_bytes, member_ext, chunk_size=chunk_size, max_rows=max_rows
            )
            return

    if fmt == "csv":
        try:
            reader = pd.read_csv(io.BytesIO(data), chunksize=chunk_size, low_memory=False)
            for chunk in reader:
                if max_rows is not None and emitted + len(chunk) > max_rows:
                    yield chunk.iloc[: max_rows - emitted]
                    return
                emitted += len(chunk)
                yield chunk
            return
        except Exception as exc:
            raise UnprocessableError(f"Failed to parse CSV dataset: {exc}") from exc

    if fmt == "jsonl":
        try:
            reader = pd.read_json(io.BytesIO(data), lines=True, chunksize=chunk_size)
            for chunk in reader:
                if max_rows is not None and emitted + len(chunk) > max_rows:
                    yield chunk.iloc[: max_rows - emitted]
                    return
                emitted += len(chunk)
                yield chunk
            return
        except Exception as exc:
            raise UnprocessableError(f"Failed to parse JSONL dataset: {exc}") from exc

    if fmt == "json":
        try:
            parsed = json.loads(data.decode("utf-8"))
            if isinstance(parsed, list):
                df = pd.json_normalize(parsed)
            elif isinstance(parsed, dict):
                list_val = next((v for v in parsed.values() if isinstance(v, list)), None)
                df = (
                    pd.json_normalize(list_val)
                    if list_val is not None
                    else pd.json_normalize([parsed])
                )
            else:
                raise UnprocessableError("JSON payload must be an object or array of objects.")
        except UnprocessableError:
            raise
        except Exception as exc:
            raise UnprocessableError(f"Failed to parse JSON dataset: {exc}") from exc
    elif fmt == "xlsx":
        try:
            df = pd.read_excel(io.BytesIO(data), engine="openpyxl")
        except Exception as exc:
            raise UnprocessableError(f"Failed to parse XLSX dataset: {exc}") from exc
    elif fmt == "parquet":
        try:
            df = pd.read_parquet(io.BytesIO(data))
        except Exception as exc:
            raise UnprocessableError(
                f"Failed to parse Parquet dataset (ensure pyarrow is installed): {exc}"
            ) from exc
    elif fmt == "txt":
        text = data.decode("utf-8", errors="replace")
        lines = [line for line in text.splitlines() if line.strip()]
        df = pd.DataFrame({"line_number": range(1, len(lines) + 1), "text": lines})
    else:
        raise BadRequestError(f"Unsupported format '{file_format}'.")

    if max_rows is not None:
        df = df.iloc[:max_rows]
    for start in range(0, len(df), chunk_size):
        yield df.iloc[start : start + chunk_size]


def load_dataframe_from_bytes(
    data: bytes, file_format: str, *, max_rows: int | None = None
) -> pd.DataFrame:
    """Materialize a DataFrame (optionally row-capped) from stored dataset bytes."""
    chunks = list(iter_dataframe_chunks_from_bytes(data, file_format, max_rows=max_rows))
    if not chunks:
        return pd.DataFrame()
    return pd.concat(chunks, ignore_index=True)


def inspect_dataset_bytes(
    data: bytes, file_format: str, *, sample_rows: int = 500
) -> tuple[int, int, list[dict[str, Any]], str]:
    """Count total rows, infer schema from bounded sample, and compute schema hash."""
    total_rows = 0
    sample_df: pd.DataFrame | None = None
    for chunk in iter_dataframe_chunks_from_bytes(data, file_format, chunk_size=5000):
        total_rows += len(chunk)
        if sample_df is None:
            sample_df = chunk.head(sample_rows)
        elif len(sample_df) < sample_rows:
            sample_df = pd.concat(
                [sample_df, chunk.head(sample_rows - len(sample_df))], ignore_index=True
            )
    if sample_df is None:
        return 0, 0, [], hashlib.sha256(b"[]").hexdigest()
    columns, schema_hash = extract_schema(sample_df)
    return total_rows, len(columns), columns, schema_hash
