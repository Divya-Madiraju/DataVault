"""Tests for pipeline PATCH, DELETE, and failed-run retry endpoints."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_pipeline_patch_retry_and_delete_lifecycle(client: TestClient) -> None:
    session = register_user(client)
    hdrs = auth_headers(session["access_token"])

    src = client.post("/api/v1/datasets", json={"name": "Orders"}, headers=hdrs).json()
    raw = b"id,amount\n1,20\n2,80\n"
    up = client.post(
        f"/api/v1/datasets/{src['id']}/upload",
        files={"file": ("orders.csv", raw, "text/csv")},
        headers=hdrs,
    )
    assert up.status_code == 201

    # Start with a deliberately invalid column step to trigger failure recovery flow
    created = client.post(
        "/api/v1/pipelines",
        json={
            "name": "Orders Pipeline",
            "source_dataset_id": src["id"],
            "max_retries": 1,
            "steps": [
                {
                    "step_order": 1,
                    "name": "bad_filter",
                    "operation": "filter",
                    "config": {"column": "missing_col", "operator": "gt", "value": 10},
                }
            ],
        },
        headers=hdrs,
    )
    assert created.status_code == 201
    pid = created.json()["id"]

    fail_run = client.post(f"/api/v1/pipelines/{pid}/run", headers=hdrs)
    assert fail_run.status_code == 201
    assert fail_run.json()["status"] == "failed"
    assert fail_run.json()["attempt"] == 1
    run_id = fail_run.json()["id"]

    # Cyclic steps rejected on PATCH
    bad_patch = client.patch(
        f"/api/v1/pipelines/{pid}",
        json={
            "steps": [
                {"step_order": 1, "name": "a", "operation": "deduplicate", "depends_on": ["b"]},
                {"step_order": 2, "name": "b", "operation": "deduplicate", "depends_on": ["a"]},
            ]
        },
        headers=hdrs,
    )
    assert bad_patch.status_code == 400

    # Fix step via PATCH and retry failed run
    good_patch = client.patch(
        f"/api/v1/pipelines/{pid}",
        json={
            "name": "Orders Pipeline v2",
            "steps": [
                {
                    "step_order": 1,
                    "name": "valid_filter",
                    "operation": "filter",
                    "config": {"column": "amount", "operator": "gt", "value": 50},
                }
            ],
        },
        headers=hdrs,
    )
    assert good_patch.status_code == 200
    assert good_patch.json()["name"] == "Orders Pipeline v2"

    retried = client.post(f"/api/v1/pipelines/runs/{run_id}/retry", headers=hdrs)
    assert retried.status_code == 201
    assert retried.json()["status"] == "completed"
    assert retried.json()["attempt"] == 2
    assert retried.json()["rows_output"] == 1

    # Retrying a completed run fails cleanly with 400
    done_retry = client.post(
        f"/api/v1/pipelines/runs/{retried.json()['id']}/retry", headers=hdrs
    )
    assert done_retry.status_code == 400

    # Tenant isolation on PATCH/DELETE
    other = register_user(client, email="other@tenant.io", organization_name="Tenant Two")
    other_hdrs = auth_headers(other["access_token"])
    assert (
        client.patch(
            f"/api/v1/pipelines/{pid}", json={"name": "Hijacked"}, headers=other_hdrs
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/pipelines/{pid}", headers=other_hdrs).status_code == 404

    # Delete removes pipeline cleanly
    deleted = client.delete(f"/api/v1/pipelines/{pid}", headers=hdrs)
    assert deleted.status_code == 200
    remaining = client.get("/api/v1/pipelines", headers=hdrs).json()
    assert all(p["id"] != pid for p in remaining)
