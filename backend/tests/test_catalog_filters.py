"""Regression tests for catalog filtering, discovery modes, and metadata relationships."""

import uuid

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_catalog_filters_modes_and_related_datasets(client: TestClient) -> None:
    reg = register_user(client)
    hdrs = auth_headers(reg["access_token"])
    me = client.get("/api/v1/auth/me", headers=hdrs).json()
    owner_id = me["user"]["id"]

    # Create two tag-linked datasets and one unrelated dataset
    d1 = client.post(
        "/api/v1/datasets",
        json={"name": "Clean Sales", "classification": "internal", "tags": ["revenue", "q4"]},
        headers=hdrs,
    ).json()
    d2 = client.post(
        "/api/v1/datasets",
        json={"name": "Corrupt Sales", "classification": "confidential", "tags": ["revenue"]},
        headers=hdrs,
    ).json()
    d3 = client.post(
        "/api/v1/datasets",
        json={"name": "Sensor Archive", "classification": "public", "tags": ["iot"]},
        headers=hdrs,
    ).json()

    # Upload payloads so quality scores & columns can be generated
    client.post(
        f"/api/v1/datasets/{d1['id']}/upload",
        files={"file": ("clean.csv", b"order_id,amount\n1,100\n2,200\n", "text/csv")},
        headers=hdrs,
    )
    client.post(
        f"/api/v1/datasets/{d2['id']}/upload",
        files={"file": ("bad.csv", b"order_id,amount\n,\n1,50\n1,50\n", "text/csv")},
        headers=hdrs,
    )
    client.post(
        f"/api/v1/datasets/{d3['id']}/upload",
        files={"file": ("iot.csv", b"sensor_id,temp\ns1,22\n", "text/csv")},
        headers=hdrs,
    )

    # Validate clean dataset -> high quality; validate corrupt dataset -> lower quality
    assert (
        client.post(f"/api/v1/datasets/{d1['id']}/validate", json={}, headers=hdrs).status_code
        == 201
    )
    assert (
        client.post(f"/api/v1/datasets/{d2['id']}/validate", json={}, headers=hdrs).status_code
        == 201
    )

    # Filter by min_quality (Clean Sales >= 90, Corrupt Sales excluded)
    hi = client.get("/api/v1/catalog/search", params={"min_quality": 90.0}, headers=hdrs).json()
    assert [x["id"] for x in hi["items"]] == [d1["id"]]

    # Filter by owner_id and updated_after
    by_owner = client.get(
        "/api/v1/catalog/search", params={"owner_id": owner_id}, headers=hdrs
    ).json()
    assert len(by_owner["items"]) == 3
    no_owner = client.get(
        "/api/v1/catalog/search", params={"owner_id": str(uuid.uuid4())}, headers=hdrs
    ).json()
    assert no_owner["items"] == []

    future = client.get(
        "/api/v1/catalog/search", params={"updated_after": "2099-01-01T00:00:00Z"}, headers=hdrs
    ).json()
    assert future["items"] == []

    # Access d3 via preview multiple times and bookmark d2 as favorite
    for _ in range(3):
        assert client.get(f"/api/v1/datasets/{d3['id']}/preview", headers=hdrs).status_code == 200
    fav = client.post(f"/api/v1/datasets/{d2['id']}/favorite", headers=hdrs)
    assert fav.status_code == 200 and fav.json()["is_favorite"] is True

    pop = client.get("/api/v1/catalog/search", params={"mode": "popular"}, headers=hdrs).json()
    assert pop["items"][0]["id"] == d3["id"]

    rec = client.get("/api/v1/catalog/search", params={"mode": "recent"}, headers=hdrs).json()
    assert rec["items"][0]["id"] == d3["id"]

    fav_list = client.get(
        "/api/v1/catalog/search", params={"mode": "favorites"}, headers=hdrs
    ).json()
    assert [x["id"] for x in fav_list["items"]] == [d2["id"]]

    # Related datasets share 'revenue' tag; archived or deleted datasets are excluded
    meta = client.get(f"/api/v1/catalog/metadata/{d1['id']}", headers=hdrs)
    assert meta.status_code == 200
    body = meta.json()
    assert {r["id"] for r in body["related_datasets"]} == {d2["id"]}
    assert [c["name"] for c in body["columns"]] == ["order_id", "amount"]

    # Cross-tenant metadata lookup blocked with 404
    other = register_user(client, email="other@tenant2.io", organization_name="Tenant 2")
    other_hdrs = auth_headers(other["access_token"])
    assert client.get(f"/api/v1/catalog/metadata/{d1['id']}", headers=other_hdrs).status_code == 404
