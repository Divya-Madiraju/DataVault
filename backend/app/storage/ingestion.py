"""Secure file ingestion utilities: format detection, magic bytes, ZIP bomb & checksum guards."""

import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import BinaryIO

from app.core.exceptions import BadRequestError, PayloadTooLargeError, UnsupportedMediaError

SUPPORTED_FORMATS: frozenset[str] = frozenset(
    {"csv", "json", "jsonl", "xlsx", "parquet", "txt", "zip"}
)
SUPPORTED_ARCHIVE_MEMBERS: frozenset[str] = frozenset(
    {"csv", "json", "jsonl", "xlsx", "parquet", "txt"}
)

_PARQUET_MAGIC = b"PAR1"
_ZIP_MAGIC = b"PK\x03\x04"
_GZIP_MAGIC = b"\x1f\x8b"
_PE_MAGIC = b"MZ"
_ELF_MAGIC = b"\x7fELF"
_SHEBANG = b"#!"


@dataclass(frozen=True)
class IngestionInspection:
    safe_filename: str
    file_format: str
    size_bytes: int
    checksum_sha256: str
    zip_members: list[str]


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters from a user filename."""
    cleaned = filename.replace("\\", "/").replace("\x00", "").strip()
    basename = PurePosixPath(cleaned).name
    if not basename or basename in (".", ".."):
        raise BadRequestError("Invalid upload filename.")
    return basename[:255]


def detect_format(filename: str) -> str:
    """Extract and validate supported dataset extension."""
    safe = sanitize_filename(filename)
    ext = PurePosixPath(safe).suffix.lower().lstrip(".")
    if ext == "ndjson":
        ext = "jsonl"
    if ext == "tsv":
        ext = "csv"
    if ext not in SUPPORTED_FORMATS:
        raise UnsupportedMediaError(
            f"Unsupported dataset format '.{ext}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}."
        )
    return ext


def verify_magic_bytes(file_format: str, header: bytes) -> None:
    """Reject spoofed executables or mismatched binary magic headers."""
    if header.startswith((_PE_MAGIC, _ELF_MAGIC, _SHEBANG)):
        raise UnsupportedMediaError("Executable file signatures are strictly rejected.")
    if file_format == "parquet" and header and not header.startswith(_PARQUET_MAGIC):
        raise UnsupportedMediaError("File content does not match Parquet format signature.")
    if file_format in ("xlsx", "zip") and header and not header.startswith(_ZIP_MAGIC):
        raise UnsupportedMediaError(
            f"File content does not match {file_format.upper()} archive signature."
        )
    if file_format in ("csv", "json", "jsonl", "txt") and header.startswith(_GZIP_MAGIC):
        raise UnsupportedMediaError(
            "Compressed binary payload does not match declared text format."
        )


def inspect_zip_safety(
    stream: BinaryIO,
    *,
    max_uncompressed_bytes: int = 524_288_000,
    max_files: int = 100,
    max_compression_ratio: float = 100.0,
) -> list[str]:
    """Inspect a ZIP archive for path traversal, bomb ratios, and allowed member types."""
    try:
        stream.seek(0)
        with zipfile.ZipFile(stream, "r") as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if not infos:
                raise BadRequestError("ZIP archive contains no data files.")
            if len(infos) > max_files:
                raise BadRequestError(
                    f"ZIP archive exceeds maximum allowed file count ({max_files})."
                )
            total_uncompressed = 0
            members: list[str] = []
            for info in infos:
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in PurePosixPath(name).parts or ":" in name:
                    raise BadRequestError(f"Unsafe path detected inside ZIP archive: {name}")
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed_bytes:
                    raise PayloadTooLargeError(
                        "ZIP archive uncompressed content exceeds maximum allowed limit."
                    )
                if info.compress_size > 0 and (
                    info.file_size / info.compress_size > max_compression_ratio
                ):
                    raise BadRequestError(
                        "ZIP archive rejected due to suspicious compression ratio."
                    )
                ext = PurePosixPath(name).suffix.lower().lstrip(".")
                if ext == "ndjson":
                    ext = "jsonl"
                if ext not in SUPPORTED_ARCHIVE_MEMBERS:
                    raise UnsupportedMediaError(
                        f"Unsupported file type '{ext}' inside ZIP archive: {name}"
                    )
                members.append(name)
            return members
    except zipfile.BadZipFile as exc:
        raise BadRequestError("Uploaded file is not a valid ZIP archive.") from exc
    finally:
        stream.seek(0)


def stream_copy_with_checksum(
    source: BinaryIO,
    dest: BinaryIO,
    *,
    max_bytes: int,
    chunk_size: int = 1_048_576,
) -> tuple[int, str, bytes]:
    """Copy source to dest in chunks enforcing size cap, computing SHA-256 and header bytes."""
    hasher = hashlib.sha256()
    total = 0
    header = bytearray()
    while True:
        chunk = source.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError(
                f"Uploaded file exceeds maximum allowed size ({max_bytes} bytes)."
            )
        if len(header) < 64:
            needed = 64 - len(header)
            header.extend(chunk[:needed])
        hasher.update(chunk)
        dest.write(chunk)
    return total, hasher.hexdigest(), bytes(header)


def inspect_bytes_upload(
    filename: str,
    data: bytes,
    *,
    max_bytes: int = 104_857_600,
    max_zip_uncompressed_bytes: int = 524_288_000,
    max_zip_files: int = 100,
) -> IngestionInspection:
    """Validate an uploaded buffer and return safe metadata."""
    safe_name = sanitize_filename(filename)
    fmt = detect_format(safe_name)
    if len(data) > max_bytes:
        raise PayloadTooLargeError(f"File exceeds max size of {max_bytes} bytes.")
    verify_magic_bytes(fmt, data[:64])
    zip_members: list[str] = []
    if fmt == "zip":
        zip_members = inspect_zip_safety(
            io.BytesIO(data),
            max_uncompressed_bytes=max_zip_uncompressed_bytes,
            max_files=max_zip_files,
        )
    digest = hashlib.sha256(data).hexdigest()
    return IngestionInspection(
        safe_filename=safe_name,
        file_format=fmt,
        size_bytes=len(data),
        checksum_sha256=digest,
        zip_members=zip_members,
    )
