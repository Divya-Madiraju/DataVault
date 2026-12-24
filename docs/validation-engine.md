# Validation Engine

DataVault provides a reusable, chunk-based validation engine (`backend/app/validation/engine.py`) designed to validate datasets incrementally without loading unbounded buffers into memory.

## Supported Rule Types

| Rule Type | Scope | Parameters | Description |
| --- | --- | --- | --- |
| `required_columns` | Schema | `columns: list[str]` | Ensures listed columns exist. |
| `no_unexpected_columns` | Schema | `columns: list[str]` | Flags columns absent from allow-list. |
| `no_duplicate_columns` | Schema | — | Flags repeated column names. |
| `schema_match` | Schema | `columns: list[str]` | Compares actual vs expected columns. |
| `no_duplicate_rows` | Table | — | Detects duplicate records across chunks using row hashes. |
| `not_null` / `missing_values` | Column | — | Flags `null`, `NaN`, or whitespace-only entries. |
| `unique` | Column | — | Tracks duplicate values across chunks. |
| `data_type` | Column | `expected_type` | Validates `integer`, `float`, or `boolean` values. |
| `valid_numeric` | Column | — | Flags non-numeric entries. |
| `valid_date` | Column | — | Flags unparseable dates. |
| `range` | Column | `min`, `max` | Flags numeric values outside bounds. |
| `regex` | Column | `pattern` | Flags values not matching pattern. |
| `allowed_values` | Column | `values: list` | Enforces enumerated value sets. |
| `referential_integrity` | Column | `reference_key` / `reference_values` | Flags orphan keys. |
| `custom_expression` | Row | `expression` | AST-parsed single binary comparison (`col_a >= col_b`, `amount > 0`). Never executes `eval()`. |

## Execution Tracking & Exports

Every `ValidationRun` records `dataset_id`, `version_id`, `ruleset_version`, `started_at`, `finished_at`, `total_rows_checked`, `valid_rows`, `invalid_rows`, `warning_count`, `error_count`, `column_stats`, per-rule `ValidationResult` entries, and capped row-level `ValidationIssue` samples. Reports are downloadable as CSV or JSON via `/api/v1/validation-runs/{run_id}/report?fmt=csv|json`.
