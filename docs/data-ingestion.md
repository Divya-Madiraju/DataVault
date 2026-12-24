# Data Ingestion Guide

## Supported Dataset Formats

| Format | Extensions | Notes |
| --- | --- | --- |
| CSV | `.csv`, `.tsv` | Chunked parsing via Pandas `read_csv(chunksize=...)`. |
| JSON | `.json` | Supports arrays of objects and top-level objects wrapping a record array. |
| JSONL | `.jsonl`, `.ndjson` | Line-delimited streaming parser via `read_json(lines=True, chunksize=...)`. |
| Excel | `.xlsx` | Parsed via `openpyxl`. |
| Parquet | `.parquet` | Supported in full/Docker environments with `pyarrow`. |
| Plain Text | `.txt` | Parsed as `(line_number, text)` records. |
| ZIP Archives | `.zip` | Inspected for path traversal, bomb compression ratios, file count, and allowed member extensions. |

## Security Controls on Untrusted Uploads

1. **Filename Sanitization:** Strips directory components, null bytes, and traversal segments (`..`).
2. **Allow-Listed Extensions:** Rejects unsupported extensions with HTTP `415`.
3. **Magic-Byte Inspection:** Blocks executable signatures (`MZ`, `\x7fELF`, `#!`), spoofed Parquet/ZIP/XLSX headers, and gzip payloads disguised as text.
4. **Archive Hardening:** Enforces `MAX_ZIP_FILES` (default 100), `MAX_ZIP_UNCOMPRESSED_BYTES` (default 500 MiB), and compression ratio cap (100:1).
5. **Size & Quota Enforcement:** Streaming upload chunk loop aborts at `MAX_UPLOAD_SIZE_BYTES` (default 100 MiB), and the dataset service verifies `organization.storage_quota_bytes`.
6. **Integrity Checksums:** Every dataset version records a SHA-256 digest returned on upload and exposed via `X-Checksum-SHA256` on download.
7. **Short-Lived Signed Downloads:** Downloads require a signed JWT (`type=download`) scoped to `(dataset_id, version_id, org_id)` expiring in `SIGNED_URL_EXPIRE_SECONDS` (default 300s).

## Storage Keys

Objects are stored strictly under UUID-based keys:

```
orgs/<organization_uuid>/datasets/<dataset_uuid>/v<version>_<short_uuid>.<format>
```

User-supplied filenames are never used directly as filesystem or object paths.
