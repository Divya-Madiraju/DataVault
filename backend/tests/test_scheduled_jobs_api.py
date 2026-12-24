"""Integration tests for scheduled jobs CRUD, cron validation, triggering, and isolation."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_scheduled_jobs_lifecycle_and_tenant_isolation(client: TestClient) -> None:
    reg_a = register_user(client, email="sched-a@acme-corp.io", organization_name="Sched A")
    reg_b = register_user(client, email="sched-b@other-corp.io", organization_name="Sched B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    # Invalid cron rejected
    bad = client.post(
        "/api/v1/scheduled-jobs",
        json={"name": "Bad", "job_type": "retention_sweep", "cron_expression": "not-a-cron"},
        headers=h_a,
    )
    assert bad.status_code == 422

    # Create dataset + pipeline
    ds = client.post("/api/v1/datasets", json={"name": "Events"}, headers=h_a).json()
    client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("e.csv", b"id,val\n1,10\n2,20\n", "text/csv")},
        headers=h_a,
    )
    pipe = client.post(
        "/api/v1/pipelines",
        json={
            "name": "Clean Events",
            "source_dataset_id": ds["id"],
            "steps": [{"step_order": 1, "name": "dedup", "operation": "deduplicate"}],
        },
        headers=h_a,
    ).json()

    created = client.post(
        "/api/v1/scheduled-jobs",
        json={
            "name": "Nightly Clean",
            "job_type": "pipeline",
            "pipeline_id": pipe["id"],
            "cron_expression": "0 2 * * *",
        },
        headers=h_a,
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    # Cross-tenant cannot access or delete
    assert client.get("/api/v1/scheduled-jobs", headers=h_b).json() == []
    assert client.delete(f"/api/v1/scheduled-jobs/{job_id}", headers=h_b).status_code == 404

    # Trigger executes linked pipeline
    trig = client.post(f"/api/v1/scheduled-jobs/{job_id}/trigger", headers=h_a)
    assert trig.status_code == 200
    assert trig.json()["last_status"] == "completed"
    assert trig.json()["last_run_at"] is not None

    # Disable and delete
    upd = client.patch(f"/api/v1/scheduled-jobs/{job_id}", json={"is_enabled": False}, headers=h_a)
    assert upd.status_code == 200
    assert upd.json()["is_enabled"] is False
    assert client.delete(f"/api/v1/scheduled-jobs/{job_id}", headers=h_a).status_code == 200
