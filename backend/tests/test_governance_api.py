"""Integration tests for audit redaction, retention policies, notifications, and dashboard."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.governance import record_audit_event
from tests.conftest import auth_headers, register_user


@pytest.mark.security
def test_audit_event_redacts_secrets_and_dashboard_computes_live_kpis(
    client: TestClient, db_session: Session
) -> None:
    reg = register_user(client, email="gov@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    import uuid

    record_audit_event(
        db_session,
        organization_id=uuid.UUID(reg["organization_id"]),
        actor_id=uuid.UUID(reg["user"]["id"]),
        actor_email=reg["user"]["email"],
        action="auth.login",
        resource_type="session",
        details={"password": "must-never-appear", "access_token": "tok-123", "browser": "Chrome"},
    )
    logs = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert logs.status_code == 200
    assert logs.json()["total"] == 2
    login_event = next(e for e in logs.json()["items"] if e["action"] == "auth.login")
    details = login_event["details"]
    assert details["password"] == "[REDACTED]"
    assert details["access_token"] == "[REDACTED]"
    assert details["browser"] == "Chrome"

    pol = client.post(
        "/api/v1/governance/retention-policies",
        json={"classification": "confidential", "retention_days": 180, "auto_purge": False},
        headers=headers,
    )
    assert pol.status_code == 201

    ds = client.post("/api/v1/datasets", json={"name": "Metrics"}, headers=headers).json()
    client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("m.csv", b"a,b\n1,2\n3,4\n", "text/csv")},
        headers=headers,
    )
    dash = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["dataset_count"] == 1
    assert dash.json()["total_rows"] == 2
    assert dash.json()["storage_used_bytes"] > 0
