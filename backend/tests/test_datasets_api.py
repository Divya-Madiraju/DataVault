"""Integration and security tests for dataset CRUD, upload, download, versions, and sharing."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_dataset_full_lifecycle_upload_preview_download_versions(client: TestClient) -> None:
    reg = register_user(client, email="ds@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    # Folder and tag creation
    folder = client.post(
        "/api/v1/datasets/folders",
        json={"name": "Finance", "description": "Quarterly data"},
        headers=headers,
    )
    assert folder.status_code == 201
    folder_id = folder.json()["id"]

    # Create dataset
    created = client.post(
        "/api/v1/datasets",
        json={
            "name": "Quarterly Sales",
            "description": "Synthetic revenue records",
            "folder_id": folder_id,
            "classification": "internal",
            "tags": ["finance", "q4"],
            "is_synthetic": True,
        },
        headers=headers,
    )
    assert created.status_code == 201
    ds_id = created.json()["id"]
    assert created.json()["is_synthetic"] is True
    assert set(created.json()["tags"]) == {"finance", "q4"}

    # Upload v1 CSV
    csv_v1 = b"order_id,amount,region\n1,100.5,North\n2,250.0,South\n"
    up1 = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("sales_v1.csv", csv_v1, "text/csv")},
        data={"change_summary": "Initial load"},
        headers=headers,
    )
    assert up1.status_code == 201
    v1_id = up1.json()["id"]
    assert up1.json()["version_number"] == 1
    assert up1.json()["row_count"] == 2

    # Upload v2 CSV with extra column
    csv_v2 = (
        b"order_id,amount,region,channel\n"
        b"1,100.5,North,web\n2,250.0,South,store\n3,75.0,East,web\n"
    )
    up2 = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("sales_v2.csv", csv_v2, "text/csv")},
        headers=headers,
    )
    assert up2.status_code == 201
    v2_id = up2.json()["id"]
    assert up2.json()["version_number"] == 2

    # Preview
    prev = client.get(f"/api/v1/datasets/{ds_id}/preview?limit=2", headers=headers)
    assert prev.status_code == 200
    assert prev.json()["returned_rows"] == 2
    assert "channel" in prev.json()["columns"]

    # Schema inspection & column metadata edit
    schema = client.get(f"/api/v1/datasets/{ds_id}/schema", headers=headers)
    assert schema.status_code == 200
    col_id = schema.json()["columns"][0]["id"]
    upd_col = client.patch(
        f"/api/v1/datasets/{ds_id}/columns/{col_id}",
        json={"description": "Unique order identifier"},
        headers=headers,
    )
    assert upd_col.status_code == 200
    assert upd_col.json()["description"] == "Unique order identifier"

    # Compare v1 vs v2
    cmp_resp = client.get(
        f"/api/v1/datasets/{ds_id}/versions/compare",
        params={"from_version_id": v1_id, "to_version_id": v2_id},
        headers=headers,
    )
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["added_columns"] == ["channel"]
    assert cmp_resp.json()["row_delta"] == 1

    # Restore v1 (creates v3)
    restored = client.post(f"/api/v1/datasets/{ds_id}/restore/{v1_id}", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["version_number"] == 3
    assert restored.json()["row_count"] == 2

    # Signed download link & streaming download
    link = client.get(f"/api/v1/datasets/{ds_id}/download-link", headers=headers)
    assert link.status_code == 200
    dl_url = link.json()["download_url"]
    dl = client.get(dl_url)
    assert dl.status_code == 200
    assert dl.content == csv_v1

    # Missing token rejected
    assert client.get(f"/api/v1/datasets/{ds_id}/download").status_code == 401

    # Duplicate, favorite, archive, soft-delete, restore
    dup = client.post(
        f"/api/v1/datasets/{ds_id}/duplicate?new_name=Sales%20Copy", headers=headers
    )
    assert dup.status_code == 200
    fav = client.post(f"/api/v1/datasets/{ds_id}/favorite", headers=headers)
    assert fav.json()["is_favorite"] is True

    assert client.post(f"/api/v1/datasets/{ds_id}/archive", headers=headers).status_code == 200
    assert client.post(f"/api/v1/datasets/{ds_id}/unarchive", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=headers).status_code == 404
    assert client.post(f"/api/v1/datasets/{ds_id}/restore", headers=headers).status_code == 200
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=headers).status_code == 200


@pytest.mark.security
def test_dataset_cross_tenant_and_malicious_upload_rejected(client: TestClient) -> None:
    org_a = register_user(client, email="owner@alpha.io", organization_name="Alpha")
    org_b = register_user(client, email="other@beta.io", organization_name="Beta")
    ha = auth_headers(org_a["access_token"])
    hb = auth_headers(org_b["access_token"])

    ds = client.post("/api/v1/datasets", json={"name": "Alpha Secret"}, headers=ha)
    ds_id = ds.json()["id"]

    # Cross-tenant read/update/delete all return 404
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=hb).status_code == 404
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=hb).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/download-link", headers=hb).status_code == 404

    # Executable spoofed as CSV rejected
    spoof = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("evil.csv", b"MZ\x90\x00binary", "text/csv")},
        headers=ha,
    )
    assert spoof.status_code == 415

    # ZIP with path traversal rejected
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("../escape.csv", "a,b\n1,2\n")
    zip_resp = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("escape.zip", zbuf.getvalue(), "application/zip")},
        headers=ha,
    )
    assert zip_resp.status_code == 400
