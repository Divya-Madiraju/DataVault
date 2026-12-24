# DataVault

**Enterprise Data Management, Governance & Analytics Platform**

DataVault is a production-oriented, multi-tenant enterprise platform for securely uploading, storing, validating, cataloging, transforming, analyzing, governing, and monitoring large datasets with role-based and resource-level access control.

> Status: Active development — Phase 1 (Project Foundation).

## Key Capabilities

- **Identity & RBAC:** Argon2id authentication, JWT with refresh-token rotation & reuse detection, TOTP MFA, session management, account lockout, 7 enterprise roles, granular permissions, and strict tenant isolation.
- **Dataset Management & Storage:** Streaming upload/download for CSV, JSON, JSONL, XLSX, Parquet, TXT, and safe ZIP archives backed by S3/MinIO object storage, versioning, checksums, and storage quotas.
- **Validation Engine & Data Quality:** Reusable chunk-based validation rules, profiles, row-level issue reports, and measurable quality dimensions (completeness, uniqueness, validity, consistency, timeliness, schema conformity).
- **Data Catalog & Discovery:** Faceted full-text metadata search, tags, folders, data dictionary, classifications, favorites, and automatic metadata extraction.
- **ETL Pipelines & Workers:** Parameterized, DAG-validated transformation pipelines executed via background workers with retries, cancellation, scheduling, and logs.
- **Analytics & Lineage:** Server-side profiling, descriptive statistics, distributions, correlations, time-series analysis, version diffs, and source-to-target lineage graphs.
- **Applied AI/ML Intelligence:** Isolation Forest + statistical anomaly detection, schema/numeric/categorical drift detection, smart profiling, PII pattern heuristics, quality recommendations, and safe natural-language discovery & analytics.
- **Governance, Security & Audit:** Redacted audit trails, retention policies, soft-delete safeguards, signed download URLs, encryption at rest, and a documented threat model.

## Architecture Overview

- `backend/` — FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16, Redis, Celery, Pandas, NumPy, PyArrow, Polars, scikit-learn.
- `frontend/` — React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, React Hook Form, Zod, Recharts, Lucide icons.
- `scripts/` — Seed, synthetic demo data generation, and benchmarking utilities.
- `docs/` — Architecture, security, threat model, API, ML methodology, performance, and verification documentation.

## License

MIT License. See [LICENSE](LICENSE).
