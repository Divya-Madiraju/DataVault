"""Integration tests for folder rename, reparent cycle protection, and safe deletion."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_folder_crud_cycle_guard_and_detach(client: TestClient) -> None:
    reg_a = register_user(client, email="fold-a@acme-corp.io", organization_name="Folder A")
    reg_b = register_user(client, email="fold-b@other-corp.io", organization_name="Folder B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    f1 = client.post("/api/v1/datasets/folders", json={"name": "Finance"}, headers=h_a).json()
    f2 = client.post(
        "/api/v1/datasets/folders",
        json={"name": "Quarterly", "parent_id": f1["id"]},
        headers=h_a,
    ).json()

    # Self-parent and cycle rejected
    assert (
        client.patch(
            f"/api/v1/datasets/folders/{f1['id']}", json={"parent_id": f1["id"]}, headers=h_a
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/datasets/folders/{f1['id']}", json={"parent_id": f2["id"]}, headers=h_a
        ).status_code
        == 400
    )

    # Rename succeeds
    ren = client.patch(
        f"/api/v1/datasets/folders/{f1['id']}",
        json={"name": "Finance & Tax", "description": "Core ledgers"},
        headers=h_a,
    )
    assert ren.status_code == 200
    assert ren.json()["name"] == "Finance & Tax"

    # Cross-tenant denied
    assert client.delete(f"/api/v1/datasets/folders/{f1['id']}", headers=h_b).status_code == 404

    # Assign dataset to folder, delete folder, verify dataset survives at root
    ds = client.post(
        "/api/v1/datasets", json={"name": "Q1 Ledger", "folder_id": f1["id"]}, headers=h_a
    ).json()
    assert client.delete(f"/api/v1/datasets/folders/{f1['id']}", headers=h_a).status_code == 200

    fetched_ds = client.get(f"/api/v1/datasets/{ds['id']}", headers=h_a).json()
    assert fetched_ds["folder_id"] is None

    # Child folder promoted to root
    folders = client.get("/api/v1/datasets/folders", headers=h_a).json()
    assert len(folders) == 1
    assert folders[0]["id"] == f2["id"]
    assert folders[0]["parent_id"] is None
