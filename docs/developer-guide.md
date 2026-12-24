# Developer Guide

See `docs/architecture.md` for layer boundaries, `docs/user-guide.md` for local startup commands, and `CONTRIBUTING` conventions via `.github/pull_request_template.md`.

Key rules:
- All schema changes require an Alembic migration in `backend/alembic/versions/`.
- All tenant-owned queries must filter by `organization_id`.
- Keep PRs scoped to a single cohesive change and pass all 5 GitHub Actions CI jobs before merging.
