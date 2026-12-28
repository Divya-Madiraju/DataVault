"""Governance, redacted audit logging, notifications, retention, storage, and dashboard APIs."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.rbac import PermissionCode
from app.db.base import utcnow
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_auth_context, require_permissions
from app.models.datasets import Dataset, DatasetVersion
from app.models.governance import AuditEvent, Notification, RetentionPolicy
from app.models.pipelines import Pipeline, PipelineRun
from app.models.validation import ValidationRun
from app.schemas.common import MessageResponse, PaginatedResponse
from app.services.audit import record_audit_event

router = APIRouter(tags=["governance", "audit", "dashboard"])
__all__ = ["record_audit_event", "router"]


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    actor_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    outcome: str
    ip_address: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: Any


class RetentionPolicyInput(BaseModel):
    classification: str = Field(min_length=2, max_length=32)
    retention_days: int = Field(ge=1, le=3650)
    auto_purge: bool = False
    max_exports_per_day: int = Field(default=100, ge=1, le=10_000)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    message: str
    category: str
    is_read: bool
    created_at: Any


@router.get("/admin/audit-logs", response_model=PaginatedResponse[AuditEventResponse])
def list_audit_logs(
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.AUDIT_VIEW)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventResponse]:
    stmt = select(AuditEvent).where(AuditEvent.organization_id == ctx.organization.id)
    count_stmt = select(func.count(AuditEvent.id)).where(
        AuditEvent.organization_id == ctx.organization.id
    )
    if action:
        stmt = stmt.where(AuditEvent.action == action)
        count_stmt = count_stmt.where(AuditEvent.action == action)
    if resource_type:
        stmt = stmt.where(AuditEvent.resource_type == resource_type)
        count_stmt = count_stmt.where(AuditEvent.resource_type == resource_type)
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(AuditEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [AuditEventResponse.model_validate(r) for r in rows]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get("/governance/retention-policies", response_model=list[dict[str, Any]])
def list_retention_policies(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(RetentionPolicy).where(RetentionPolicy.organization_id == ctx.organization.id)
    ).all()
    return [
        {
            "id": str(r.id),
            "classification": r.classification,
            "retention_days": r.retention_days,
            "auto_purge": r.auto_purge,
            "max_exports_per_day": r.max_exports_per_day,
        }
        for r in rows
    ]


@router.post(
    "/governance/retention-policies",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
)
def upsert_retention_policy(
    body: RetentionPolicyInput,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.GOVERNANCE_MANAGE)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.scalar(
        select(RetentionPolicy).where(
            RetentionPolicy.organization_id == ctx.organization.id,
            RetentionPolicy.classification == body.classification.lower(),
        )
    )
    if existing is None:
        existing = RetentionPolicy(
            organization_id=ctx.organization.id,
            classification=body.classification.lower(),
            retention_days=body.retention_days,
            auto_purge=body.auto_purge,
            max_exports_per_day=body.max_exports_per_day,
        )
        db.add(existing)
    else:
        existing.retention_days = body.retention_days
        existing.auto_purge = body.auto_purge
        existing.max_exports_per_day = body.max_exports_per_day
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="governance.retention_policy_upserted",
        resource_type="retention_policy",
        resource_id=body.classification.lower(),
        details={
            "retention_days": body.retention_days,
            "auto_purge": body.auto_purge,
            "max_exports_per_day": body.max_exports_per_day,
        },
        commit=False,
    )
    db.commit()
    db.refresh(existing)
    return {
        "id": str(existing.id),
        "classification": existing.classification,
        "retention_days": existing.retention_days,
        "auto_purge": existing.auto_purge,
        "max_exports_per_day": existing.max_exports_per_day,
    }


@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    rows = db.scalars(
        select(Notification)
        .where(
            Notification.organization_id == ctx.organization.id,
            Notification.user_id == ctx.user.id,
        )
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    return [NotificationResponse.model_validate(n) for n in rows]


@router.post("/notifications/{notification_id}/read", response_model=MessageResponse)
def mark_notification_read(
    notification_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organization_id == ctx.organization.id,
            Notification.user_id == ctx.user.id,
        )
    )
    if notif is None:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    notif.read_at = utcnow()
    db.commit()
    return MessageResponse(message="Marked as read.")


@router.post("/notifications/read-all", response_model=MessageResponse)
def mark_all_notifications_read(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Mark all unread notifications in the active organization for the current user as read."""
    db.execute(
        update(Notification)
        .where(
            Notification.organization_id == ctx.organization.id,
            Notification.user_id == ctx.user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=utcnow())
    )
    db.commit()
    return MessageResponse(message="All unread notifications marked as read.")


