"""Tests for export filename sanitization, missing Parquet engine handling, and RBAC denial."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BadRequestError
from app.processing.exporters import export_dataframe, safe_export_filename
from tests.conftest import auth_headers, register_user


def test_safe_export_filename_and_missing_parquet_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    sanitized = safe_export_filename("../../etc/passwd\r\n;evil", "csv")
    assert "/" not in sanitized
    assert "\\" not in sanitized
    assert ".." not in sanitized
    assert sanitized.endswith(".csv")

    assert safe_export_filename("!!!", "json") == "dataset.json"
    long_name = safe_export_filename("A" * 150, "xlsx")
    assert len(long_name) == 85  # 80 chars + ".xlsx"

    def _raise_import(*_args: object, **_kwargs: object) -> None:
        raise ImportError("No pyarrow available")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", _raise_import)
    with pytest.raises(BadRequestError, match="pyarrow or fastparquet"):
        export_dataframe(pd.DataFrame({"a": [1, 2]}), "parquet")


def test_data_viewer_can_view_dataset_but_denied_export_by_rbac(client: TestClient) -> None:
    admin = register_user(client, email="exp-admin@acme-corp.io", organization_name="Gov Org")
    admin_org_id = admin["organization_id"]
    admin_hdrs = auth_headers(admin["access_token"])

    viewer = register_user(
        client, email="viewer-exp@other.io", organization_name="Viewer Personal Org"
    )
    invite = client.post(
        "/api/v1/admin/users/invite",
        json={"email": "viewer-exp@other.io", "role": "data_viewer"},
        headers=admin_hdrs,
    )
    assert invite.status_code == 201

    ds = client.post(
        "/api/v1/datasets",
        json={"name": "Restricted Finance"},
        headers=admin_hdrs,
    ).json()
    ds_id = ds["id"]
    up = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("fin.csv", b"acct,balance\nA1,100\n", "text/csv")},
        headers=admin_hdrs,
    )
    assert up.status_code == 201

    viewer_in_gov = auth_headers(viewer["access_token"], admin_org_id)
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=viewer_in_gov).status_code == 200
    denied = client.get(f"/api/v1/datasets/{ds_id}/export?fmt=csv", headers=viewer_in_gov)
    assert denied.status_code == 403
