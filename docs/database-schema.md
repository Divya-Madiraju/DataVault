# Database Schema

Managed via Alembic migrations (`backend/alembic/versions/0001` – `0005`). Uses PostgreSQL 16 `UUID` and `JSONB` (portable `JSON` variant for SQLite tests).

| Migration | Tables Created |
| --- | --- |
| `0001_identity_models` | `organizations`, `users`, `roles`, `permissions`, `role_permissions`, `memberships` |
| `0002_auth_tokens_mfa` | `user_sessions`, `refresh_tokens`, `mfa_methods`, `one_time_tokens` |
| `0003_dataset_models` | `folders`, `tags`, `datasets`, `dataset_versions`, `dataset_files`, `dataset_schemas`, `dataset_columns`, `dataset_tags`, `dataset_permissions`, `dataset_favorites` |
| `0004_validation_quality` | `validation_profiles`, `validation_rules`, `validation_runs`, `validation_results`, `validation_issues`, `quality_metrics` |
| `0005_platform_models` | `pipelines`, `pipeline_steps`, `pipeline_runs`, `pipeline_logs`, `lineage_nodes`, `lineage_edges`, `audit_events`, `notifications`, `retention_policies`, `anomaly_results`, `drift_results` |
