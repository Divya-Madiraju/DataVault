"""Integration tests for data catalog search, data dictionary, and metadata endpoints."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_catalog_search_dictionary_and_related_datasets(client: TestClient) -> None:
    reg = register_user(client, email="cat@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    d1 = client.post(
        "/api/v1/datasets",
        json={"name": "Orders 2026", "tags": ["sales", "core"], "is_synthetic": True},
        headers=headers,
    ).json()
    d2 = client.post(
        "/api/v1/datasets",
        json={"name": "Invoices 2026", "tags": ["sales"], "is_synthetic": True},
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/datasets/{d1['id']}/upload",
        files={"file": ("orders.csv", b"order_id,customer_email\n1,a@b.com\n", "text/csv")},
        headers=headers,
    )

    # Search by column name finds dataset via data dictionary join
    res = client.get("/api/v1/catalog/search?q=customer_email", headers=headers)
    assert res.status_code == 200
    assert res.json()["total"] == 1
    assert res.json()["items"][0]["id"] == d1["id"]

    # Tag filter finds both datasets
    by_tag = client.get("/api/v1/catalog/search?tag=sales", headers=headers)
    assert by_tag.json()["total"] == 2

    # Metadata endpoint returns related dataset sharing "sales" tag
    meta = client.get(f"/api/v1/catalog/metadata/{d1['id']}", headers=headers)
    assert meta.status_code == 200
    assert any(r["id"] == d2["id"] for r in meta.json()["related_datasets"])

    # Dictionary search
    dd = client.get("/api/v1/catalog/dictionary?q=customer", headers=headers)
    assert dd.status_code == 200
    assert len(dd.json()) == 1
    assert dd.json()[0]["name"] == "customer_email"
