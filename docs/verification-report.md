# DataVault Verification Report

**Baseline Audited:** `main` at commit `8292b4db459e65f0583860963e10edd339024710` (`200` commits on `main`, `99` merged pull requests prior to this report PR `#100`).  
**Date:** 2026-12-28

---

## 1. Repository & Engineering Metrics

| Metric | Verified Result |
| --- | --- |
| Default Branch | `main` (`8292b4db459e65f0583860963e10edd339024710`) |
| Commits on `main` (pre-PR #100 merge) | `200` |
| Merged Pull Requests (pre-PR #100 merge) | `99` (`0` open prior to `#100`) |
| First-Party Source Files (`.py`, `.ts`, `.tsx`) | `186` files (`26,084` total lines; `19,330` non-test app lines; `5,725` test lines; remaining `1,029` lines in `alembic` migrations) |
| Alembic Migration Head | Single head: `0006_scheduled_jobs` (`0001` through `0006`) |

---

## 2. Automated Verification Summary

### 2.1 GitHub Actions CI (`DataVault CI`) — Run `52243110393` (`main` @ `8292b4db`)
All 5 workflow jobs completed with `conclusion: success`:
1. **Backend Lint & Type Check** (`ruff check`, `mypy app`) — **Pass**
2. **Backend Tests, Migrations & Services** (PostgreSQL 16 + Redis 7 service containers, `alembic upgrade head`, Redis ping check, full `pytest` suite with coverage) — **Pass**
3. **Frontend Lint, Typecheck, Test & Build** (`tsc --noEmit`, `eslint . --max-warnings 0`, `vitest run`, Vite production build) — **Pass**
4. **Docker Compose & Image Builds** (`docker compose config`, backend Docker image build, frontend Docker image build) — **Pass**
5. **Dependency Security Audit** (Python & Node dependency audits) — **Pass**

### 2.2 Local Verification Results (Windows Host)
- **Backend Quality & Migrations:**
  - `ruff check app tests` -> Passed (`0` issues).
  - `mypy app` -> Passed (`0` issues across `72` source files).
  - Alembic `ScriptDirectory` single head check -> `['0006_scheduled_jobs']`.
- **Backend Test Suite (`pytest tests`):**
  - `103` passed across `46` test files in `94.32s` (`5` upstream deprecation warnings).
  - Covered modules include JWT/MFA lifecycle & edge cases, RBAC & permission boundaries, tenant isolation, storage key traversal & S3/local backend, ZIP bomb/path traversal/MIME spoofing defenses, chunked validation engine & duplicate column handling, quality scoring, catalog filters/discovery, ETL pipelines/retry/scheduled jobs, lineage & safe analytics aggregation, ML safety/PII/drift/evaluation, audit log completeness/redaction, notification workflows, export governance, demo workspace seeder, Prometheus `/metrics`, and Alembic `upgrade head -> downgrade base -> upgrade head` roundtrip.
  - Note: On the local Windows Python 3.14 interpreter, `pytest` exits `-1073741819` during post-test interpreter teardown after printing `103 passed`; in Linux GitHub Actions CI (`52243110393`), the full Pytest suite completes cleanly with exit status `0` against live PostgreSQL 16 and Redis 7 containers.
- **Frontend Suite (`frontend/`):**
  - `tsc --noEmit` -> Passed (`exit=0`).
  - `eslint . --max-warnings 0` -> Passed (`exit=0`).
  - `vitest run` -> Passed (`20` test files, `33` tests passed, `exit=0`).
  - `vite build` -> Passed (`2073` modules transformed, built in `18.26s`, `exit=0`).

---

## 3. Performance & Streaming Benchmarks

Measurements captured in [`docs/performance-benchmarks.md`](performance-benchmarks.md):
- **Compute Pipeline (`scripts/benchmark.py`, 1k–50k rows):** Sub-second vector/chunk validation, multi-dimension quality scoring, server-side profiling, and statistical drift detection across up to `50,000` rows.
- **Streaming Memory (`scripts/benchmark_streaming.py`, 10k–100k rows):**
  - At `100,000` rows (`9.12 MiB` CSV), 10k-row chunked validation completed in `1,519.02 ms` (`65,832 rows/s`) with `7.23 MiB` peak traced memory.
  - 64 KiB storage byte streaming maintained constant `0.25 MiB` peak memory across `10k`, `50k`, and `100k` row payloads.

---

## 4. Synthetic Demonstration Data

All demonstration files in [`datasets/synthetic/`](../datasets/synthetic/README.md) are deterministically generated (`seed=42`) by `scripts/generate_demo_data.py` and clearly labeled as synthetic (customer transactions v1/v2 drift, retail inventory, financial records, healthcare operations, IoT sensors, and operational metrics). No real customer, financial, or protected health information is present.

---

## 5. Known Limitations & Unexecuted Local Checks

The following items are documented transparently rather than overclaimed:
1. **Playwright E2E Browser Execution:** [`frontend/e2e/datavault.spec.ts`](../frontend/e2e/datavault.spec.ts) defines 3 end-to-end specs (unauthenticated redirect/reset, registration -> CSV upload -> validation -> schema inspection -> theme toggle -> logout, and catalog/quality/admin navigation) and passes TypeScript & ESLint checks, but live Playwright browser execution against a running full Docker stack was not executed in this local verification pass.
2. **Local Live Container Runtime:** Docker Compose configuration syntax and multi-stage image builds are verified cleanly inside GitHub Actions CI (`Docker Compose & Image Builds`), while local live `docker compose up` runtime was not executed because no local Docker daemon is running on the workstation.
3. **Production Deployment Assumptions:** `.env.example` provides development defaults only; production environments must set unique cryptographic `SECRET_KEY`/`ENCRYPTION_KEY`, managed PostgreSQL/Redis/S3 TLS endpoints, and TLS reverse-proxy termination.