@router.get("/dashboard/summary", response_model=dict[str, Any])
def get_dashboard_summary(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return real database-backed KPIs, quality average, storage usage, and format breakdown."""
    org_id = ctx.organization.id
    ds_count = int(
        db.scalar(
            select(func.count(Dataset.id)).where(
                Dataset.organization_id == org_id,
                Dataset.deleted_at.is_(None),
                Dataset.is_archived.is_(False),
            )
        )
        or 0
    )
    total_rows = int(
        db.scalar(
            select(func.coalesce(func.sum(Dataset.row_count), 0)).where(
                Dataset.organization_id == org_id,
                Dataset.deleted_at.is_(None),
            )
        )
        or 0
    )
    avg_quality = db.scalar(
        select(func.avg(Dataset.quality_score)).where(
            Dataset.organization_id == org_id,
            Dataset.deleted_at.is_(None),
            Dataset.quality_score.is_not(None),
        )
    )
    storage_used = int(
        db.scalar(
            select(func.coalesce(func.sum(DatasetVersion.file_size_bytes), 0)).where(
                DatasetVersion.organization_id == org_id
            )
        )
        or 0
    )
    pipeline_count = int(
        db.scalar(select(func.count(Pipeline.id)).where(Pipeline.organization_id == org_id)) or 0
    )
    validation_runs = int(
        db.scalar(
            select(func.count(ValidationRun.id)).where(ValidationRun.organization_id == org_id)
        )
        or 0
    )
    failed_validations = int(
        db.scalar(
            select(func.count(Dataset.id)).where(
                Dataset.organization_id == org_id,
                Dataset.deleted_at.is_(None),
                Dataset.validation_status == "failed",
            )
        )
        or 0
    )
    pipeline_runs_total = int(
        db.scalar(select(func.count(PipelineRun.id)).where(PipelineRun.organization_id == org_id))
        or 0
    )
    format_rows = db.execute(
        select(Dataset.file_format, func.count(Dataset.id))
        .where(Dataset.organization_id == org_id, Dataset.deleted_at.is_(None))
        .group_by(Dataset.file_format)
    ).all()
    storage_by_format = db.execute(
        select(Dataset.file_format, func.coalesce(func.sum(Dataset.file_size_bytes), 0))
        .where(Dataset.organization_id == org_id, Dataset.deleted_at.is_(None))
        .group_by(Dataset.file_format)
    ).all()

    return {
        "dataset_count": ds_count,
        "total_rows": total_rows,
        "avg_quality_score": round(float(avg_quality), 2) if avg_quality is not None else None,
        "storage_used_bytes": storage_used,
        "storage_quota_bytes": ctx.organization.storage_quota_bytes,
        "storage_utilization_pct": round(
            (storage_used / max(1, ctx.organization.storage_quota_bytes)) * 100.0, 2
        ),
        "pipeline_count": pipeline_count,
        "pipeline_runs_total": pipeline_runs_total,
        "validation_runs_total": validation_runs,
        "failed_datasets_count": failed_validations,
        "formats": [{"format": r[0], "count": int(r[1])} for r in format_rows],
        "storage_by_format": [{"format": r[0], "bytes": int(r[1])} for r in storage_by_format],
    }
