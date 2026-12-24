"""Comprehensive security test suite: BOLA, SQLi, expired tokens, RBAC, headers, rate limits."""

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.cache import get_cache
from app.core.config import Settings
from app.core.security import create_jwt_token
from app.db.base import Base
from app.db.session import create_db_engine, get_db
from app.main import create_app
from tests.conftest import auth_headers, register_user


@pytest.mark.security
def test_bola_and_sqli_defenses_across_modules(client: TestClient) -> None:
    reg_a = register_user(client, email="sec-a@acme-corp.io", organization_name="Sec A")
    reg_b = register_user(client, email="sec-b@other-corp.io", organization_name="Sec B")
    h_a = auth_headers(reg_a["access_token"])
    h_b = auth_headers(reg_b["access_token"])

    ds = client.post("/api/v1/datasets", json={"name": "Private Ledger"}, headers=h_a).json()
    ds_id = ds["id"]
    client.post(
        f"/api/v1/datasets/{ds_id}/upload",
        files={"file": ("p.csv", b"acct,bal\n1,100\n2,200\n", "text/csv")},
        headers=h_a,
    )

    # Cross-tenant BOLA checks return 404
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=h_b).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/preview", headers=h_b).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/profile", headers=h_b).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/download-link", headers=h_b).status_code == 404
    assert (
        client.post(f"/api/v1/datasets/{ds_id}/validate", json={}, headers=h_b).status_code == 404
    )
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=h_b).status_code == 404
    assert (
        client.post(
            f"/api/v1/intelligence/datasets/{ds_id}/anomalies", json={}, headers=h_b
        ).status_code
        == 404
    )

    # SQL injection payloads in search endpoints must return 200 with zero cross-tenant leakage
    sqli = "' OR 1=1; DROP TABLE datasets; --"
    res1 = client.get("/api/v1/datasets", params={"search": sqli}, headers=h_b)
    assert res1.status_code == 200
    assert res1.json()["total"] == 0
    res2 = client.get("/api/v1/catalog/search", params={"q": sqli}, headers=h_b)
    assert res2.status_code == 200
    assert res2.json()["total"] == 0


@pytest.mark.security
def test_expired_and_wrong_type_download_tokens_rejected(
    client: TestClient, test_settings: Settings
) -> None:
    reg = register_user(client, email="tok-sec@acme-corp.io", organization_name="Tok Org")
    headers = auth_headers(reg["access_token"])
    ds = client.post("/api/v1/datasets", json={"name": "Vault"}, headers=headers).json()
    ver = client.post(
        f"/api/v1/datasets/{ds['id']}/upload",
        files={"file": ("v.csv", b"a\n1\n", "text/csv")},
        headers=headers,
    ).json()

    # Access token cannot be used as download token
    wrong = client.get(f"/api/v1/datasets/{ds['id']}/download?token={reg['access_token']}")
    assert wrong.status_code == 401

    # Expired download token rejected
    expired = create_jwt_token(
        reg["user"]["id"],
        token_type="download",
        expires_delta=timedelta(seconds=-10),
        extra_claims={
            "dataset_id": ds["id"],
            "version_id": ver["id"],
            "org_id": reg["organization_id"],
        },
        settings=test_settings,
    )
    assert client.get(f"/api/v1/datasets/{ds['id']}/download?token={expired}").status_code == 401

    # Valid download token scoped to another dataset_id rejected
    other = client.post("/api/v1/datasets", json={"name": "Other"}, headers=headers).json()
    link = client.get(f"/api/v1/datasets/{ds['id']}/download-link", headers=headers).json()
    dl_token = link["download_url"].split("token=")[-1]
    assert (
        client.get(f"/api/v1/datasets/{other['id']}/download?token={dl_token}").status_code == 401
    )


@pytest.mark.security
def test_data_viewer_rbac_and_security_headers(client: TestClient) -> None:
    reg = register_user(client, email="rbac-admin@acme-corp.io", organization_name="RBAC Org")
    admin_h = auth_headers(reg["access_token"])

    # Security headers present on responses
    health = client.get("/health")
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in health.headers

    # Invite viewer and verify password login isn't needed — generate password via reset/register?
    # Better: register second user directly then invite as viewer with X-Organization-ID.
    viewer = register_user(client, email="viewer-sec@acme-corp.io", organization_name="Viewer Home")
    inv = client.post(
        "/api/v1/admin/users/invite",
        json={"email": "viewer-sec@acme-corp.io", "role": "data_viewer"},
        headers=admin_h,
    )
    assert inv.status_code == 201
    viewer_h = auth_headers(viewer["access_token"], org_id=reg["organization_id"])

    assert client.get("/api/v1/datasets", headers=viewer_h).status_code == 200
    assert (
        client.post("/api/v1/datasets", json={"name": "Blocked"}, headers=viewer_h).status_code
        == 403
    )
    assert client.get("/api/v1/admin/users", headers=viewer_h).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", headers=viewer_h).status_code == 403
    assert (
        client.post("/api/v1/pipelines", json={"name": "Bad"}, headers=viewer_h).status_code == 403
    )


@pytest.mark.security
def test_rate_limit_enforced_with_429_headers(tmp_path: Path) -> None:
    settings = Settings(
        app_env="development",
        secret_key="rate-limit-test-secret-key-thirty-two-bytes-ok",
        encryption_key="rate-limit-encryption-key-32byte",
        database_url=f"sqlite:///{tmp_path / 'rl.db'}",
        storage_backend="local",
        local_storage_path=str(tmp_path / "storage"),
        redis_url="redis://127.0.0.1:1/0",  # forces deterministic in-memory fallback
        auth_rate_limit_per_minute=2,
        rate_limit_requests_per_minute=10,
    )
    get_cache(settings).delete("rl:auth:testclient")
    engine = create_db_engine(settings)
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    app = create_app(settings)

    def _override_db():  # type: ignore[no-untyped-def]
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as tc:
        r1 = tc.post("/api/v1/auth/login", json={"email": "nobody@acme-corp.io", "password": "x"})
        r2 = tc.post("/api/v1/auth/login", json={"email": "nobody@acme-corp.io", "password": "x"})
        r3 = tc.post("/api/v1/auth/login", json={"email": "nobody@acme-corp.io", "password": "x"})
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 429
        assert r3.headers["retry-after"] == "60"
        assert r3.headers["x-ratelimit-limit"] == "2"
    engine.dispose()
