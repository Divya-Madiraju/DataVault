"""Shared pytest fixtures providing isolated DB sessions and FastAPI TestClients."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_db_engine, get_db
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Isolated test configuration backed by temp storage and deterministic secrets."""
    return Settings(
        app_env="test",
        secret_key="pytest-secret-key-at-least-thirty-two-bytes-long",
        encryption_key="pytest-encryption-key-material-32b",
        database_url=f"sqlite:///{tmp_path / 'test_datavault.db'}",
        storage_backend="local",
        local_storage_path=str(tmp_path / "storage"),
        max_failed_login_attempts=3,
        account_lockout_minutes=15,
        celery_task_always_eager=True,
    )


@pytest.fixture()
def db_engine(test_settings: Settings) -> Generator[Engine]:
    engine = create_db_engine(test_settings)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session]:
    factory = sessionmaker(
        bind=db_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_settings: Settings, db_engine: Engine) -> Generator[TestClient]:
    factory = sessionmaker(
        bind=db_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    app = create_app(test_settings)

    def _override_get_db() -> Generator[Session]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def register_user(
    client: TestClient,
    *,
    email: str = "admin@acme-corp.io",
    password: str = "SecurePass!2026",
    full_name: str = "Acme Admin",
    organization_name: str = "Acme Analytics",
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": organization_name,
        },
    )
    assert resp.status_code == 201, resp.text
    result: dict[str, Any] = resp.json()
    return result


def auth_headers(access_token: str, org_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {access_token}"}
    if org_id:
        headers["X-Organization-ID"] = org_id
    return headers
