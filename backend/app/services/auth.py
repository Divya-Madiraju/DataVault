"""Authentication, refresh-token rotation, lockout, MFA, and account lifecycle service."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from app.core.rbac import RoleName
from app.core.security import (
    build_totp_uri,
    create_jwt_token,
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
from app.db.base import utcnow
from app.models.auth import MfaMethod
from app.models.identity import Organization, User
from app.repositories.identity import (
    MembershipRepository,
    OrganizationRepository,
    SessionRepository,
    TokenRepository,
    UserRepository,
)
from app.schemas.auth import (
    MfaEnrollResponse,
    TokenPairResponse,
    UserResponse,
)
from app.services.audit import record_audit_event
from app.services.rbac_seed import get_role_by_name, get_role_permission_codes, seed_rbac


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:80] or "org"


class AuthService:
    """Orchestrates authentication, sessions, refresh rotation, and MFA flows."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.users = UserRepository(db)
        self.orgs = OrganizationRepository(db)
        self.memberships = MembershipRepository(db)
        self.sessions = SessionRepository(db)
        self.tokens = TokenRepository(db)

    def _issue_session_tokens(
        self,
        user: User,
        *,
        organization_id: uuid.UUID | None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        now = utcnow()
        refresh_expires = now + timedelta(days=self.settings.refresh_token_expire_days)
        session = self.sessions.create(
            user_id=user.id,
            expires_at=refresh_expires,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raw_refresh = generate_opaque_token(48)
        family_id = uuid.uuid4()
        self.tokens.create_refresh_token(
            user_id=user.id,
            session_id=session.id,
            family_id=family_id,
            token_hash=hash_token(raw_refresh),
            expires_at=refresh_expires,
        )
        role_name, perms = self._resolve_org_role_perms(user.id, organization_id)
        access_token = create_jwt_token(
            user.id,
            token_type="access",
            expires_delta=timedelta(minutes=self.settings.access_token_expire_minutes),
            extra_claims={
                "sid": str(session.id),
                "org_id": str(organization_id) if organization_id else None,
                "role": role_name,
            },
            settings=self.settings,
        )
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=self.settings.access_token_expire_minutes * 60,
            mfa_required=False,
            user=UserResponse.model_validate(user),
            organization_id=organization_id,
            role=role_name,
            permissions=sorted(perms),
        )

    def _resolve_org_role_perms(
        self, user_id: uuid.UUID, organization_id: uuid.UUID | None
    ) -> tuple[str | None, set[str]]:
        if organization_id is None:
            return None, set()
        membership = self.memberships.get(user_id, organization_id)
        if membership is None or not membership.is_active:
            return None, set()
        role_name = membership.role.name
        return role_name, get_role_permission_codes(self.db, membership.role_id)

    def _primary_org_id(self, user_id: uuid.UUID) -> uuid.UUID | None:
        orgs = self.orgs.list_for_user(user_id)
        return orgs[0][0].id if orgs else None

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        organization_name: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[TokenPairResponse, str]:
        """Register a new user and organization, returning (tokens, email_verify_token)."""
        validate_password_strength(password)
        if self.users.get_by_email(email) is not None:
            raise ConflictError("An account with this email already exists.")

        seed_rbac(self.db)
        org_admin_role = get_role_by_name(self.db, RoleName.ORG_ADMIN.value)
        if org_admin_role is None:
            raise RuntimeError("RBAC seed failed to create org_admin role.")

        base_slug = _slugify(organization_name)
        slug = base_slug
        if self.orgs.get_by_slug(slug) is not None:
            slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

        org: Organization = self.orgs.create(
            name=organization_name,
            slug=slug,
            storage_quota_bytes=self.settings.default_org_quota_bytes,
        )
        user = self.users.create(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
        )
        self.memberships.create(user.id, org.id, org_admin_role.id)

        verify_raw = generate_opaque_token(32)
        self.tokens.create_one_time_token(
            user_id=user.id,
            purpose="email_verify",
            token_hash=hash_token(verify_raw),
            expires_at=utcnow() + timedelta(hours=24),
        )
        pair = self._issue_session_tokens(
            user,
            organization_id=org.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        record_audit_event(
            self.db,
            organization_id=org.id,
            actor_id=user.id,
            actor_email=user.email,
            action="auth.register",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            details={"organization_slug": org.slug},
            commit=False,
        )
        self.db.commit()
        return pair, verify_raw

    def login(
        self,
        *,
        email: str,
        password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        """Authenticate credentials with lockout enforcement and optional MFA challenge."""
        now = utcnow()
        user = self.users.get_by_email(email)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid email or password.")

        org_id = self._primary_org_id(user.id)
        locked_until = _as_utc(user.locked_until)
        if locked_until is not None and locked_until > now:
            record_audit_event(
                self.db,
                organization_id=org_id,
                actor_id=user.id,
                actor_email=user.email,
                action="auth.login_blocked_locked",
                resource_type="user",
                resource_id=str(user.id),
                outcome="denied",
                ip_address=ip_address,
            )
            raise AuthenticationError(
                "Account is temporarily locked due to repeated failed login attempts."
            )

        if not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            locked_now = False
            if user.failed_login_attempts >= self.settings.max_failed_login_attempts:
                user.locked_until = now + timedelta(minutes=self.settings.account_lockout_minutes)
                locked_now = True
            record_audit_event(
                self.db,
                organization_id=org_id,
                actor_id=user.id,
                actor_email=user.email,
                action="auth.account_locked" if locked_now else "auth.login_failed",
                resource_type="user",
                resource_id=str(user.id),
                outcome="failure",
                ip_address=ip_address,
                details={"failed_attempts": user.failed_login_attempts},
                commit=False,
            )
            self.db.commit()
            raise AuthenticationError("Invalid email or password.")

        user.failed_login_attempts = 0
        user.locked_until = None

        if user.mfa_enabled:
            challenge = create_jwt_token(
                user.id,
                token_type="mfa_challenge",
                expires_delta=timedelta(minutes=5),
                settings=self.settings,
            )
            record_audit_event(
                self.db,
                organization_id=org_id,
                actor_id=user.id,
                actor_email=user.email,
                action="auth.mfa_challenge_issued",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
                commit=False,
            )
            self.db.commit()
            return TokenPairResponse(mfa_required=True, challenge_token=challenge)

        user.last_login_at = now
        pair = self._issue_session_tokens(
            user, organization_id=org_id, ip_address=ip_address, user_agent=user_agent
        )
        record_audit_event(
            self.db,
            organization_id=org_id,
            actor_id=user.id,
            actor_email=user.email,
            action="auth.login",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            commit=False,
        )
        self.db.commit()
        return pair

    def verify_mfa_challenge(
        self,
        *,
        challenge_token: str,
        code: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        """Complete login by verifying a TOTP code or single-use recovery code."""
        claims = decode_jwt_token(
            challenge_token, expected_type="mfa_challenge", settings=self.settings
        )
        user = self.users.get_by_id(uuid.UUID(claims["sub"]))
        if user is None or not user.is_active:
            raise AuthenticationError("Account is not active.")
        mfa = self.tokens.get_mfa_method(user.id)
        if mfa is None or not mfa.is_verified:
            raise AuthenticationError("MFA is not configured for this account.")

        org_id = self._primary_org_id(user.id)
        secret = decrypt_secret(mfa.secret_encrypted, self.settings)
        used_recovery = False
        verified = verify_totp_code(secret, code)
        if not verified:
            code_hash = hash_token(code.strip().upper())
            if code_hash in mfa.recovery_code_hashes:
                remaining = [h for h in mfa.recovery_code_hashes if h != code_hash]
                mfa.recovery_code_hashes = remaining
                verified = True
                used_recovery = True
        if not verified:
            record_audit_event(
                self.db,
                organization_id=org_id,
                actor_id=user.id,
                actor_email=user.email,
                action="auth.mfa_failed",
                resource_type="user",
                resource_id=str(user.id),
                outcome="failure",
                ip_address=ip_address,
            )
            raise AuthenticationError("Invalid MFA verification code.")

        now = utcnow()
        mfa.last_used_at = now
        user.last_login_at = now
        pair = self._issue_session_tokens(
            user, organization_id=org_id, ip_address=ip_address, user_agent=user_agent
        )
        record_audit_event(
            self.db,
            organization_id=org_id,
            actor_id=user.id,
            actor_email=user.email,
            action="auth.mfa_verified",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            details={"used_recovery_code": used_recovery},
            commit=False,
        )
        self.db.commit()
        return pair

    def refresh(self, *, refresh_token: str) -> TokenPairResponse:
        """Rotate a valid refresh token and revoke the entire family on reuse."""
        now = utcnow()
        stored = self.tokens.get_refresh_by_hash(hash_token(refresh_token))
        if stored is None:
            raise AuthenticationError("Invalid refresh token.")

        if stored.used_at is not None or stored.revoked_at is not None:
            # Reuse detection: revoke entire token family and session
            self.tokens.revoke_family(stored.family_id)
            self.sessions.revoke_session(stored.session_id)
            user = self.users.get_by_id(stored.user_id)
            org_id = self._primary_org_id(stored.user_id) if user else None
            record_audit_event(
                self.db,
                organization_id=org_id,
                actor_id=stored.user_id,
                actor_email=user.email if user else None,
                action="auth.refresh_reuse_detected",
                resource_type="session",
                resource_id=str(stored.session_id),
                outcome="denied",
                details={"family_id": str(stored.family_id)},
                commit=False,
            )
            self.db.commit()
            raise AuthenticationError("Refresh token reuse detected. Session revoked.")

        expires_at = _as_utc(stored.expires_at)
        if expires_at is None or expires_at <= now:
            raise AuthenticationError("Refresh token has expired.")

        user = self.users.get_by_id(stored.user_id)
        session = self.sessions.get_by_id(stored.session_id, stored.user_id)
        if user is None or not user.is_active or session is None or session.is_revoked:
            raise AuthenticationError("Session is no longer active.")

        new_raw = generate_opaque_token(48)
        new_rt = self.tokens.create_refresh_token(
            user_id=user.id,
            session_id=session.id,
            family_id=stored.family_id,
            token_hash=hash_token(new_raw),
            expires_at=now + timedelta(days=self.settings.refresh_token_expire_days),
        )
        stored.used_at = now
        stored.replaced_by_id = new_rt.id
        session.last_active_at = now

        org_id = self._primary_org_id(user.id)
        role_name, perms = self._resolve_org_role_perms(user.id, org_id)
        access_token = create_jwt_token(
            user.id,
            token_type="access",
            expires_delta=timedelta(minutes=self.settings.access_token_expire_minutes),
            extra_claims={
                "sid": str(session.id),
                "org_id": str(org_id) if org_id else None,
                "role": role_name,
            },
            settings=self.settings,
        )
        self.db.commit()
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=new_raw,
            expires_in=self.settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
            organization_id=org_id,
            role=role_name,
            permissions=sorted(perms),
        )

    def logout(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID | None = None,
        refresh_token: str | None = None,
        all_sessions: bool = False,
        organization_id: uuid.UUID | None = None,
        actor_email: str | None = None,
    ) -> None:
        if all_sessions:
            self.sessions.revoke_all_for_user(user_id)
        elif session_id is not None:
            self.sessions.revoke_session(session_id)
        elif refresh_token:
            stored = self.tokens.get_refresh_by_hash(hash_token(refresh_token))
            if stored is not None and stored.user_id == user_id:
                self.sessions.revoke_session(stored.session_id)
        record_audit_event(
            self.db,
            organization_id=organization_id or self._primary_org_id(user_id),
            actor_id=user_id,
            actor_email=actor_email,
            action="auth.logout",
            resource_type="session",
            resource_id=str(session_id) if session_id else None,
            details={"all_sessions": all_sessions},
            commit=False,
        )
        self.db.commit()

    def enroll_mfa(self, user: User) -> MfaEnrollResponse:
        secret = generate_totp_secret()
        plain_codes, hashed_codes = generate_recovery_codes(8)
        encrypted = encrypt_secret(secret, self.settings)
        existing = self.tokens.get_mfa_method(user.id)
        if existing is None:
            existing = MfaMethod(
                user_id=user.id,
                method_type="totp",
                secret_encrypted=encrypted,
                recovery_code_hashes=hashed_codes,
                is_verified=False,
            )
            self.db.add(existing)
        else:
            existing.secret_encrypted = encrypted
            existing.recovery_code_hashes = hashed_codes
            existing.is_verified = False
        user.mfa_enabled = False
        self.db.commit()
        return MfaEnrollResponse(
            secret=secret,
            provisioning_uri=build_totp_uri(secret, user.email, self.settings.mfa_issuer_name),
            recovery_codes=plain_codes,
        )

    def confirm_mfa(self, user: User, code: str) -> None:
        mfa = self.tokens.get_mfa_method(user.id)
        if mfa is None:
            raise NotFoundError("MFA enrollment has not been started.")
        secret = decrypt_secret(mfa.secret_encrypted, self.settings)
        if not verify_totp_code(secret, code):
            raise BadRequestError("Invalid TOTP verification code.")
        mfa.is_verified = True
        mfa.last_used_at = utcnow()
        user.mfa_enabled = True
        record_audit_event(
            self.db,
            organization_id=self._primary_org_id(user.id),
            actor_id=user.id,
            actor_email=user.email,
            action="auth.mfa_enabled",
            resource_type="user",
            resource_id=str(user.id),
            commit=False,
        )
        self.db.commit()

    def disable_mfa(self, user: User, *, password: str, code: str) -> None:
        if not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid password.")
        mfa = self.tokens.get_mfa_method(user.id)
        if mfa is None or not user.mfa_enabled:
            raise BadRequestError("MFA is not enabled.")
        secret = decrypt_secret(mfa.secret_encrypted, self.settings)
        if not verify_totp_code(secret, code):
            code_hash = hash_token(code.strip().upper())
            if code_hash not in mfa.recovery_code_hashes:
                raise AuthenticationError("Invalid MFA code.")
        self.db.delete(mfa)
        user.mfa_enabled = False
        record_audit_event(
            self.db,
            organization_id=self._primary_org_id(user.id),
            actor_id=user.id,
            actor_email=user.email,
            action="auth.mfa_disabled",
            resource_type="user",
            resource_id=str(user.id),
            commit=False,
        )
        self.db.commit()

    def request_password_reset(self, email: str) -> str | None:
        """Issue a password reset token if the email exists (never reveals existence)."""
        user = self.users.get_by_email(email)
        if user is None:
            return None
        raw = generate_opaque_token(32)
        self.tokens.create_one_time_token(
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(hours=1),
        )
        self.db.commit()
        return raw

    def confirm_password_reset(self, *, token: str, new_password: str) -> None:
        validate_password_strength(new_password)
        ott = self.tokens.get_valid_one_time_token(hash_token(token), "password_reset")
        if ott is None:
            raise BadRequestError("Invalid or expired password reset token.")
        user = self.users.get_by_id(ott.user_id)
        if user is None:
            raise NotFoundError("Account not found.")
        user.password_hash = hash_password(new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        ott.consumed_at = utcnow()
        self.sessions.revoke_all_for_user(user.id)
        record_audit_event(
            self.db,
            organization_id=self._primary_org_id(user.id),
            actor_id=user.id,
            actor_email=user.email,
            action="auth.password_reset_completed",
            resource_type="user",
            resource_id=str(user.id),
            commit=False,
        )
        self.db.commit()

    def verify_email(self, *, token: str) -> None:
        ott = self.tokens.get_valid_one_time_token(hash_token(token), "email_verify")
        if ott is None:
            raise BadRequestError("Invalid or expired verification token.")
        user = self.users.get_by_id(ott.user_id)
        if user is None:
            raise NotFoundError("Account not found.")
        user.is_email_verified = True
        ott.consumed_at = utcnow()
        record_audit_event(
            self.db,
            organization_id=self._primary_org_id(user.id),
            actor_id=user.id,
            actor_email=user.email,
            action="auth.email_verified",
            resource_type="user",
            resource_id=str(user.id),
            commit=False,
        )
        self.db.commit()

    def change_password(
        self, user: User, *, current_password: str, new_password: str
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect.")
        validate_password_strength(new_password)
        user.password_hash = hash_password(new_password)
        self.sessions.revoke_all_for_user(user.id)
        record_audit_event(
            self.db,
            organization_id=self._primary_org_id(user.id),
            actor_id=user.id,
            actor_email=user.email,
            action="auth.password_changed",
            resource_type="user",
            resource_id=str(user.id),
            commit=False,
        )
        self.db.commit()
