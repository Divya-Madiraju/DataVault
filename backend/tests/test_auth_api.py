"""Integration and security tests for auth, MFA, lockout, RBAC, and tenant isolation."""

import pyotp
import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_register_me_refresh_rotation_and_reuse_revocation(client: TestClient) -> None:
    reg = register_user(client)
    access = reg["access_token"]
    refresh_1 = reg["refresh_token"]
    assert access and refresh_1
    assert reg["role"] == "org_admin"

    me = client.get("/api/v1/auth/me", headers=auth_headers(access))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "admin@acme-corp.io"
    assert "dataset:create" in me.json()["permissions"]

    # Rotate refresh token
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rot.status_code == 200
    refresh_2 = rot.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Reusing refresh_1 must trigger family revocation
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse.status_code == 401
    assert "reuse" in reuse.json()["error"]["message"].lower()

    # refresh_2 from same family must now also be revoked
    after_revoke = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert after_revoke.status_code == 401


@pytest.mark.security
def test_account_lockout_after_repeated_failures(client: TestClient) -> None:
    register_user(client, email="lock@acme-corp.io")
    for _ in range(3):
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": "lock@acme-corp.io", "password": "WrongPassword!9"},
        )
        assert bad.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "lock@acme-corp.io", "password": "SecurePass!2026"},
    )
    assert locked.status_code == 401
    assert "locked" in locked.json()["error"]["message"].lower()


@pytest.mark.integration
def test_mfa_enroll_confirm_challenge_and_recovery_code(client: TestClient) -> None:
    reg = register_user(client, email="mfa@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    enroll = client.post("/api/v1/auth/mfa/enroll", headers=headers)
    assert enroll.status_code == 200
    secret = enroll.json()["secret"]
    recovery_code = enroll.json()["recovery_codes"][0]

    code = pyotp.TOTP(secret).now()
    confirm = client.post("/api/v1/auth/mfa/confirm", json={"code": code}, headers=headers)
    assert confirm.status_code == 200

    # Login now requires MFA challenge
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "mfa@acme-corp.io", "password": "SecurePass!2026"},
    )
    assert login.status_code == 200
    assert login.json()["mfa_required"] is True
    challenge = login.json()["challenge_token"]

    # Wrong MFA code rejected
    bad_mfa = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge, "code": "000000"},
    )
    assert bad_mfa.status_code == 401

    # Single-use recovery code succeeds once
    ok = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge, "code": recovery_code},
    )
    assert ok.status_code == 200
    assert ok.json()["access_token"]

    # Same recovery code cannot be reused
    reused = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge, "code": recovery_code},
    )
    assert reused.status_code == 401


@pytest.mark.security
def test_cross_tenant_isolation_and_rbac_enforcement(client: TestClient) -> None:
    org_a = register_user(client, email="a@orga-dv.io", organization_name="Org A")
    org_b = register_user(client, email="b@orgb-dv.io", organization_name="Org B")

    # Org A admin cannot spoof X-Organization-ID of Org B
    spoof = client.get(
        "/api/v1/admin/users",
        headers=auth_headers(org_a["access_token"], org_id=org_b["organization_id"]),
    )
    assert spoof.status_code == 403

    # Org A admin invites a viewer and verifies viewer cannot call admin endpoints
    invite = client.post(
        "/api/v1/admin/users/invite",
        json={"email": "viewer@orga-dv.io", "role": "data_viewer", "full_name": "Viewer"},
        headers=auth_headers(org_a["access_token"]),
    )
    assert invite.status_code == 201
    viewer_id = invite.json()["id"]

    # Org A admin cannot grant super_admin
    escalate = client.patch(
        f"/api/v1/admin/users/{viewer_id}/roles",
        json={"role": "super_admin"},
        headers=auth_headers(org_a["access_token"]),
    )
    assert escalate.status_code == 403

    # Org B admin cannot modify Org A user's role
    cross_mod = client.patch(
        f"/api/v1/admin/users/{viewer_id}/roles",
        json={"role": "data_analyst"},
        headers=auth_headers(org_b["access_token"]),
    )
    assert cross_mod.status_code == 404


@pytest.mark.integration
def test_profile_organizations_sessions_and_logout(client: TestClient) -> None:
    reg = register_user(client, email="sess@acme-corp.io")
    headers = auth_headers(reg["access_token"])

    upd = client.patch("/api/v1/users/me", json={"full_name": "Updated Admin"}, headers=headers)
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated Admin"

    new_org = client.post(
        "/api/v1/organizations",
        json={"name": "Second Workspace", "description": "Sandbox"},
        headers=headers,
    )
    assert new_org.status_code == 201

    orgs = client.get("/api/v1/organizations", headers=headers)
    assert len(orgs.json()) == 2

    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert len(sessions.json()) == 1

    out = client.post("/api/v1/auth/logout", json={}, headers=headers)
    assert out.status_code == 200
    assert len(client.get("/api/v1/auth/sessions", headers=headers).json()) == 0
