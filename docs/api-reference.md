# DataVault API Reference

All REST endpoints under `/api/v1` enforce JWT bearer authentication (except registration, login, MFA token verification, email verification, password reset confirmation, and token-verified download links), RBAC permissions, and organization tenant scoping. When `APP_ENV` is not `production`, interactive OpenAPI/ReDoc documentation is served at `/docs`, `/redoc`, and `/openapi.json`.

## System & Observability Endpoints (Root)

- `GET /health` — Lightweight liveness check.
- `GET /ready` — Readiness probe verifying database and cache health.
- `GET /metrics` — Prometheus text-format metrics (`datavault_http_requests_total`, `datavault_http_request_duration_seconds`).

## Authentication (`/api/v1/auth`)

- `POST /auth/register` — Register user and bootstrap initial workspace/organization.
- `POST /auth/login` — Authenticate credentials (issues token pair or MFA challenge).
- `POST /auth/mfa/verify` — Complete TOTP MFA login challenge.
- `POST /auth/refresh` — Rotate refresh token and issue new JWT token pair.
- `POST /auth/logout` — Revoke active session refresh token.
- `GET /auth/me` — Return authenticated user profile, organization context, role, and permissions.
- `POST /auth/mfa/enroll` — Generate TOTP secret and provisioning URI.
- `POST /auth/mfa/confirm` — Confirm TOTP code and enable MFA.
- `POST /auth/mfa/disable` — Verify TOTP code and disable MFA.
- `POST /auth/password-reset/request` — Issue password reset token.
- `POST /auth/password-reset/confirm` — Complete password reset using token.
- `POST /auth/verify-email` — Verify user email token.
- `POST /auth/change-password` — Update password for authenticated user.
- `GET /auth/sessions` — List active sessions for authenticated user.
- `DELETE /auth/sessions/{session_id}` — Revoke a specific user session.

## Users, Organizations & Administration

- **Users (`/api/v1/users`):**
  - `GET /users/me` — Get current user profile.
  - `PATCH /users/me` — Update display name and validated HTTP/HTTPS avatar URL.
- **Organizations (`/api/v1/organizations`):**
  - `GET /organizations` — List organizations the user belongs to.
  - `POST /organizations` — Create a new organization workspace.
  - `GET /organizations/current` — Inspect active organization quota and retention settings.
  - `PATCH /organizations/current` — Update active organization name, description, or retention days (`ORG_MANAGE`).
- **Administration (`/api/v1/admin`):**
  - `GET /admin/users` — Paginated list of organization users and roles.
  - `POST /admin/users/invite` — Provision/invite a user into the organization with assigned role.
  - `GET /admin/roles` — List platform roles and associated permission sets.
  - `PATCH /admin/users/{user_id}/roles` — Reassign a user's organization role.
  - `GET /admin/audit-logs` — Paginated audit event explorer filterable by action, resource type, and outcome.

## Datasets, Storage, Schemas & Versions (`/api/v1/datasets`)

- **Folders & Tags:**
  - `GET /datasets/folders`, `POST /datasets/folders`, `PATCH /datasets/folders/{folder_id}`, `DELETE /datasets/folders/{folder_id}`
  - `GET /datasets/tags`, `POST /datasets/tags`, `PATCH /datasets/tags/{tag_id}`, `DELETE /datasets/tags/{tag_id}`
- **Dataset Lifecycle:**
  - `POST /datasets`, `GET /datasets`, `GET /datasets/{dataset_id}`, `PATCH /datasets/{dataset_id}`, `DELETE /datasets/{dataset_id}`
  - `POST /datasets/{dataset_id}/restore` — Restore a soft-deleted dataset.
  - `POST /datasets/{dataset_id}/archive`, `POST /datasets/{dataset_id}/unarchive`
  - `POST /datasets/{dataset_id}/duplicate` — Clone dataset metadata and storage version.
  - `POST /datasets/{dataset_id}/favorite` — Toggle per-user favorite status.
- **Ingestion, Preview, Export & Download:**
  - `POST /datasets/{dataset_id}/upload` — Chunked multipart upload (`CSV`, `JSON`, `JSONL`, `XLSX`, `Parquet`, `TXT`, validated `ZIP`). Enforces size limits and org quotas.
  - `GET /datasets/{dataset_id}/preview?limit=50&offset=0` — Paginated server-side preview (`limit` 1–500).
  - `GET /datasets/{dataset_id}/export?fmt=csv&max_rows=50000` — Stream converted dataset export (`csv`, `json`, `jsonl`, `xlsx`, `parquet`; `max_rows` up to 200,000).
  - `GET /datasets/{dataset_id}/download-link?version_id=...` — Issue short-lived signed download token/URL.
  - `GET /datasets/{dataset_id}/download?token=...` — Stream raw dataset version with SHA-256 checksum header (`X-Checksum-SHA256`).
