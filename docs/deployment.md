# Deployment, Operations & Guides

## Docker Compose (Local / Staging)

```bash
cp .env.example .env
# Edit SECRET_KEY and ENCRYPTION_KEY before production use
docker compose up --build -d
docker compose --profile scheduler up -d   # optional Celery Beat scheduler
```

Services:
- `postgres` (`postgres:16-alpine`, port `5432`)
- `redis` (`redis:7-alpine`, port `6379`)
- `minio` (`minio/minio`, API `9000`, console `9001`)
- `backend` (FastAPI + Alembic auto-migrate, port `8000`)
- `worker` (Celery worker)
- `frontend` (React production build served via Nginx, port `3000`)

## Production Checklist
1. Set strong `SECRET_KEY` (≥ 32 random bytes) and valid Fernet `ENCRYPTION_KEY`.
2. Set `APP_ENV=production` and `DEBUG=false` (enforced at startup).
3. Terminate TLS at a reverse proxy/load balancer so HSTS headers are emitted.
4. Configure managed PostgreSQL, Redis, and S3 bucket with server-side encryption.
5. Monitor `/health` (liveness) and `/ready` (DB/Redis readiness).
