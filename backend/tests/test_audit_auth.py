"""Integration tests verifying auth flows emit redacted AuditEvent entries."""

import pyotp
import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


@pytest.mark.integration
def test_auth_lifecycle_emits_audit_events(client: TestClient) -> None:
    reg = register_user(client, email="audit-auth@acme-corp.io", organization_name="Audit Corp")
    token = reg["access_token"]
    refresh = reg["refresh_token"]

    # Failed login attempt
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "audit-auth@acme-corp.io", "password": "WrongPassword!99"},
    )
    assert bad.status_code == 401

    # Valid login
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "audit-auth@acme-corp.io", "password": "SecurePass!2026"},
    )
    assert ok.status_code == 200

    # Enroll & confirm MFA
    enroll = client.post("/api/v1/auth/mfa/enroll", headers=auth_headers(token))
    assert enroll.status_code == 200
    secret = enroll.json()["secret"]
    confirm = client.post(
        "/api/v1/auth/mfa/confirm",
        headers=auth_headers(token),
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert confirm.status_code == 200

    # Refresh once and reuse old token to trigger reuse detection audit log
    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert rot.status_code == 200
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reused.status_code == 401

    # Re-login with MFA challenge & inspect audit trail
    chal = client.post(
        "/api/v1/auth/login",
        json={"email": "audit-auth@acme-corp.io", "password": "SecurePass!2026"},
    )
    assert chal.json()["mfa_required"] is True
    mfa_ok = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": chal.json()["challenge_token"], "code": pyotp.TOTP(secret).now()},
    )
    assert mfa_ok.status_code == 200
    fresh = mfa_ok.json()["access_token"]

    logs_res = client.get("/api/v1/admin/audit-logs?page_size=100", headers=auth_headers(fresh))
    assert logs_res.status_code == 200
    actions = {item["action"] for item in logs_res.json()["items"]}
    assert {
        "auth.register",
        "auth.login_failed",
        "auth.login",
        "auth.mfa_enabled",
        "auth.refresh_reuse_detected",
        "auth.mfa_challenge_issued",
        "auth.mfa_verified",
    }.issubset(actions)

    # Confirm no sensitive secrets leaked in details
    raw = str(logs_res.json()["items"])
    assert "SecurePass!2026" not in raw
    assert secret not in raw
    assert refresh not in raw
