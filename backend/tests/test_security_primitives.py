"""Unit tests for password hashing, JWT, Fernet crypto, TOTP MFA, and recovery codes."""

import uuid
from datetime import timedelta

import pyotp
import pytest

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, BadRequestError
from app.core.security import (
    build_totp_uri,
    create_jwt_token,
    create_signed_download_token,
    decode_jwt_token,
    decrypt_secret,
    encrypt_secret,
    generate_opaque_token,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
    verify_totp_code,
)

_TEST_SETTINGS = Settings(
    app_env="test",
    secret_key="test-secret-key-at-least-thirty-two-chars-long",
    encryption_key="test-encryption-key-material-for-fernet",
)


@pytest.mark.unit
def test_argon2id_password_hashing_and_verification() -> None:
    pw = "StrongPass!2026"
    digest = hash_password(pw)
    assert digest.startswith("$argon2id$")
    assert verify_password(pw, digest) is True
    assert verify_password("WrongPass!2026", digest) is False


@pytest.mark.unit
def test_password_strength_policy() -> None:
    validate_password_strength("StrongPass!2026")
    with pytest.raises(BadRequestError):
        validate_password_strength("short!1A")
    with pytest.raises(BadRequestError):
        validate_password_strength("alllowercase123!")
    with pytest.raises(BadRequestError):
        validate_password_strength("NoDigitsAllowed!")
    with pytest.raises(BadRequestError):
        validate_password_strength("NoSpecialChars123")


@pytest.mark.unit
def test_jwt_create_decode_and_type_enforcement() -> None:
    uid = uuid.uuid4()
    token = create_jwt_token(uid, token_type="access", settings=_TEST_SETTINGS)
    claims = decode_jwt_token(token, expected_type="access", settings=_TEST_SETTINGS)
    assert claims["sub"] == str(uid)

    with pytest.raises(AuthenticationError, match="Unexpected token type"):
        decode_jwt_token(token, expected_type="mfa_challenge", settings=_TEST_SETTINGS)

    expired = create_jwt_token(
        uid, expires_delta=timedelta(seconds=-5), settings=_TEST_SETTINGS
    )
    with pytest.raises(AuthenticationError, match="Invalid or expired"):
        decode_jwt_token(expired, settings=_TEST_SETTINGS)


@pytest.mark.unit
def test_fernet_encryption_roundtrip_and_tamper_detection() -> None:
    secret = generate_totp_secret()
    enc = encrypt_secret(secret, _TEST_SETTINGS)
    assert enc != secret
    assert decrypt_secret(enc, _TEST_SETTINGS) == secret
    with pytest.raises(AuthenticationError):
        decrypt_secret(enc + "tamper", _TEST_SETTINGS)


@pytest.mark.unit
def test_totp_verification_and_recovery_codes() -> None:
    secret = generate_totp_secret()
    uri = build_totp_uri(secret, "user@datavault.test", issuer="DataVault")
    assert uri.startswith("otpauth://totp/")
    current_code = pyotp.TOTP(secret).now()
    assert verify_totp_code(secret, current_code) is True
    assert verify_totp_code(secret, "abcdef") is False

    plain, hashed = generate_recovery_codes(8)
    assert len(plain) == 8
    assert len(hashed) == 8
    assert hash_token(plain[0]) == hashed[0]
    assert len(generate_opaque_token()) >= 40


@pytest.mark.unit
def test_signed_download_token_contains_scope_claims() -> None:
    ds_id, ver_id, org_id, usr_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    tok = create_signed_download_token(
        ds_id, ver_id, org_id, usr_id, expires_seconds=60, settings=_TEST_SETTINGS
    )
    claims = decode_jwt_token(tok, expected_type="download", settings=_TEST_SETTINGS)
    assert claims["dataset_id"] == str(ds_id)
    assert claims["version_id"] == str(ver_id)
    assert claims["org_id"] == str(org_id)
