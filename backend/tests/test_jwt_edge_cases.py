"""Unit and API tests for JWT signature, expiry, claim tampering, and token-type confusion."""

import base64
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    decrypt_secret,
    encrypt_secret,
)
from tests.conftest import register_user


def _make_settings(secret: str = "test-secret-key-thirty-two-bytes-123456") -> Settings:
    return Settings(app_env="test", secret_key=secret, encryption_key=secret)


@pytest.mark.security
def test_jwt_tampering_wrong_secret_expiry_and_missing_subject_rejected() -> None:
    cfg = _make_settings()
    other_cfg = _make_settings("different-secret-key-thirty-two-bytes-99")
    uid = uuid.uuid4()

    valid = create_jwt_token(uid, token_type="access", extra_claims={"org": "o1"}, settings=cfg)
    decoded = decode_jwt_token(valid, expected_type="access", settings=cfg)
    assert decoded["sub"] == str(uid)
    assert decoded["org"] == "o1"

    # Malformed token string fails
    with pytest.raises(AuthenticationError, match="Invalid or expired"):
        decode_jwt_token("not.a.valid.jwt", settings=cfg)

    # Different signing key fails
    with pytest.raises(AuthenticationError, match="Invalid or expired"):
        decode_jwt_token(valid, settings=other_cfg)

    # Tampered payload fails HMAC verification
    header, payload_b64, sig = valid.split(".")
    tampered_payload = (
        base64.urlsafe_b64encode(b'{"sub":"00000000-0000-0000-0000-000000000001","type":"access"}')
        .decode("ascii")
        .rstrip("=")
    )
    with pytest.raises(AuthenticationError, match="Invalid or expired"):
        decode_jwt_token(f"{header}.{tampered_payload}.{sig}", settings=cfg)

    # Expired token rejected
    expired = create_jwt_token(
        uid, token_type="access", expires_delta=timedelta(seconds=-10), settings=cfg
    )
    with pytest.raises(AuthenticationError, match="Invalid or expired"):
        decode_jwt_token(expired, settings=cfg)

    # Wrong token type rejected
    refresh = create_jwt_token(uid, token_type="refresh", settings=cfg)
    with pytest.raises(AuthenticationError, match="Unexpected token type"):
        decode_jwt_token(refresh, expected_type="access", settings=cfg)

    # Empty subject claim rejected
    blank_sub = create_jwt_token("", token_type="access", settings=cfg)
    with pytest.raises(AuthenticationError, match="missing subject"):
        decode_jwt_token(blank_sub, settings=cfg)

    # Fernet tampering rejected cleanly
    ct = encrypt_secret("JBSWY3DPEHPK3PXP", settings=cfg)
    assert decrypt_secret(ct, settings=cfg) == "JBSWY3DPEHPK3PXP"
    with pytest.raises(AuthenticationError, match="Failed to decrypt"):
        decrypt_secret(ct[:-4] + "XXXX", settings=cfg)


@pytest.mark.security
def test_api_rejects_refresh_or_mfa_token_used_as_bearer(
    client: TestClient, test_settings: Settings
) -> None:
    reg = register_user(client, email="jwt-confuse@acme-corp.io")
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['access_token']}"},
    )
    assert me.status_code == 200
    uid = me.json()["user"]["id"]

    # Refresh token sent as Bearer access token fails with 401
    bad_refresh = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['refresh_token']}"},
    )
    assert bad_refresh.status_code == 401

    # MFA challenge token minted with test_settings cannot act as access Bearer
    mfa_challenge = create_jwt_token(
        uid,
        token_type="mfa_challenge",
        expires_delta=timedelta(minutes=5),
        settings=test_settings,
    )
    bad_mfa = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {mfa_challenge}"},
    )
    assert bad_mfa.status_code == 401
