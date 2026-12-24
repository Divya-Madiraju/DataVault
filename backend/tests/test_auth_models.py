"""Unit tests for auth session, refresh token, MFA, and one-time token models."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import Base, utcnow
from app.db.session import create_db_engine
from app.models import MfaMethod, OneTimeToken, RefreshToken, User, UserSession


@pytest.mark.unit
def test_auth_token_and_mfa_models() -> None:
    engine = create_db_engine(Settings(database_url="sqlite:///:memory:"))
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        user = User(email="bob@acme.test", full_name="Bob", password_hash="hashed")
        db.add(user)
        db.flush()

        now = utcnow()
        session = UserSession(
            user_id=user.id,
            ip_address="127.0.0.1",
            user_agent="pytest",
            expires_at=now + timedelta(days=7),
            last_active_at=now,
        )
        db.add(session)
        db.flush()
        assert session.is_revoked is False

        rt = RefreshToken(
            user_id=user.id,
            session_id=session.id,
            family_id=uuid.uuid4(),
            token_hash="sha256-hash-1",
            expires_at=now + timedelta(days=7),
        )
        mfa = MfaMethod(
            user_id=user.id,
            secret_encrypted="fernet-blob",
            recovery_code_hashes=["h1", "h2"],
        )
        ott = OneTimeToken(
            user_id=user.id,
            purpose="password_reset",
            token_hash="ott-hash-1",
            expires_at=now + timedelta(hours=1),
        )
        db.add_all([rt, mfa, ott])
        db.commit()

        assert rt.used_at is None
        assert len(mfa.recovery_code_hashes) == 2
        assert ott.consumed_at is None

    engine.dispose()
