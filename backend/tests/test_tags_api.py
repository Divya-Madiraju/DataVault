"""Tests for organization-scoped Tag CRUD endpoints and tenant isolation."""

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_tag_crud_conflict_and_cascade_detach(client: TestClient) -> None:
    session = register_user(client)
    hdrs = auth_headers(session["access_token"])

    # Create tag via POST and create a dataset referencing it
    t1 = client.post(
        "/api/v1/datasets/tags", json={"name": "Finance", "color": "#10b981"}, headers=hdrs
    )
    assert t1.status_code == 201
    tag1 = t1.json()
    assert tag1["name"] == "finance"

    t2 = client.post(
        "/api/v1/datasets/tags", json={"name": "pii", "color": "#ef4444"}, headers=hdrs
    )
    assert t2.status_code == 201
    tag2_id = t2.json()["id"]

    ds = client.post(
        "/api/v1/datasets",
        json={"name": "Ledger", "tags": ["finance"]},
        headers=hdrs,
    )
    assert ds.status_code == 201
    ds_id = ds.json()["id"]

    # Rename & recolor succeeds
    upd = client.patch(
        f"/api/v1/datasets/tags/{tag1['id']}",
        json={"name": "Corporate Finance", "color": "#6366f1"},
        headers=hdrs,
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "corporate finance"
    assert upd.json()["color"] == "#6366f1"

    # Renaming to duplicate name returns 409 Conflict
    dup = client.patch(
        f"/api/v1/datasets/tags/{tag2_id}",
        json={"name": "corporate finance"},
        headers=hdrs,
    )
    assert dup.status_code == 409

    # Cross-tenant modification/deletion rejected with 404
    other = register_user(client, email="other@org2.io", organization_name="Org Two")
    other_hdrs = auth_headers(other["access_token"])
    assert (
        client.patch(
            f"/api/v1/datasets/tags/{tag1['id']}", json={"name": "hijack"}, headers=other_hdrs
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/datasets/tags/{tag1['id']}", headers=other_hdrs).status_code == 404
    )

    # Deleting tag detaches it cleanly without deleting dataset
    dele = client.delete(f"/api/v1/datasets/tags/{tag1['id']}", headers=hdrs)
    assert dele.status_code == 200

    ds_after = client.get(f"/api/v1/datasets/{ds_id}", headers=hdrs)
    assert ds_after.status_code == 200
    assert ds_after.json()["tags"] == []

    # Verify audit records exist
    logs = client.get("/api/v1/admin/audit-logs?resource_type=tag", headers=hdrs)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert {"tag.created", "tag.updated", "tag.deleted"}.issubset(actions)
