# API Reference Summary

All REST endpoints are mounted under `/api/v1` (interactive OpenAPI available at `/docs` in non-production environments).

- **Auth:** `/auth/register`, `/auth/login`, `/auth/mfa/verify`, `/auth/refresh`, `/auth/logout`, `/auth/me`, `/auth/mfa/enroll|confirm|disable`, `/auth/password-reset/request|confirm`, `/auth/verify-email`, `/auth/change-password`, `/auth/sessions`
- **Users & Orgs:** `/users/me`, `/organizations`, `/organizations/current`
- **Admin:** `/admin/users`, `/admin/users/invite`, `/admin/roles`, `/admin/users/{id}/roles`, `/admin/audit-logs`
- **Datasets:** `/datasets`, `/datasets/folders`, `/datasets/tags`, `/datasets/{id}`, `/upload`, `/preview`, `/download-link`, `/download`, `/schema`, `/columns/{col_id}`, `/versions`, `/versions/compare`, `/restore/{ver_id}`, `/duplicate`, `/archive`, `/unarchive`, `/restore`, `/favorite`, `/permissions`
- **Validation & Quality:** `/validation/profiles`, `/datasets/{id}/validate`, `/datasets/{id}/validation-runs`, `/validation-runs/{id}`, `/issues`, `/report?fmt=csv|json`, `/datasets/{id}/quality`, `/quality/history`
- **Catalog:** `/catalog/search`, `/catalog/tags`, `/catalog/metadata/{id}`, `/catalog/dictionary`
- **Pipelines:** `/pipelines`, `/pipelines/{id}/run`, `/pipelines/{id}/runs`, `/pipelines/runs/{id}/cancel`
- **Analytics & Lineage:** `/datasets/{id}/profile`, `/datasets/{id}/analytics`, `/datasets/{id}/lineage`, `/lineage/graph`
- **Intelligence:** `/intelligence/datasets/{id}/anomalies`, `/drift`, `/recommendations`, `/ask`, `/intelligence/discover`
- **Governance & Dashboard:** `/governance/retention-policies`, `/notifications`, `/dashboard/summary`
