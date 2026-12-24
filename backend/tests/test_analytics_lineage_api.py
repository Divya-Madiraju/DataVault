"""Integration tests for dataset profiling, analytics aggregation, and lineage graph APIs."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_profiling_analytics_and_lineage_graph(client: TestClient) -> None:
    reg = register_user(client, email="bi@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    src = client.post("/api/v1/datasets", json={"name": "Sales Src"}, headers=headers).json()
    tgt = client.post("/api/v1/datasets", json={"name": "Sales Clean"}, headers=headers).json()
    csv_data = (
        b"date,region,amount,qty\n"
        b"2026-01-05,North,100,2\n"
        b"2026-01-12,South,250,5\n"
        b"2026-02-03,North,150,3\n"
        b"2026-02-20,East,900,1\n"
    )
    client.post(
        f"/api/v1/datasets/{src['id']}/upload",
        files={"file": ("sales.csv", csv_data, "text/csv")},
        headers=headers,
    )

    prof = client.get(f"/api/v1/datasets/{src['id']}/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["row_count"] == 4
    assert "amount" in prof.json()["numeric_columns"]
    assert len(prof.json()["correlation_matrix"]["matrix"]) == 2

    grouped = client.post(
        f"/api/v1/datasets/{src['id']}/analytics",
        json={"group_by": "region", "metric_column": "amount", "agg_func": "sum"},
        headers=headers,
    )
    assert grouped.status_code == 200
    assert grouped.json()["kind"] == "grouped"
    assert grouped.json()["points"][0]["label"] == "East"

    ts = client.post(
        f"/api/v1/datasets/{src['id']}/analytics",
        json={
            "date_column": "date",
            "metric_column": "amount",
            "agg_func": "sum",
            "date_freq": "M",
        },
        headers=headers,
    )
    assert ts.status_code == 200
    assert len(ts.json()["points"]) == 2

    # Run pipeline to produce lineage edges
    pipe = client.post(
        "/api/v1/pipelines",
        json={
            "name": "PassThrough",
            "source_dataset_id": src["id"],
            "target_dataset_id": tgt["id"],
            "steps": [{"step_order": 1, "name": "s1", "operation": "deduplicate", "config": {}}],
        },
        headers=headers,
    ).json()
    client.post(f"/api/v1/pipelines/{pipe['id']}/run", headers=headers)

    lineage = client.get(f"/api/v1/datasets/{src['id']}/lineage", headers=headers)
    assert lineage.status_code == 200
    assert len(lineage.json()["nodes"]) == 3
    assert len(lineage.json()["edges"]) == 2
