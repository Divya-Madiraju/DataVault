"""User profile and organization management endpoints."""

import re
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.rbac import PermissionCode, RoleName
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_auth_context, require_permissions
from app.repositories.identity import MembershipRepository, OrganizationRepository
from app.schemas.auth import (
    CreateOrganizationRequest,
    OrganizationSummary,
    UpdateOrganizationRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.services.rbac_seed import get_role_by_name

users_router = APIRouter(prefix="/users", tags=["users"])
orgs_router = APIRouter(prefix="/organizations", tags=["organizations"])


@users_router.get("/me", response_model=UserResponse)
def get_profile(ctx: AuthContext = Depends(get_auth_context)) -> UserResponse:
    return UserResponse.model_validate(ctx.user)


@users_router.patch("/me", response_model=UserResponse)
def update_profile(
    body: UpdateProfileRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> UserResponse:
    if body.full_name is not None:
        ctx.user.full_name = body.full_name.strip()
    if body.avatar_url is not None:
        if body.avatar_url and not body.avatar_url.startswith(("https://", "http://")):
            ctx.user.avatar_url = None
        else:
            ctx.user.avatar_url = body.avatar_url or None
    db.commit()
    db.refresh(ctx.user)
    return UserResponse.model_validate(ctx.user)


@orgs_router.get("", response_model=list[OrganizationSummary])
def list_organizations(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[OrganizationSummary]:
    rows = OrganizationRepository(db).list_for_user(ctx.user.id)
    return [
        OrganizationSummary(
            id=o.id,
            name=o.name,
            slug=o.slug,
            description=o.description,
            storage_quota_bytes=o.storage_quota_bytes,
            retention_days=o.retention_days,
            role=r.name,
        )
        for o, _m, r in rows
    ]


@orgs_router.post("", response_model=OrganizationSummary, status_code=status.HTTP_201_CREATED)
def create_organization(
    body: CreateOrganizationRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> OrganizationSummary:
    org_repo = OrganizationRepository(db)
    base_slug = re.sub(r"[^a-z0-9]+", "-", body.name.strip().lower()).strip("-")[:80] or "org"
    slug = base_slug
    if org_repo.get_by_slug(slug) is not None:
        slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
    org = org_repo.create(
        name=body.name,
        slug=slug,
        description=body.description,
    )
    role = get_role_by_name(db, RoleName.ORG_ADMIN.value)
    if role is None:
        raise ConflictError("RBAC roles are not initialized.")
    MembershipRepository(db).create(ctx.user.id, org.id, role.id)
    db.commit()
    return OrganizationSummary(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        storage_quota_bytes=org.storage_quota_bytes,
        retention_days=org.retention_days,
        role=role.name,
    )


@orgs_router.get("/current", response_model=OrganizationSummary)
def get_current_organization(
    ctx: AuthContext = Depends(get_auth_context),
) -> OrganizationSummary:
    o = ctx.organization
    return OrganizationSummary(
        id=o.id,
        name=o.name,
        slug=o.slug,
        description=o.description,
        storage_quota_bytes=o.storage_quota_bytes,
        retention_days=o.retention_days,
        role=ctx.role,
    )


@orgs_router.patch("/current", response_model=OrganizationSummary)
def update_current_organization(
    body: UpdateOrganizationRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.ORG_MANAGE)),
    db: Session = Depends(get_db),
) -> OrganizationSummary:
    o = ctx.organization
    if body.name is not None:
        o.name = body.name.strip()
    if body.description is not None:
        o.description = body.description
    if body.retention_days is not None:
        o.retention_days = body.retention_days
    db.commit()
    db.refresh(o)
    return OrganizationSummary(
        id=o.id,
        name=o.name,
        slug=o.slug,
        description=o.description,
        storage_quota_bytes=o.storage_quota_bytes,
        retention_days=o.retention_days,
        role=ctx.role,
    )
