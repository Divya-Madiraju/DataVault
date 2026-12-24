"""Integration tests for validation profiles, execution, issue export, and quality APIs."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_validation_run_report_and_quality_history_api(client: TestClient) -> None:
    reg = register_user(client, email="val@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    ds = client.post("/api/v1/datasets", json={"name": "Inventory"}, headers=headers).json()
    ds_id = ds["id"]
    csv_data = b"sku,stock\nSKU-1,10\nSKU-2,-5\nSKU-2,20\nSKU-4,\n"
    up = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("inv.csv", csv_data, "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201

    prof = client.post(
        "/api/v1/validation/profiles",
        json={
            "name": "Inventory Hygiene",
            "is_template": True,
            "rules": [
                {"name": "sku_unique", "rule_type": "unique", "column_name": "sku"},
                {
                    "name": "stock_non_neg",
                    "rule_type": "range",
                    "column_name": "stock",
                    "parameters": {"min": 0},
                },
                {"name": "stock_required", "rule_type": "not_null", "column_name": "stock"},
            ],
        },
        headers=headers,
    )
    assert prof.status_code == 201
    profile_id = prof.json()["id"]

    run = client.post(
        f"/api/v1/datasets/{ds_id}/validate",
        json={"profile_id": profile_id},
        headers=headers,
    )
    assert run.status_code == 201
    run_id = run.json()["id"]
    assert run.json()["error_count"] == 3
    assert run.json()["total_rows_checked"] == 4

    issues = client.get(f"/api/v1/validation-runs/{run_id}/issues", headers=headers)
    assert issues.status_code == 200
    assert len(issues.json()) == 3

    csv_report = client.get(f"/api/v1/validation-runs/{run_id}/report?fmt=csv", headers=headers)
    assert csv_report.status_code == 200
    assert "sku_unique" in csv_report.text

    qual = client.get(f"/api/v1/datasets/{ds_id}/quality", headers=headers)
    assert qual.status_code == 200
    assert 0.0 <= qual.json()["overall_score"] <= 100.0
    hist = client.get(f"/api/v1/datasets/{ds_id}/quality/history", headers=headers)
    assert len(hist.json()) == 1
