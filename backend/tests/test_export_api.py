"""Tests for multi-format dataset export (CSV, JSON, JSONL, XLSX) and access control."""

import json

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_export_supported_formats_and_tenant_isolation(client: TestClient) -> None:
    reg_a = register_user(client, email="exp-a@acme-corp.io", organization_name="Export A")
    reg_b = register_user(client, email="exp-b@other-corp.io", organization_name="Export B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    ds = client.post("/api/v1/datasets", json={"name": "Sales ../Report"}, headers=h_a).json()
    ds_id = ds["id"]
    client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("sales.csv", b"region,amount\nNorth,12.5\nSouth,45.0\n", "text/csv")},
        headers=h_a,
    )

    csv_res = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=csv", headers=h_a)
    assert csv_res.status_code == 200
    assert "region,amount" in csv_res.text
    assert ".." not in csv_res.headers["content-disposition"]

    json_res = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=json", headers=h_a)
    assert json_res.status_code == 200
    assert len(json_res.json()) == 2

    jsonl_res = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=jsonl", headers=h_a)
    assert jsonl_res.status_code == 200
    lines = [json.loads(line) for line in jsonl_res.text.strip().splitlines()]
    assert len(lines) == 2

    xlsx_res = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=xlsx", headers=h_a)
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"

    bad = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=exe", headers=h_a)
    assert bad.status_code == 400

    # Cross-tenant export blocked
    assert client.get(f"/api/v1/datasets/{ds_id}/export?fmt=csv", headers=h_b).status_code == 404

    # Audit trail recorded
    logs = client.get("/api/v1/admin/audit-logs?action=dataset.exported", headers=h_a)
    assert logs.status_code == 200
    assert logs.json()["total"] == 4
