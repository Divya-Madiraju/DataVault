# DataVault

**Enterprise Data Management, Governance & Analytics Platform**

DataVault is a multi-tenant data engineering and governance platform for ingesting, validating, cataloging, transforming, profiling, analyzing, and auditing datasets with role-based and resource-level access control.

---

## Core Capabilities

- **Identity, RBAC & Security:** Registration, Argon2id password hashing, JWT access tokens with refresh token rotation/revocation, TOTP MFA enrollment/verification, active session management, 7 enterprise roles, and resource-level dataset permissions enforced in backend services and queries.
- **Dataset Lifecycle & Storage:** Chunked uploads and streaming signed-URL downloads (`CSV`, `JSON`, `JSONL`, `XLSX`, `Parquet`, `TXT`, guarded `ZIP`), local or S3/MinIO storage backends, SHA-256 checksums, storage quotas, folder & tag CRUD, soft deletion/restoration, archival, duplication, and immutable version history/diffing.
- **Chunked Validation & Data Quality:** Reusable validation profiles and rules (missing/null checks, duplicate records/columns, types, numeric ranges, regex, uniqueness, required columns, referential integrity, safe custom expressions), downloadable CSV/JSON validation reports, and multi-dimension quality scoring (`completeness`, `uniqueness`, `validity`, `consistency`, `accuracy_proxy`, `timeliness`, `schema_conformity`).
- **Catalog & Data Dictionary:** Full-text search, owner/tag/format/quality/recency filtering, discovery modes (`popular`, `recent`, `favorites`), related datasets, and column-level data dictionary.
- **ETL Pipelines & Data Lineage:** Parameterized dataset transformations (without executing raw uploaded code or arbitrary user SQL), background execution via Celery/Redis, retry/cancellation support, scheduled job triggers, step execution logs, and source-to-target lineage graphs.
- **Analytics & AI/ML Intelligence:** Server-side profiling and aggregations, Isolation Forest & Z-score anomaly detection, KS/PSI numeric and category distribution drift analysis, pattern-based PII hints, rule recommendations, natural-language catalog discovery, and read-only NL analytics query planning.
- **Governance, Observability & Auditability:** Redacted audit trails, organization retention policies, failure alerts, notification center, `/health`, `/ready`, and Prometheus `/metrics`.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, React Hook Form, Zod, Recharts, Lucide icons |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Celery, Pandas, NumPy, PyArrow, Polars |
| **Storage & Infra** | PostgreSQL 16, Redis 7, MinIO / S3-compatible object storage, Docker & Docker Compose |
| **Quality & Security** | Pytest, Vitest, React Testing Library, Playwright, Ruff, Mypy, ESLint, Prettier, GitHub Actions |

---

## Repository Layout

```text
DataVault/
├── backend/                  # FastAPI app, SQLAlchemy models, Alembic migrations, Pytest suite
│   ├── alembic/versions/     # Schema migrations (0001_identity_models .. 0006_scheduled_jobs)
│   └── app/                  # api/v1, core, db, dependencies, middleware, ml, models, processing,
│                             # repositories, schemas, services, storage, validation, workers
├── frontend/                 # React 18 + TypeScript + Vite SaaS application & Vitest/Playwright tests
├── datasets/synthetic/       # 100% synthetic demonstration datasets (see disclosure below)
├── scripts/                  # Demo generator, workspace seeder, and streaming/compute benchmarks
├── docs/                     # Architecture, security, threat model, API reference, guides, benchmarks
├── docker-compose.yml        # Postgres, Redis, MinIO, Backend API, Worker, Scheduler, Frontend
└── .github/workflows/ci.yml  # Lint, typecheck, Postgres/Redis integration tests, Docker & security CI
```

---

## Quickstart

### 1. Configure Environment

Copy `.env.example` to `.env` and replace all placeholder secrets (`SECRET_KEY`, `ENCRYPTION_KEY`, database/object storage credentials) before starting:

```bash
cp .env.example .env
```

### 2. Run with Docker Compose

Start PostgreSQL, Redis, MinIO, backend API (automatically runs `alembic upgrade head`), Celery worker, and frontend UI:

```bash
docker compose up -d --build
```

Include the optional Celery Beat scheduler profile when recurring scheduled jobs are needed:

```bash
docker compose --profile scheduler up -d
```

Default exposed endpoints:
- Frontend UI: `http://localhost:3000`
- Backend API & OpenAPI (non-production): `http://localhost:8000` (`/docs`, `/health`, `/ready`, `/metrics`)
- MinIO Console: `http://localhost:9001`

### 3. Local Development Setup (Without Docker for App Processes)

**Backend:**

```bash
cd backend
python -m venv .venv
# Activate virtual environment, then install dependencies
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

**Frontend:**

```bash
cd frontend
npm ci
npm run dev
```

---

## Demo Data & Benchmarks

> [!NOTE]
> All datasets under [`datasets/synthetic/`](datasets/synthetic/README.md) are **100% synthetic** and deterministically generated by `scripts/generate_demo_data.py` (`seed=42`). They contain no real customer, financial, or patient/PHI information.

Seed an idempotent synthetic demonstration workspace (after database migrations):

```bash
python scripts/seed_demo_workspace.py --email demo@datavault.io
```

Run reproducible compute and streaming memory benchmarks:

```bash
python scripts/benchmark.py
python scripts/benchmark_streaming.py
```

---

## Testing & Quality Checks

**Backend (`backend/`):**

```bash
ruff check app tests
mypy app
pytest tests -v
```

**Frontend (`frontend/`):**

```bash
npm run typecheck
npm run lint
npm test
npm run build
```

**End-to-End (Playwright, against a running stack):**

```bash
cd frontend
npm run test:e2e
```

---

## Documentation Index

- [Architecture](docs/architecture.md) & [Database Schema](docs/database-schema.md)
- [API Reference](docs/api-reference.md)
- [Security Model](docs/security-model.md), [Threat Model](docs/threat-model.md) & [RBAC Permissions](docs/rbac-permissions.md)
- [Data Ingestion](docs/data-ingestion.md), [Validation Engine](docs/validation-engine.md) & [Data Quality](docs/data-quality.md)
- [ETL Pipelines](docs/etl-pipelines.md) & [Data Lineage](docs/data-lineage.md)
- [ML Methodology](docs/ml-methodology.md) & [Performance Benchmarks](docs/performance-benchmarks.md)
- [User Guide](docs/user-guide.md), [Developer Guide](docs/developer-guide.md), [Deployment](docs/deployment.md) & [Testing Strategy](docs/testing-strategy.md)
- [Changelog](CHANGELOG.md)
