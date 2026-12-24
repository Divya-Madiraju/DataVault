"""Authentication, MFA, session, and password lifecycle endpoints."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, get_auth_context
from app.repositories.identity import OrganizationRepository, SessionRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    EmailVerifyRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    MfaChallengeVerifyRequest,
    MfaConfirmRequest,
    MfaDisableRequest,
    MfaEnrollResponse,
    OrganizationSummary,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    SessionResponse,
    TokenPairResponse,
    UserResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("User-Agent")
    return ip, ua


@router.post("/register", response_model=TokenPairResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenPairResponse:
    """Register a new user and initial organization."""
    ip, ua = _client_meta(request)
    pair, _verify_token = AuthService(db, settings).register(
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        organization_name=body.organization_name,
        ip_address=ip,
        user_agent=ua,
    )
    return pair


@router.post("/login", response_model=TokenPairResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenPairResponse:
    """Authenticate with email and password; returns MFA challenge if enabled."""
    ip, ua = _client_meta(request)
    return AuthService(db, settings).login(
        email=body.email, password=body.password, ip_address=ip, user_agent=ua
    )


@router.post("/mfa/verify", response_model=TokenPairResponse)
def verify_mfa_login(
    body: MfaChallengeVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenPairResponse:
    """Complete login using a TOTP code or single-use recovery code."""
    ip, ua = _client_meta(request)
    return AuthService(db, settings).verify_mfa_challenge(
        challenge_token=body.challenge_token, code=body.code, ip_address=ip, user_agent=ua
    )


@router.post("/refresh", response_model=TokenPairResponse)
def refresh_tokens(
    body: RefreshRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TokenPairResponse:
    """Rotate refresh token and issue a fresh access token."""
    return AuthService(db, settings).refresh(refresh_token=body.refresh_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
    body: LogoutRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Revoke the active session (or all sessions)."""
    AuthService(db, settings).logout(
        user_id=ctx.user.id,
        session_id=ctx.session_id,
        refresh_token=body.refresh_token,
        all_sessions=body.all_sessions,
        organization_id=ctx.organization.id,
        actor_email=ctx.user.email,
    )
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=MeResponse)
def get_me(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MeResponse:
    """Return current authenticated user, active tenant, role, and permissions."""
    org_rows = OrganizationRepository(db).list_for_user(ctx.user.id)
    orgs = [
        OrganizationSummary(
            id=o.id,
            name=o.name,
            slug=o.slug,
            description=o.description,
            storage_quota_bytes=o.storage_quota_bytes,
            retention_days=o.retention_days,
            role=r.name,
        )
        for o, _m, r in org_rows
    ]
    active_org = OrganizationSummary(
        id=ctx.organization.id,
        name=ctx.organization.name,
        slug=ctx.organization.slug,
        description=ctx.organization.description,
        storage_quota_bytes=ctx.organization.storage_quota_bytes,
        retention_days=ctx.organization.retention_days,
        role=ctx.role,
    )
    return MeResponse(
        user=UserResponse.model_validate(ctx.user),
        organization=active_org,
        role=ctx.role,
        permissions=sorted(ctx.permissions),
        organizations=orgs,
    )


@router.post("/mfa/enroll", response_model=MfaEnrollResponse)
def enroll_mfa(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MfaEnrollResponse:
    """Begin TOTP MFA enrollment and generate one-time recovery codes."""
    return AuthService(db, settings).enroll_mfa(ctx.user)


@router.post("/mfa/confirm", response_model=MessageResponse)
def confirm_mfa(
    body: MfaConfirmRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Confirm TOTP MFA enrollment with a valid 6-digit code."""
    AuthService(db, settings).confirm_mfa(ctx.user, body.code)
    return MessageResponse(message="MFA enabled successfully.")


@router.post("/mfa/disable", response_model=MessageResponse)
def disable_mfa(
    body: MfaDisableRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Disable MFA after re-verifying password and MFA code."""
    AuthService(db, settings).disable_mfa(
        ctx.user, password=body.password, code=body.code
    )
    return MessageResponse(message="MFA disabled successfully.")


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(
    body: PasswordResetRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Trigger password reset flow without revealing account existence."""
    AuthService(db, settings).request_password_reset(body.email)
    return MessageResponse(
        message="If the account exists, a password reset instruction has been generated."
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    body: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Reset password using a valid one-time token and revoke active sessions."""
    AuthService(db, settings).confirm_password_reset(
        token=body.token, new_password=body.new_password
    )
    return MessageResponse(message="Password has been reset successfully.")


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    body: EmailVerifyRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Verify email ownership using a one-time token."""
    AuthService(db, settings).verify_email(token=body.token)
    return MessageResponse(message="Email verified successfully.")


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    body: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    """Change the authenticated user's password and revoke active sessions."""
    AuthService(db, settings).change_password(
        ctx.user,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return MessageResponse(message="Password updated successfully.")


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[SessionResponse]:
    """List active sessions belonging to the authenticated user."""
    sessions = SessionRepository(db).list_active(ctx.user.id)
    return [SessionResponse.model_validate(s) for s in sessions]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def revoke_session(
    session_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke a specific device session owned by the caller."""
    repo = SessionRepository(db)
    sess = repo.get_by_id(session_id, ctx.user.id)
    if sess is None:
        raise NotFoundError("Session not found.")
    if sess.user_id != ctx.user.id:
        raise AuthorizationError("Cannot revoke another user's session.")
    repo.revoke_session(session_id)
    from app.services.audit import record_audit_event

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="auth.session_revoked",
        resource_type="session",
        resource_id=str(session_id),
    )
    return MessageResponse(message="Session revoked.")
