"""Tests for validation profile delete/clone, org quality overview, and AST safety."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.validation.engine import RuleSpec, validate_dataframe
from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_validation_profile_clone_delete_and_quality_overview(client: TestClient) -> None:
    reg_a = register_user(client, email="valp-a@acme-corp.io", organization_name="Val A")
    reg_b = register_user(client, email="valp-b@other-corp.io", organization_name="Val B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    prof = client.post(
        "/api/v1/validation/profiles",
        json={
            "name": "Baseline Profile",
            "is_template": True,
            "rules": [
                {
                    "name": "amt_pos",
                    "rule_type": "range",
                    "column_name": "amount",
                    "parameters": {"min": 0},
                }
            ],
        },
        headers=h_a,
    )
    assert prof.status_code == 201
    pid = prof.json()["id"]

    cloned = client.post(
        f"/api/v1/validation/profiles/{pid}/clone?name=Cloned%20Profile", headers=h_a
    )
    assert cloned.status_code == 201
    assert len(cloned.json()["rules"]) == 1

    # Cross-tenant cannot delete
    assert client.delete(f"/api/v1/validation/profiles/{pid}", headers=h_b).status_code == 404
    assert client.delete(f"/api/v1/validation/profiles/{pid}", headers=h_a).status_code == 200

    # Upload dataset & compute quality overview
    ds = client.post("/api/v1/datasets", json={"name": "Quality Sample"}, headers=h_a).json()
    client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("q.csv", b"amount,region\n10,East\n20,West\n", "text/csv")},
        headers=h_a,
    )
    assert client.get(f"/api/v1/datasets/{ds['id']}/quality", headers=h_a).status_code == 200

    overview = client.get("/api/v1/quality/overview", headers=h_a)
    assert overview.status_code == 200
    assert overview.json()["measured_datasets"] == 1
    assert "accuracy_proxy" in overview.json()["averages"]
    assert "ground-truth" in overview.json()["accuracy_disclosure"]


@pytest.mark.security
@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('echo pwned')",
        "(lambda x: x)(1)",
        "value.__class__.__mro__",
        "eval('1+1')",
        "open('/etc/passwd')",
        "value == __import__('os')",
    ],
)
def test_custom_expression_rejects_unsafe_ast_constructs(expr: str) -> None:
    df = pd.DataFrame({"value": [1, 2, 3]})
    rule = RuleSpec(
        name="unsafe",
        rule_type="custom_expression",
        column_name="value",
        parameters={"expression": expr},
    )
    res = validate_dataframe(df, [rule])
    assert len(res.issues) >= 1
    assert res.issues[0].severity == "error"
