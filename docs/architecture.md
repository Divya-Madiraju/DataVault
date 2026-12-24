# DataVault Architecture

## System Overview

DataVault is a modular, multi-tenant enterprise data management, governance, and analytics platform built around a clean separation between presentation, API orchestration, domain services, data repositories, storage adapters, and asynchronous background workers.

```mermaid
flowchart LR
  User["Browser Client (React 18 / TS)"] -->|HTTPS / JWT| Nginx["Nginx Reverse Proxy"]
  Nginx -->|/api/v1| API["FastAPI Backend"]
  API --> DB[("PostgreSQL 16 (Metadata)")]
  API --> Redis[("Redis 7 (Cache / Rate Limit / Broker)")]
  API --> Obj[("S3 / MinIO Object Storage")]
  API --> Worker["Celery Background Worker"]
  Worker --> DB
  Worker --> Obj
  Worker --> Redis
  Beat["Celery Beat Scheduler (Optional)"] --> Redis
```

## Architectural Layers (Backend)

| Layer | Directory | Responsibility |
| --- | --- | --- |
| API Routes | `app/api/v1/` | Request parsing, schema validation, auth dependencies, HTTP status mapping. No business logic. |
| Middleware | `app/middleware/` | Correlation IDs, security headers, rate limiting, request logging. |
| Core | `app/core/` | Settings, structured redacted logging, exceptions, cache client, security & RBAC helpers. |
| Schemas | `app/schemas/` | Pydantic v2 request/response contracts with explicit validation bounds. |
| Services | `app/services/` | Domain workflows, transaction boundaries, tenant checks, audit logging. |
| Repositories | `app/repositories/` | Parameterized, tenant-scoped SQLAlchemy 2.0 queries. |
| Models | `app/models/` | Normalized ORM models with UUID keys, timestamps, soft delete, and Alembic migrations. |
| Engines | `app/storage/`, `app/validation/`, `app/processing/`, `app/analytics/`, `app/ml/` | Pure domain engines for streaming I/O, chunk validation, safe ETL, profiling, and ML. |
| Workers | `app/workers/` | Asynchronous task definitions with retry, cancellation, and fallback execution. |

## Core Design Principles

1. **Tenant Isolation First:** Every data-bearing model references `organization_id`. Repository methods require explicit tenant scope rather than trusting client-supplied IDs.
2. **Backend Authorization:** Frontend visibility improves UX only; every API endpoint enforces authentication, RBAC permissions, and resource-level policies on the server.
3. **Streaming Over Buffering:** File ingestion, validation, and export operate in bounded chunks so large datasets are never loaded wholesale into memory unnecessarily.
4. **No Arbitrary Execution:** ETL pipelines and natural-language analytics compile strictly to parameterized, allow-listed dataframe operations—never unrestricted SQL or uploaded code.
5. **Immutable Version Metadata:** Dataset versions record SHA-256 checksums, storage keys, row/column counts, and lineage edges so comparisons and rollbacks remain auditable.
6. **Honest Observability:** Measurable quality metrics are distinguished from heuristic proxies; synthetic demonstration datasets are explicitly labeled in both metadata and UI.

## Storage Strategy

- **PostgreSQL 16:** Users, organizations, RBAC policies, dataset metadata, schemas, validation runs/issues, pipelines, lineage graphs, audit events, ML results, and notifications.
- **S3 / MinIO (local adapter for dev/tests):** Raw and processed dataset artifacts keyed by tenant/dataset/version UUIDs. Never stores user-supplied filenames on disk.
- **Redis 7:** Rate-limiting counters, short-lived catalog/analytics caches, Celery broker, and task result coordination. Graceful in-memory fallback supports isolated unit tests.

## Cross-Cutting Security Controls

- Argon2id password hashing and TOTP MFA with Fernet-encrypted secrets at rest.
- Short-lived JWT access tokens + rotating opaque refresh tokens with reuse revocation.
- Account lockout and Redis-backed rate limiting on authentication and API routes.
- Defensive archive handling (path traversal rejection, max file count, max uncompressed size).
- Sensitive key redaction in both application logs and audit event payloads.
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS over HTTPS).
