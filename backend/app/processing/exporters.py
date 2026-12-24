"""Dataset export serializers supporting CSV, JSON, JSONL, XLSX, and optional Parquet."""

import io
import re

import pandas as pd

from app.core.exceptions import BadRequestError

SUPPORTED_EXPORT_FORMATS = ("csv", "json", "jsonl", "xlsx", "parquet")


def safe_export_filename(dataset_name: str, ext: str) -> str:
    """Build a safe Content-Disposition filename without path separators or control chars."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", dataset_name.strip()).strip("_-") or "dataset"
    return f"{stem[:80]}.{ext}"


def export_dataframe(df: pd.DataFrame, fmt: str) -> tuple[bytes, str, str]:
    """Serialize a DataFrame into (payload_bytes, media_type, extension)."""
    normalized = fmt.strip().lower()
    if normalized == "csv":
        return df.to_csv(index=False).encode("utf-8"), "text/csv; charset=utf-8", "csv"
    if normalized == "json":
        payload = df.to_json(orient="records", date_format="iso").encode("utf-8")
        return payload, "application/json", "json"
    if normalized == "jsonl":
        payload = df.to_json(orient="records", lines=True, date_format="iso").encode("utf-8")
        return payload, "application/x-ndjson", "jsonl"
    if normalized == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )
    if normalized == "parquet":
        try:
            buf = io.BytesIO()
            df.to_parquet(buf, index=False)
            return buf.getvalue(), "application/octet-stream", "parquet"
        except (ImportError, ValueError) as exc:
            raise BadRequestError(
                "Parquet export requires pyarrow or fastparquet installed on the server."
            ) from exc
    raise BadRequestError(
        f"Unsupported export format '{fmt}'. Supported: {', '.join(SUPPORTED_EXPORT_FORMATS)}."
    )