- **Schema, Versions & Permissions:**
  - `GET /datasets/{dataset_id}/schema` — Inspect inferred schema and column metadata.
  - `PATCH /datasets/{dataset_id}/columns/{column_id}` — Annotate column description, nullability, or PII flag.
  - `GET /datasets/{dataset_id}/versions` — List immutable version history.
  - `GET /datasets/{dataset_id}/versions/compare` — Diff schema/row/quality metrics between two versions.
  - `POST /datasets/{dataset_id}/restore/{version_id}` — Promote a historical version to active.
  - `GET /datasets/{dataset_id}/permissions`, `PUT /datasets/{dataset_id}/permissions` — Resource-level dataset access grants.

## Validation & Data Quality (`/api/v1`)

- **Validation Profiles:**
  - `GET /validation/profiles`, `POST /validation/profiles`, `DELETE /validation/profiles/{profile_id}`, `POST /validation/profiles/{profile_id}/clone?name=...`
- **Validation Execution & Reporting:**
  - `POST /datasets/{dataset_id}/validate` — Run chunked validation rules against a dataset.
  - `GET /datasets/{dataset_id}/validation-runs` — List validation run history for a dataset.
  - `GET /validation-runs/{run_id}` — Inspect execution summary and rule counts.
  - `GET /validation-runs/{run_id}/issues` — Fetch row/column-level validation findings.
  - `GET /validation-runs/{run_id}/report` — Download structured validation report (`csv` or `json`).
- **Quality Intelligence:**
  - `GET /datasets/{dataset_id}/quality` — Compute/fetch multi-dimension quality scores (`completeness`, `uniqueness`, `validity`, `consistency`, `accuracy_proxy`, `timeliness`, `schema_conformity`).
  - `GET /datasets/{dataset_id}/quality/history` — Quality score time-series across dataset versions/runs.
  - `GET /quality/overview` — Organization-wide quality score summary.

## Data Catalog (`/api/v1/catalog`)

- `GET /catalog/search` — Full-text, tag, owner, format, classification, quality threshold (`min_quality`), recency (`updated_after`), and discovery mode (`popular`, `recent`, `favorites`) search.
- `GET /catalog/tags` — List organization catalog tags.
- `GET /catalog/metadata/{dataset_id}` — Detailed catalog record, schema summary, and related datasets.
- `GET /catalog/dictionary` — Organization-wide searchable column data dictionary.

## ETL Pipelines & Scheduled Jobs (`/api/v1`)

- **Pipelines (`/api/v1/pipelines`):**
  - `GET /pipelines`, `POST /pipelines`, `PATCH /pipelines/{pipeline_id}`, `DELETE /pipelines/{pipeline_id}`
  - `POST /pipelines/{pipeline_id}/run` — Execute parameterized transformation steps and emit new dataset version + lineage edges.
  - `POST /pipelines/runs/{run_id}/retry` — Retry failed or cancelled pipeline execution within `max_retries`.
  - `GET /pipelines/{pipeline_id}/runs` — Inspect execution runs and step logs.
  - `POST /pipelines/runs/{run_id}/cancel` — Cancel active pipeline execution.
- **Scheduled Jobs (`/api/v1/scheduled-jobs`):**
  - `GET /scheduled-jobs`, `POST /scheduled-jobs`, `PATCH /scheduled-jobs/{job_id}`, `DELETE /scheduled-jobs/{job_id}`
  - `POST /scheduled-jobs/{job_id}/trigger` — Manually enqueue/trigger a scheduled job.

## Analytics & Lineage (`/api/v1`)

- `GET /datasets/{dataset_id}/profile` — Server-side descriptive statistics and distribution profile.
- `POST /datasets/{dataset_id}/analytics` — Parameterized server-side aggregation (`group_by`, `metric_column`, `agg_func`, `date_column`, `date_freq`, `limit`).
- `GET /datasets/{dataset_id}/lineage` — Source-to-target lineage subgraph for a dataset.
- `GET /lineage/graph` — Organization-level dataset/pipeline lineage graph.

## AI/ML Intelligence (`/api/v1/intelligence`)

- `POST /intelligence/datasets/{dataset_id}/anomalies` — Isolation Forest / statistical outlier detection.
- `POST /intelligence/datasets/{dataset_id}/drift` — Schema, numeric (KS/PSI), and categorical distribution drift comparison across versions.
- `GET /intelligence/datasets/{dataset_id}/anomalies/history` — Historical anomaly detection runs.
- `GET /intelligence/datasets/{dataset_id}/drift/history` — Historical drift comparison runs.
- `GET /intelligence/datasets/{dataset_id}/recommendations` — Heuristic/pattern PII flags and validation/normalization recommendations.
- `POST /intelligence/discover` — Permission-filtered natural-language catalog search translation.
- `POST /intelligence/datasets/{dataset_id}/ask` — Validated read-only natural-language dataframe aggregation plan (never executes raw user SQL).

## Governance, Notifications & Dashboard (`/api/v1`)

- `GET /governance/retention-policies`, `POST /governance/retention-policies` — Organization retention & export policy management.
- `GET /notifications`, `POST /notifications/{notification_id}/read`, `POST /notifications/read-all` — Notification center endpoints.
- `GET /dashboard/summary` — Organization workspace summary metrics for datasets, storage, validation, and pipelines.
