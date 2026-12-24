"""Unit and integration tests for ETL transforms, DAG validation, and pipeline execution."""

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BadRequestError
from app.processing.transforms import validate_dag_order
from tests.conftest import auth_headers, register_user


@pytest.mark.unit
def test_dag_validator_orders_and_rejects_cycles() -> None:
    ordered = validate_dag_order(
        [
            {"name": "b", "depends_on": ["a"], "step_order": 2},
            {"name": "a", "depends_on": [], "step_order": 1},
        ]
    )
    assert [s["name"] for s in ordered] == ["a", "b"]

    with pytest.raises(BadRequestError, match="cycle"):
        validate_dag_order(
            [
                {"name": "a", "depends_on": ["b"]},
                {"name": "b", "depends_on": ["a"]},
            ]
        )


@pytest.mark.integration
def test_pipeline_execution_creates_output_version_and_lineage(client: TestClient) -> None:
    reg = register_user(client, email="etl@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    src = client.post("/api/v1/datasets", json={"name": "Raw Orders"}, headers=headers).json()
    tgt = client.post("/api/v1/datasets", json={"name": "Clean Orders"}, headers=headers).json()
    raw_csv = b"order_id,amount,region\n1,10,North\n2,200,South\n2,200,South\n3,50,East\n"
    client.post(
        f"/api/v1/datasets/{src['id']}/upload",
        files={"file": ("raw.csv", raw_csv, "text/csv")},
        headers=headers,
    )

    pipe = client.post(
        "/api/v1/pipelines",
        json={
            "name": "Clean High Value Orders",
            "source_dataset_id": src["id"],
            "target_dataset_id": tgt["id"],
            "steps": [
                {"step_order": 1, "name": "dedup", "operation": "deduplicate", "config": {}},
                {
                    "step_order": 2,
                    "name": "filter_big",
                    "operation": "filter",
                    "config": {"column": "amount", "operator": "gte", "value": 50},
                    "depends_on": ["dedup"],
                },
            ],
        },
        headers=headers,
    )
    assert pipe.status_code == 201
    run = client.post(f"/api/v1/pipelines/{pipe.json()['id']}/run", headers=headers)
    assert run.status_code == 201
    assert run.json()["status"] == "completed"
    assert run.json()["rows_input"] == 4
    assert run.json()["rows_output"] == 2
    assert len(run.json()["logs"]) >= 3
