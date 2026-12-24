# Testing Strategy

- **Backend (`pytest`):** Unit, integration, security, and reproducible ML evaluation tests (`backend/tests/`), run locally on SQLite and in CI against live **PostgreSQL 16** and **Redis 7** service containers with coverage reporting.
- **Static Quality:** `ruff check`, `mypy` (strict untyped-def checks), `eslint --max-warnings 0`, `tsc --noEmit`.
- **Frontend (`vitest`):** Component and routing tests via React Testing Library (`frontend/src/tests/`).
- **E2E (`playwright`):** Specs located at `frontend/e2e/datavault.spec.ts` (requires running backend + frontend stack; clearly reported in `docs/verification-report.md`).
