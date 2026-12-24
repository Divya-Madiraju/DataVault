# RBAC Permissions Matrix

DataVault defines 7 system roles and 18 granular permissions (`backend/app/core/rbac.py`).

| Permission | super_admin | org_admin | data_admin | data_engineer | data_analyst | data_viewer | auditor |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `dataset:create` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `dataset:upload` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `dataset:view` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `dataset:modify` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `dataset:delete` | ✓ | ✓ | ✓ | — | — | — | — |
| `dataset:share` | ✓ | ✓ | ✓ | — | — | — | — |
| `dataset:export` | ✓ | ✓ | ✓ | ✓ | ✓ | — | — |
| `schema:modify` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `validation:configure` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `validation:run` | ✓ | ✓ | ✓ | ✓ | ✓ | — | — |
| `pipeline:execute` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `pipeline:manage` | ✓ | ✓ | ✓ | ✓ | — | — | — |
| `analytics:view` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| `intelligence:use` | ✓ | ✓ | ✓ | ✓ | ✓ | — | — |
| `user:manage` | ✓ | ✓ | — | — | — | — | — |
| `org:manage` | ✓ | ✓ | — | — | — | — | — |
| `audit:view` | ✓ | ✓ | ✓ | — | — | — | ✓ |
| `governance:manage` | ✓ | ✓ | ✓ | — | — | — | — |
