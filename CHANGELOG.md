# Changelog

All notable engineering milestones and implemented capabilities in **DataVault** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-28

### Added

#### Foundation, Infrastructure & Database Schema
- Modular FastAPI backend (`app/main.py`, `app/core/`, `app/api/v1/`, `app/models/`, `app/schemas/`, `app/repositories/`, `app/services/`, `app/workers/`).
- PostgreSQL 16 + SQLAlchemy 2 + Alembic migration chain (`0001_identity_models` through `0006_scheduled_jobs`):
  - `0001_identity_models` — users, organizations, memberships, roles, permissions, role_permissions.
  - `0002_auth_tokens_mfa` — user sessions, refresh token rotation records, MFA methods.
  - `0003_dataset_models` — folders, tags, datasets, dataset_versions, schemas, columns, permissions, favorites.
  - `0004_validation_quality` — validation profiles, rules, runs, results, issues, and quality metrics.
  - `0005_platform_models` — pipelines, pipeline steps/runs/logs, lineage nodes/edges, audit events, retention policies, notifications, storage usage, anomaly/drift results.
  - `0006_scheduled_jobs` — recurring Celery-compatible scheduled jobs.
- Multi-service Docker Compose stack (`postgres`, `redis`, `minio`, `backend`, `worker`, `scheduler` profile, `frontend`).
- GitHub Actions CI (`DataVault CI`) covering Ruff/Mypy lint & type checks, Pytest with PostgreSQL 16 & Redis 7 service containers + Alembic migrations, frontend TypeScript/ESLint/Vitest/Vite build, Docker Compose validation & image builds, and dependency security audits.

#### Authentication, RBAC & Multi-Tenant Governance
- Argon2id password hashing, JWT access/refresh token rotation with revocation/reuse protection, TOTP MFA enrollment/confirmation/disablement, email verification, password reset/change flows, account lockout, and active session management.
- Role-based access control across 7 roles (`super_administrator`, `organization_administrator`, `data_administrator`, `data_engineer`, `data_analyst`, `data_viewer`, `auditor`) and granular dataset permissions.
- Strict organization-level tenant isolation across queries, dataset storage keys, audit logs, and analytics.
- Redacted security audit logging for auth events, uploads, exports, downloads, folder/tag operations, validation profiles, permissions, and pipeline execution.
- Retention policies, soft deletion + restoration, archive/unarchive controls, notification center with `Mark all read` support, and automated alert notifications on validation/pipeline failures.

#### Dataset Lifecycle, Validation, Quality & Catalog
- Chunked multipart file upload and streaming download with short-lived signed download URLs, SHA-256 checksums, storage quota enforcement (HTTP `413`), and multi-format ingestion/export (`CSV`, `JSON`, `JSONL`, `XLSX`, `Parquet`, `TXT`, guarded `ZIP`).
- Malicious upload protection rejecting ZIP path traversal, compression ratio bombs, unsafe extensions, and MIME/magic-byte spoofing.
- Folder & Tag CRUD management, version history, version diffing, and point-in-time version restoration.
- Chunk-based validation engine (`missing`, `null`, duplicate rows/columns, type checks, numeric range, regex, uniqueness, required columns, referential integrity, safe custom expressions), reusable/clonable profiles, downloadable CSV/JSON validation reports, and duplicate-column handling fixes.
- Multi-dimension quality intelligence (`completeness`, `uniqueness`, `validity`, `consistency`, `accuracy_proxy`, `timeliness`, `schema_conformity`) with historical trend tracking and explicit quality assumptions notes.
- Centralized searchable data catalog supporting full-text filtering, owner/quality/date filters, discovery views (`popular`, `recent`, `favorites`), related dataset discovery, and searchable column dictionary.

#### ETL Pipelines, Lineage, Analytics & AI/ML Intelligence
- Parameterized ETL pipeline builder, CRUD, retry/cancellation support, scheduled job definitions, execution step logging, and lineage graph emission (`source-to-target` and pipeline transformation edges).
- Server-side dataset profiling and parameterized aggregations (`count`, `sum`, `mean`, `min`, `max`, time-series resampling).
- Explainable AI/ML engine: Isolation Forest & Z-score anomaly detection, KS/PSI numeric and category distribution drift comparison with schema drift detection, pattern-based PII hints (`ssn_like`, `email`, `phone`, `card_like`), validation/normalization recommendations, permission-filtered natural-language catalog discovery, and read-only natural-language analytics query planning.

#### Enterprise React Frontend
- React 18 + TypeScript + Vite + Tailwind CSS application across dashboard, auth/MFA, dataset explorer, upload, dataset detail/preview/schema/metadata/permissions/versions, validation workspace, catalog, quality dashboard, analytics workspace, pipelines & scheduled jobs, lineage explorer, intelligence workspace, admin/audit logs, storage usage, notification center, and settings screens.
- Accessibility landmarks (`skip-to-content` link, semantic `<nav>`/`<main>`), session-expiry auto-refresh event handling, light/dark themes, and interactive Recharts visualizations.

#### Synthetic Demo Data, Observability & Benchmarks
- Deterministic synthetic datasets in `datasets/synthetic/` (generated by `scripts/generate_demo_data.py`) plus idempotent demo workspace seeder `scripts/seed_demo_workspace.py`.
- Prometheus metrics endpoint (`/metrics`) tracking bounded-label request counters and latency histograms (`datavault_http_requests_total`, `datavault_http_request_duration_seconds`).
- Compute and streaming memory benchmarks (`scripts/benchmark.py`, `scripts/benchmark_streaming.py`) recorded in `docs/performance-benchmarks.md`.
