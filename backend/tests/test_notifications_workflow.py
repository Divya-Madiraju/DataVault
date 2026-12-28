"""Tests for automated notifications on validation/pipeline failures and bulk read-all."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_notifications_emitted_on_failures_and_bulk_read_all(client: TestClient) -> None:
    reg = register_user(client)
    hdrs = auth_headers(reg["access_token"])

    # Create and upload dataset containing null ID so default/custom not_null validation fails
    ds = client.post("/api/v1/datasets", json={"name": "Bad Telemetry"}, headers=hdrs).json()
    up = client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("bad.csv", b"id,temp\n,45\n2,50\n", "text/csv")},
        headers=hdrs,
    )
    assert up.status_code == 201

    prof = client.post(
        "/api/v1/validation/profiles",
        json={
            "name": "Strict ID",
            "rules": [
                {
                    "name": "id_present",
                    "rule_type": "not_null",
                    "column_name": "id",
                    "severity": "error",
                }
            ],
        },
        headers=hdrs,
    ).json()
    val = client.post(
        f"/api/v1/datasets/{ds['id']}/validate",
        json={"profile_id": prof["id"]},
        headers=hdrs,
    )
    assert val.status_code == 201
    assert val.json()["error_count"] >= 1

    # Also trigger a failing pipeline run
    pipe = client.post(
        "/api/v1/pipelines",
        json={
            "name": "Failing Pipe",
            "source_dataset_id": ds["id"],
            "steps": [
                {
                    "step_order": 1,
                    "name": "bad_step",
                    "operation": "filter",
                    "config": {"column": "does_not_exist", "operator": "eq", "value": "x"},
                }
            ],
        },
        headers=hdrs,
    ).json()
    run = client.post(f"/api/v1/pipelines/{pipe['id']}/run", headers=hdrs)
    assert run.status_code == 201
    assert run.json()["status"] == "failed"

    notifs = client.get("/api/v1/notifications", headers=hdrs)
    assert notifs.status_code == 200
    items = notifs.json()
    categories = {n["category"] for n in items}
    assert {"quality", "pipeline"}.issubset(categories)
    assert all(not n["is_read"] for n in items)

    # Mark all read via bulk endpoint
    mark = client.post("/api/v1/notifications/read-all", headers=hdrs)
    assert mark.status_code == 200

    after = client.get("/api/v1/notifications", headers=hdrs).json()
    assert len(after) >= 2
    assert all(n["is_read"] for n in after)
