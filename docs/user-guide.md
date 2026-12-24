# User Guide & Developer Guide

## User Quickstart
1. Open `http://localhost:3000` (Docker) or `http://localhost:5173` (Vite dev) and register an organization.
2. Upload datasets (CSV, JSON, JSONL, XLSX, Parquet, TXT, or safe ZIP) via **Upload**.
3. Run validation checks, inspect quality dimensions, profile numeric histograms, execute ETL pipelines, explore lineage, and ask safe NL queries in **AI Intelligence**.
4. Synthetic demo datasets can be generated with `python scripts/generate_demo_data.py` and are clearly labeled `Synthetic Demo Data`.

## Developer Quickstart
- Backend: `cd backend && pip install -r requirements-dev.txt && alembic upgrade head && uvicorn app.main:app --reload`
- Frontend: `cd frontend && npm ci && npm run dev`
- Tests: `make backend-lint`, `make backend-test`, `make frontend-lint`, `make frontend-test`, `make frontend-build`
