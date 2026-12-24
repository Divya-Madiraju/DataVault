.PHONY: help up down logs backend-lint backend-test frontend-lint frontend-test frontend-build migrate

help:
	@echo "DataVault developer commands:"
	@echo "  make up             Start Docker Compose stack"
	@echo "  make down           Stop Docker Compose stack"
	@echo "  make backend-lint   Run Ruff and Mypy on backend"
	@echo "  make backend-test   Run Pytest with coverage on backend"
	@echo "  make frontend-lint  Run TypeScript check and ESLint on frontend"
	@echo "  make frontend-test  Run Vitest unit tests on frontend"
	@echo "  make frontend-build Build production frontend bundle"
	@echo "  make migrate        Run Alembic upgrade head"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

backend-lint:
	cd backend && ruff check app tests && mypy app

backend-test:
	cd backend && pytest tests --cov=app --cov-report=term-missing

frontend-lint:
	cd frontend && npm run typecheck && npm run lint

frontend-test:
	cd frontend && npm run test

frontend-build:
	cd frontend && npm run build

migrate:
	cd backend && alembic upgrade head
