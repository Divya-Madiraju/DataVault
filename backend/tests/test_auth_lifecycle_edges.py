"""Tests for email verification, password reset/change, MFA disable, and org switching."""

import uuid
from datetime import timedelta

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import generate_opaque_token, hash_token
from app.db.base import utcnow
from app.services.auth import AuthService
from tests.conftest import auth_headers, register_user


def test_email_verify_password_reset_and_change_password_revoke_sessions(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    reg = register_user(client, email="life@acme.io")
    hdrs = auth_headers(reg["access_token"])
    me = client.get("/api/v1/auth/me", headers=hdrs).json()
    assert me["user"]["is_email_verified"] is False
    user_id = uuid.UUID(me["user"]["id"])

    # Issue and consume one-time email verification token; replay must fail
    raw_verify = generate_opaque_token(32)
    AuthService(db_session, test_settings).tokens.create_one_time_token(
        user_id=user_id,
        purpose="email_verify",
        token_hash=hash_token(raw_verify),
        expires_at=utcnow() + timedelta(hours=1),
    )
    db_session.commit()

    v_ok = client.post("/api/v1/auth/verify-email", json={"token": raw_verify})
    assert v_ok.status_code == 200
    assert client.get("/api/v1/auth/me", headers=hdrs).json()["user"]["is_email_verified"] is True
    assert client.post("/api/v1/auth/verify-email", json={"token": raw_verify}).status_code == 400

    # Password reset issues opaque token, resets password, revokes prior refresh, rejects replay
    raw_reset = AuthService(db_session, test_settings).request_password_reset("life@acme.io")
    assert raw_reset is not None
    r_ok = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_reset, "new_password": "NewSecure!Password2026"},
    )
    assert r_ok.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": raw_reset, "new_password": "Another!Password2026"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": reg["refresh_token"]}
        ).status_code
        == 401
    )

    # Log in with new password then change password
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "life@acme.io", "password": "NewSecure!Password2026"},
    )
    assert login2.status_code == 200
    hdrs2 = auth_headers(login2.json()["access_token"])

    chg = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "NewSecure!Password2026",
            "new_password": "FinalSecure!Password2026",
        },
        headers=hdrs2,
    )
    assert chg.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "life@acme.io", "password": "FinalSecure!Password2026"},
        ).status_code
        == 200
    )


def test_mfa_disable_and_multi_organization_context_switching(client: TestClient) -> None:
    reg = register_user(client, email="switch@acme.io", organization_name="Primary Org")
    hdrs = auth_headers(reg["access_token"])

    enroll = client.post("/api/v1/auth/mfa/enroll", headers=hdrs).json()
    secret = enroll["secret"]
    totp_now = pyotp.TOTP(secret).now()
    assert (
        client.post("/api/v1/auth/mfa/confirm", json={"code": totp_now}, headers=hdrs).status_code
        == 200
    )

    # Wrong code / wrong password rejected cleanly
    assert (
        client.post(
            "/api/v1/auth/mfa/disable",
            json={"password": "SecurePass!2026", "code": "000000"},
            headers=hdrs,
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/mfa/disable",
            json={"password": "WrongPassword!9", "code": pyotp.TOTP(secret).now()},
            headers=hdrs,
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/mfa/disable",
            json={"password": "SecurePass!2026", "code": pyotp.TOTP(secret).now()},
            headers=hdrs,
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me", headers=hdrs).json()["user"]["mfa_enabled"] is False

    # Create second org and switch active tenant via X-Organization-ID
    org2 = client.post("/api/v1/organizations", json={"name": "Secondary Org"}, headers=hdrs)
    assert org2.status_code == 201
    org2_id = org2.json()["id"]

    switched = client.get("/api/v1/auth/me", headers=auth_headers(reg["access_token"], org2_id))
    assert switched.status_code == 200
    assert switched.json()["organization"]["id"] == org2_id
    assert len(switched.json()["organizations"]) == 2

    # Unrelated organization UUID returns 403 Forbidden
    forbidden = client.get(
        "/api/v1/auth/me", headers=auth_headers(reg["access_token"], str(uuid.uuid4()))
    )
    assert forbidden.status_code == 403
