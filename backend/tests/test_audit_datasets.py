"""Integration tests verifying dataset lifecycle actions emit AuditEvent records."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_dataset_lifecycle_emits_audit_events(client: TestClient) -> None:
    reg = register_user(client, email="ds-audit@acme-corp.io", organization_name="DS Audit Org")
    headers = auth_headers(reg["access_token"])

    created = client.post(
        "/api/v1/datasets",
        json={"name": "Audited Sales", "classification": "internal"},
        headers=headers,
    )
    assert created.status_code == 201
    ds_id = created.json()["id"]

    up = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("sales.csv", b"region,amount\nNorth,100\nSouth,200\n", "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201

    assert (
        client.patch(
            f"/api/v1/datasets/{ds_id}", json={"description": "Q1 sales"}, headers=headers
        ).status_code
        == 200
    )
    link = client.get(f"/api/v1/datasets/{ds_id}/download-link", headers=headers)
    assert link.status_code == 200
    download_url = link.json()["download_url"]
    token_part = download_url.split("token=")[-1]
    dl = client.get(download_url)
    assert dl.status_code == 200

    assert client.post(f"/api/v1/datasets/{ds_id}/archive", headers=headers).status_code == 200
    assert client.post(f"/api/v1/datasets/{ds_id}/unarchive", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=headers).status_code == 200
    assert client.post(f"/api/v1/datasets/{ds_id}/restore", headers=headers).status_code == 200

    logs = client.get("/api/v1/admin/audit-logs?page_size=100", headers=headers)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert {
        "dataset.created",
        "dataset.uploaded",
        "dataset.updated",
        "dataset.download_link_created",
        "dataset.downloaded",
        "dataset.archived",
        "dataset.unarchived",
        "dataset.deleted",
        "dataset.restored",
    }.issubset(actions)
    raw = str(logs.json()["items"])
    assert token_part not in raw
