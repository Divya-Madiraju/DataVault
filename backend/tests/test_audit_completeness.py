"""Tests for audit completeness across folder/profile actions and recursive secret redaction."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.audit import record_audit_event
from tests.conftest import auth_headers, register_user


def test_folder_and_profile_audit_events_and_secret_redaction(
    client: TestClient, db_session: Session
) -> None:
    reg = register_user(client)
    hdrs = auth_headers(reg["access_token"])
    org_id = uuid.UUID(reg["organization_id"])

    # Folder create / update / delete emit complete audit trail
    f = client.post("/api/v1/datasets/folders", json={"name": "Finance"}, headers=hdrs)
    assert f.status_code == 201
    fid = f.json()["id"]
    assert (
        client.patch(
            f"/api/v1/datasets/folders/{fid}", json={"name": "Global Finance"}, headers=hdrs
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/datasets/folders/{fid}", headers=hdrs).status_code == 200

    # Validation profile create / delete emit complete audit trail
    prof = client.post(
        "/api/v1/validation/profiles",
        json={
            "name": "Baseline Profile",
            "rules": [{"name": "nn_id", "rule_type": "not_null", "column_name": "id"}],
        },
        headers=hdrs,
    )
    assert prof.status_code == 201
    pid = prof.json()["id"]
    assert client.delete(f"/api/v1/validation/profiles/{pid}", headers=hdrs).status_code == 200

    # Verify secret redaction in audit details (nested dicts & lists)
    ev = record_audit_event(
        db_session,
        organization_id=org_id,
        actor_id=None,
        actor_email="admin@acme-corp.io",
        action="security.probe",
        resource_type="settings",
        details={
            "password": "SuperSecretPassword!",
            "api_key": "dv_live_secret_123",
            "nested": {"access_token": "jwt.secret.part", "safe_metric": 42},
            "list_items": [{"refresh_token": "rt_secret"}, {"count": 3}],
        },
    )
    assert ev.details["password"] == "[REDACTED]"
    assert ev.details["api_key"] == "[REDACTED]"
    nested = ev.details["nested"]
    assert isinstance(nested, dict)
    assert nested["access_token"] == "[REDACTED]"
    assert nested["safe_metric"] == 42
    items_list = ev.details["list_items"]
    assert isinstance(items_list, list)
    assert items_list[0]["refresh_token"] == "[REDACTED]"
    assert items_list[1]["count"] == 3

    logs = client.get("/api/v1/admin/audit-logs?page_size=100", headers=hdrs)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert {
        "folder.created",
        "folder.updated",
        "folder.deleted",
        "validation.profile_created",
        "validation.profile_deleted",
        "security.probe",
    }.issubset(actions)
    raw_logs_text = logs.text
    assert "SuperSecretPassword!" not in raw_logs_text
    assert "dv_live_secret_123" not in raw_logs_text
    assert "jwt.secret.part" not in raw_logs_text
