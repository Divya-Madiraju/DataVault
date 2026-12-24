"""Integration tests for audit logging on pipeline, admin, and governance operations."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_pipeline_admin_and_retention_emit_audit_events(client: TestClient) -> None:
    reg = register_user(client, email="ops-audit@acme-corp.io", organization_name="Ops Audit Org")
    headers = auth_headers(reg["access_token"])

    # Invite user & change role
    inv = client.post(
        "/api/v1/admin/users/invite",
        json={"email": "analyst@acme-corp.io", "full_name": "Data Analyst", "role": "data_analyst"},
        headers=headers,
    )
    assert inv.status_code == 201
    user_id = inv.json()["id"]
    chg = client.patch(
        f"/api/v1/admin/users/{user_id}/roles",
        json={"role": "data_engineer"},
        headers=headers,
    )
    assert chg.status_code == 200

    # Retention policy
    pol = client.post(
        "/api/v1/governance/retention-policies",
        json={"classification": "restricted", "retention_days": 365, "auto_purge": True},
        headers=headers,
    )
    assert pol.status_code == 201

    # Pipeline create & run
    ds = client.post("/api/v1/datasets", json={"name": "Orders"}, headers=headers).json()
    client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("orders.csv", b"region,amount\nEast,10\nEast,10\nWest,20\n", "text/csv")},
        headers=headers,
    )
    pipe = client.post(
        "/api/v1/pipelines",
        json={
            "name": "Dedup Orders",
            "source_dataset_id": ds["id"],
            "steps": [{"step_order": 1, "name": "dedup", "operation": "deduplicate"}],
        },
        headers=headers,
    )
    assert pipe.status_code == 201
    run = client.post(f"/api/v1/pipelines/{pipe.json()['id']}/run", headers=headers)
    assert run.status_code == 201
    assert run.json()["status"] == "completed"

    logs = client.get("/api/v1/admin/audit-logs?page_size=100", headers=headers)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert {
        "admin.member_invited",
        "admin.role_updated",
        "governance.retention_policy_upserted",
        "pipeline.created",
        "pipeline.executed",
    }.issubset(actions)
