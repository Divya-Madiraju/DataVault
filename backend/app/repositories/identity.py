"""Repositories for users, organizations, memberships, sessions, and tokens."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.db.base import utcnow
from app.models.auth import MfaMethod, OneTimeToken, RefreshToken, UserSession
from app.models.identity import Membership, Organization, Role, User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.scalar(
            select(User).where(User.id == user_id, User.deleted_at.is_(None))
        )

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(
            select(User).where(
                func.lower(User.email) == email.strip().lower(),
                User.deleted_at.is_(None),
            )
        )

    def create(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        is_superadmin: bool = False,
        is_email_verified: bool = False,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            is_superadmin=is_superadmin,
            is_email_verified=is_email_verified,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def list_by_org(
        self, organization_id: uuid.UUID, *, offset: int = 0, limit: int = 50
    ) -> tuple[list[tuple[User, Membership, Role]], int]:
        base = (
            select(User, Membership, Role)
            .join(Membership, Membership.user_id == User.id)
            .join(Role, Role.id == Membership.role_id)
            .where(
                Membership.organization_id == organization_id,
                User.deleted_at.is_(None),
            )
        )
        total = int(
            self.db.scalar(
                select(func.count(Membership.id))
                .join(User, User.id == Membership.user_id)
                .where(
                    Membership.organization_id == organization_id,
                    User.deleted_at.is_(None),
                )
            )
            or 0
        )
        rows = self.db.execute(
            base.order_by(User.created_at.desc()).offset(offset).limit(limit)
        ).all()
        return [(r[0], r[1], r[2]) for r in rows], total


class OrganizationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, org_id: uuid.UUID) -> Organization | None:
        return self.db.scalar(
            select(Organization).where(
                Organization.id == org_id, Organization.deleted_at.is_(None)
            )
        )

    def get_by_slug(self, slug: str) -> Organization | None:
        return self.db.scalar(
            select(Organization).where(
                Organization.slug == slug.strip().lower(),
                Organization.deleted_at.is_(None),
            )
        )

    def create(
        self,
        *,
        name: str,
        slug: str,
        description: str | None = None,
        storage_quota_bytes: int = 10_737_418_240,
    ) -> Organization:
        org = Organization(
            name=name.strip(),
            slug=slug.strip().lower(),
            description=description,
            storage_quota_bytes=storage_quota_bytes,
        )
        self.db.add(org)
        self.db.flush()
        return org

    def list_for_user(self, user_id: uuid.UUID) -> list[tuple[Organization, Membership, Role]]:
        rows = self.db.execute(
            select(Organization, Membership, Role)
            .join(Membership, Membership.organization_id == Organization.id)
            .join(Role, Role.id == Membership.role_id)
            .where(
                Membership.user_id == user_id,
                Membership.is_active.is_(True),
                Organization.deleted_at.is_(None),
            )
            .order_by(Organization.name.asc())
        ).all()
        return [(r[0], r[1], r[2]) for r in rows]


class MembershipRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: uuid.UUID, organization_id: uuid.UUID) -> Membership | None:
        return self.db.scalar(
            select(Membership)
            .options(joinedload(Membership.role))
            .where(
                Membership.user_id == user_id,
                Membership.organization_id == organization_id,
            )
        )

    def create(
        self, user_id: uuid.UUID, organization_id: uuid.UUID, role_id: uuid.UUID
    ) -> Membership:
        membership = Membership(
            user_id=user_id,
            organization_id=organization_id,
            role_id=role_id,
            is_active=True,
        )
        self.db.add(membership)
        self.db.flush()
        return membership


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        user_id: uuid.UUID,
        expires_at: datetime,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> UserSession:
        now = utcnow()
        session = UserSession(
            user_id=user_id,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:500] or None,
            expires_at=expires_at,
            last_active_at=now,
        )
        self.db.add(session)
        self.db.flush()
        return session

    def get_by_id(self, session_id: uuid.UUID, user_id: uuid.UUID) -> UserSession | None:
        return self.db.scalar(
            select(UserSession).where(
                UserSession.id == session_id, UserSession.user_id == user_id
            )
        )

    def list_active(self, user_id: uuid.UUID) -> list[UserSession]:
        now = utcnow()
        return list(
            self.db.scalars(
                select(UserSession)
                .where(
                    UserSession.user_id == user_id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                )
                .order_by(UserSession.last_active_at.desc())
            ).all()
        )

    def revoke_session(self, session_id: uuid.UUID) -> None:
        now = utcnow()
        self.db.execute(
            update(UserSession)
            .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.session_id == session_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        now = utcnow()
        self.db.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )


class TokenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_refresh_token(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        family_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        rt = RefreshToken(
            user_id=user_id,
            session_id=session_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(rt)
        self.db.flush()
        return rt

    def get_refresh_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    def revoke_family(self, family_id: uuid.UUID) -> None:
        now = utcnow()
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def get_mfa_method(self, user_id: uuid.UUID) -> MfaMethod | None:
        return self.db.scalar(select(MfaMethod).where(MfaMethod.user_id == user_id))

    def create_one_time_token(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> OneTimeToken:
        ott = OneTimeToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(ott)
        self.db.flush()
        return ott

    def get_valid_one_time_token(self, token_hash: str, purpose: str) -> OneTimeToken | None:
        now = utcnow()
        return self.db.scalar(
            select(OneTimeToken).where(
                OneTimeToken.token_hash == token_hash,
                OneTimeToken.purpose == purpose,
                OneTimeToken.consumed_at.is_(None),
                OneTimeToken.expires_at > now,
            )
        )
