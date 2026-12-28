"""Regression tests for SHA-256 version checksums, dataset duplication, and quota limits."""

import hashlib
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.identity import Organization
from tests.conftest import auth_headers, register_user


def test_sha256_version_checksums_duplicate_and_org_quota(
    client: TestClient, db_session: Session
) -> None:
    reg = register_user(client)
    hdrs = auth_headers(reg["access_token"])
    org_id = uuid.UUID(reg["organization_id"])

    ds = client.post("/api/v1/datasets", json={"name": "Ledger"}, headers=hdrs).json()
    ds_id = ds["id"]

    v1_bytes = b"id,amount\n1,10\n"
    v1_resp = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("ledger_v1.csv", v1_bytes, "text/csv")},
        headers=hdrs,
    )
    assert v1_resp.status_code == 201
    v1 = v1_resp.json()
    assert v1["checksum_sha256"] == hashlib.sha256(v1_bytes).hexdigest()

    v2_bytes = b"id,amount,region\n1,10,US\n2,25,EU\n"
    v2_resp = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("ledger_v2.csv", v2_bytes, "text/csv")},
        headers=hdrs,
    )
    assert v2_resp.status_code == 201
    v2 = v2_resp.json()
    assert v2["checksum_sha256"] == hashlib.sha256(v2_bytes).hexdigest()
    assert v2["checksum_sha256"] != v1["checksum_sha256"]

    cmp_resp = client.get(
        f"/api/v1/datasets/{ds_id}/versions/compare",
        params={"from_version_id": v1["id"], "to_version_id": v2["id"]},
        headers=hdrs,
    )
    assert cmp_resp.status_code == 200
    cmp_body = cmp_resp.json()
    assert cmp_body["checksum_changed"] is True
    assert cmp_body["added_columns"] == ["region"]
    assert cmp_body["row_delta"] == 1

    # Duplicate copies active payload while preserving immutable SHA-256 digest
    dup = client.post(
        f"/api/v1/datasets/{ds_id}/duplicate",
        params={"new_name": "Ledger Copy"},
        headers=hdrs,
    )
    assert dup.status_code == 200
    clone_versions = client.get(
        f"/api/v1/datasets/{dup.json()['id']}/versions", headers=hdrs
    ).json()
    assert len(clone_versions) == 1
    assert clone_versions[0]["checksum_sha256"] == v2["checksum_sha256"]

    summary = client.get("/api/v1/dashboard/summary", headers=hdrs).json()
    used_bytes = summary["storage_used_bytes"]
    assert used_bytes == len(v1_bytes) + 2 * len(v2_bytes)

    # Set tight quota headroom and confirm oversized upload fails cleanly with HTTP 413
    org = db_session.get(Organization, org_id)
    assert org is not None
    org.storage_quota_bytes = used_bytes + 5
    db_session.commit()

    blocked = client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("too_big.csv", b"id,amount\n3,300\n4,400\n5,500\n", "text/csv")},
        headers=hdrs,
    )
    assert blocked.status_code == 413
    assert "quota" in blocked.json()["error"]["message"].lower()
