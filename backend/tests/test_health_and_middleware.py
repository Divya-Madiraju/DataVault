"""Unit tests for FastAPI app factory, health endpoints, and security headers."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.unit
def test_health_endpoint_and_security_headers() -> None:
    app = create_app(Settings(app_env="test", database_url="sqlite:///:memory:"))
    client = TestClient(app)
    resp = client.get("/health", headers={"X-Request-ID": "req-health-1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "DataVault"
    assert resp.headers["X-Request-ID"] == "req-health-1"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


@pytest.mark.unit
def test_openapi_disabled_in_production() -> None:
    cfg = Settings(
        app_env="production",
        secret_key="p" * 40,
        encryption_key="e" * 44,
        database_url="sqlite:///:memory:",
    )
    app = create_app(cfg)
    assert app.openapi_url is None
    assert app.docs_url is None


@pytest.mark.unit
def test_ready_endpoint_reports_dependency_status(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(Settings(app_env="test", database_url="sqlite:///:memory:"))
    monkeypatch.setattr("app.main.check_db_health", lambda: True)
    client = TestClient(app)
    resp = client.get("/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"
    assert resp.json()["checks"]["database"] == "ok"

    monkeypatch.setattr("app.main.check_db_health", lambda: False)
    resp_down = client.get("/ready")
    assert resp_down.status_code == 503
    assert resp_down.json()["status"] == "degraded"
