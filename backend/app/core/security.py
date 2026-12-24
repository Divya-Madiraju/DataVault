"""Cryptographic, password hashing, JWT, Fernet, and TOTP MFA primitives."""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, BadRequestError

JWT_ALGORITHM = "HS256"

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return bool(_password_hasher.verify(password_hash, password))
    except (VerifyMismatchError, ValueError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if an Argon2id hash should be upgraded to current parameters."""
    try:
        return bool(_password_hasher.check_needs_rehash(password_hash))
    except Exception:
        return False


def validate_password_strength(password: str) -> None:
    """Enforce baseline enterprise password complexity rules."""
    if len(password) < 12:
        raise BadRequestError("Password must be at least 12 characters long.")
    if not any(c.isupper() for c in password):
        raise BadRequestError("Password must include at least one uppercase letter.")
    if not any(c.islower() for c in password):
        raise BadRequestError("Password must include at least one lowercase letter.")
    if not any(c.isdigit() for c in password):
        raise BadRequestError("Password must include at least one digit.")
    if not any(not c.isalnum() for c in password):
        raise BadRequestError("Password must include at least one special character.")


def generate_opaque_token(nbytes: int = 48) -> str:
    """Generate a URL-safe cryptographically secure opaque token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Return deterministic SHA-256 hex digest for storing opaque tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    """Compare two strings using constant-time comparison."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def create_jwt_token(
    subject: str | uuid.UUID,
    *,
    token_type: str = "access",
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> str:
    """Issue a signed JWT with subject, type, jti, iat, and exp claims."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    if expires_delta is None:
        expires_delta = timedelta(minutes=cfg.access_token_expire_minutes)

    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)

    encoded: str = jwt.encode(payload, cfg.secret_key, algorithm=JWT_ALGORITHM)
    return encoded


def decode_jwt_token(
    token: str,
    *,
    expected_type: str | None = "access",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Decode and validate a signed JWT token."""
    cfg = settings or get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token, cfg.secret_key, algorithms=[JWT_ALGORITHM]
        )
    except JWTError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise AuthenticationError("Unexpected token type.")
    if not payload.get("sub"):
        raise AuthenticationError("Token missing subject claim.")
    return payload


def _get_fernet(settings: Settings | None = None) -> Fernet:
    cfg = settings or get_settings()
    if cfg.encryption_key:
        try:
            return Fernet(cfg.encryption_key.encode("utf-8"))
        except Exception:
            derived = hashlib.sha256(cfg.encryption_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(derived))
    derived = hashlib.sha256(cfg.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(plaintext: str, settings: Settings | None = None) -> str:
    """Encrypt sensitive application data (e.g., TOTP secrets) using Fernet."""
    return _get_fernet(settings).encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, settings: Settings | None = None) -> str:
    """Decrypt a Fernet-encrypted secret string."""
    try:
        return _get_fernet(settings).decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise AuthenticationError("Failed to decrypt protected secret.") from exc


def generate_totp_secret() -> str:
    """Generate a base32-encoded TOTP secret compatible with authenticator apps."""
    return pyotp.random_base32()


def build_totp_uri(secret: str, account_email: str, issuer: str | None = None) -> str:
    """Build an otpauth:// provisioning URI for authenticator enrollment."""
    cfg = get_settings()
    return pyotp.TOTP(secret).provisioning_uri(
        name=account_email, issuer_name=issuer or cfg.mfa_issuer_name
    )


def verify_totp_code(secret: str, code: str, valid_window: int = 1) -> bool:
    """Verify a 6-digit TOTP code with minimal clock-skew tolerance."""
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(cleaned, valid_window=valid_window))


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Return (plaintext_codes, hashed_codes) for single-use MFA recovery."""
    plaintext: list[str] = []
    hashed: list[str] = []
    for _ in range(count):
        raw = secrets.token_hex(5).upper()
        formatted = f"{raw[:5]}-{raw[5:]}"
        plaintext.append(formatted)
        hashed.append(hash_token(formatted))
    return plaintext, hashed


def create_signed_download_token(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    expires_seconds: int | None = None,
    settings: Settings | None = None,
) -> str:
    """Generate a short-lived signed JWT scoped to downloading one dataset version."""
    cfg = settings or get_settings()
    ttl = expires_seconds if expires_seconds is not None else cfg.signed_url_expire_seconds
    return create_jwt_token(
        user_id,
        token_type="download",
        expires_delta=timedelta(seconds=ttl),
        extra_claims={
            "dataset_id": str(dataset_id),
            "version_id": str(version_id),
            "org_id": str(organization_id),
        },
        settings=cfg,
    )
