"""Authentication, tenant isolation, and RBAC permission dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.logging import tenant_id_ctx
from app.core.rbac import ALL_PERMISSIONS, PermissionCode
from app.core.security import decode_jwt_token
from app.db.session import get_db
from app.models.identity import Membership, Organization, User
from app.repositories.identity import MembershipRepository, OrganizationRepository, UserRepository
from app.services.rbac_seed import get_role_permission_codes

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Resolved authenticated caller, active organization, role, and permissions."""

    user: User
    organization: Organization
    membership: Membership | None
    role: str
    permissions: frozenset[str]
    session_id: uuid.UUID | None

    def has_permission(self, code: PermissionCode | str) -> bool:
        target = code.value if isinstance(code, PermissionCode) else code
        return self.user.is_superadmin or target in self.permissions


def get_app_settings(request: Request) -> Settings:
    """Return app-scoped Settings instance attached during create_app()."""
    state_settings: Settings | None = getattr(request.app.state, "settings", None)
    return state_settings or get_settings()


def _extract_bearer(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing or invalid Authorization bearer header.")
    return credentials.credentials


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> tuple[User, dict[str, object]]:
    """Validate access JWT and return (User, token_claims)."""
    token = _extract_bearer(credentials)
    claims = decode_jwt_token(token, expected_type="access", settings=settings)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Malformed token subject.") from exc

    user = UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is disabled or missing.")
    return user, claims


def get_auth_context(
    current: tuple[User, dict[str, object]] = Depends(get_current_user),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-ID"),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated user + verified tenant organization + role permissions."""
    user, claims = current
    org_repo = OrganizationRepository(db)
    mem_repo = MembershipRepository(db)

    raw_org_id = x_organization_id or (
        str(claims["org_id"]) if claims.get("org_id") else None
    )
    if not raw_org_id:
        user_orgs = org_repo.list_for_user(user.id)
        if not user_orgs:
            raise AuthorizationError("User does not belong to any active organization.")
        org, membership, role = user_orgs[0]
        perms = frozenset(get_role_permission_codes(db, membership.role_id))
        if user.is_superadmin:
            perms = frozenset(p.value for p in ALL_PERMISSIONS)
        tenant_id_ctx.set(str(org.id))
        return AuthContext(
            user=user,
            organization=org,
            membership=membership,
            role=role.name,
            permissions=perms,
            session_id=_parse_uuid_optional(claims.get("sid")),
        )

    try:
        org_id = uuid.UUID(raw_org_id)
    except ValueError as exc:
        raise AuthorizationError("Invalid X-Organization-ID header.") from exc

    org_opt = org_repo.get_by_id(org_id)
    if org_opt is None or not org_opt.is_active:
        raise AuthorizationError("Organization not found or inactive.")

    membership_opt = mem_repo.get(user.id, org_opt.id)
    if user.is_superadmin:
        perms = frozenset(p.value for p in ALL_PERMISSIONS)
        role_name = membership_opt.role.name if membership_opt else "super_admin"
    else:
        if membership_opt is None or not membership_opt.is_active:
            raise AuthorizationError("Access to the requested organization is denied.")
        role_name = membership_opt.role.name
        perms = frozenset(get_role_permission_codes(db, membership_opt.role_id))

    tenant_id_ctx.set(str(org_opt.id))
    return AuthContext(
        user=user,
        organization=org_opt,
        membership=membership_opt,
        role=role_name,
        permissions=perms,
        session_id=_parse_uuid_optional(claims.get("sid")),
    )


def require_permissions(*required: PermissionCode) -> Callable[..., AuthContext]:
    """Dependency factory enforcing that the caller holds all required permissions."""

    def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        missing = [p.value for p in required if not ctx.has_permission(p)]
        if missing:
            raise AuthorizationError(
                f"Missing required permission(s): {', '.join(missing)}.",
                details={"missing_permissions": missing},
            )
        return ctx

    return _checker


def require_any_permission(*candidates: PermissionCode) -> Callable[..., AuthContext]:
    """Dependency factory enforcing that the caller holds at least one listed permission."""

    def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not any(ctx.has_permission(p) for p in candidates):
            names = [p.value for p in candidates]
            raise AuthorizationError(
                f"Requires at least one permission: {', '.join(names)}.",
                details={"required_any": names},
            )
        return ctx

    return _checker


def _parse_uuid_optional(value: object) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None
