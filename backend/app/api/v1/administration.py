"""Organization administration endpoints for users, invites, and RBAC roles."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, BadRequestError, ConflictError, NotFoundError
from app.core.rbac import PermissionCode, RoleName
from app.core.security import generate_opaque_token, hash_password
from app.db.session import get_db
from app.dependencies.auth import AuthContext, require_permissions
from app.models.identity import Role
from app.repositories.identity import MembershipRepository, UserRepository
from app.schemas.auth import (
    AdminUserResponse,
    InviteMemberRequest,
    RoleResponse,
    UpdateUserRoleRequest,
)
from app.schemas.common import PaginatedResponse
from app.services.audit import record_audit_event
from app.services.rbac_seed import get_role_by_name, get_role_permission_codes

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/users", response_model=PaginatedResponse[AdminUserResponse])
def list_org_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminUserResponse]:
    offset = (page - 1) * page_size
    rows, total = UserRepository(db).list_by_org(
        ctx.organization.id, offset=offset, limit=page_size
    )
    items = [
        AdminUserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            is_email_verified=user.is_email_verified,
            mfa_enabled=user.mfa_enabled,
            role=role.name,
            membership_active=mem.is_active,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )
        for user, mem, role in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post("/users/invite", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
def invite_user(
    body: InviteMemberRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    role = get_role_by_name(db, body.role)
    if role is None:
        raise BadRequestError(f"Unknown role '{body.role}'.")
    if role.name == RoleName.SUPER_ADMIN.value and not ctx.user.is_superadmin:
        raise AuthorizationError("Only super administrators can assign super_admin role.")

    user_repo = UserRepository(db)
    mem_repo = MembershipRepository(db)
    user = user_repo.get_by_email(body.email)
    if user is None:
        user = user_repo.create(
            email=body.email,
            full_name=body.full_name or body.email.split("@")[0],
            password_hash=hash_password(generate_opaque_token(24)),
        )
    if mem_repo.get(user.id, ctx.organization.id) is not None:
        raise ConflictError("User is already a member of this organization.")
    mem = mem_repo.create(user.id, ctx.organization.id, role.id)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="admin.member_invited",
        resource_type="user",
        resource_id=str(user.id),
        details={"invited_email": body.email, "role": role.name},
        commit=False,
    )
    db.commit()
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        mfa_enabled=user.mfa_enabled,
        role=role.name,
        membership_active=mem.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("/roles", response_model=list[RoleResponse])
def list_roles(
    _ctx: AuthContext = Depends(require_permissions(PermissionCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> list[RoleResponse]:
    roles = db.scalars(select(Role).order_by(Role.name.asc())).all()
    return [
        RoleResponse(
            id=r.id,
            name=r.name,
            display_name=r.display_name,
            description=r.description,
            is_system=r.is_system,
            permissions=sorted(get_role_permission_codes(db, r.id)),
        )
        for r in roles
    ]


@router.patch("/users/{user_id}/roles", response_model=AdminUserResponse)
def update_user_role(
    user_id: uuid.UUID,
    body: UpdateUserRoleRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    role = get_role_by_name(db, body.role)
    if role is None:
        raise BadRequestError(f"Unknown role '{body.role}'.")
    if role.name == RoleName.SUPER_ADMIN.value and not ctx.user.is_superadmin:
        raise AuthorizationError("Only super administrators can grant super_admin role.")

    mem = MembershipRepository(db).get(user_id, ctx.organization.id)
    if mem is None:
        raise NotFoundError("User membership not found in this organization.")
    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found.")

    previous_role_id = mem.role_id
    mem.role_id = role.id
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="admin.role_updated",
        resource_type="user",
        resource_id=str(user.id),
        details={
            "target_email": user.email,
            "previous_role_id": str(previous_role_id),
            "new_role": role.name,
        },
        commit=False,
    )
    db.commit()
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        mfa_enabled=user.mfa_enabled,
        role=role.name,
        membership_active=mem.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )
