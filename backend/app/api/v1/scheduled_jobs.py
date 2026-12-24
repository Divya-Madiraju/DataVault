"""Scheduled job management APIs for recurring ETL pipelines and maintenance tasks."""

import re
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rbac import PermissionCode
from app.db.base import utcnow
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, require_permissions
from app.models.pipelines import Pipeline, ScheduledJob
from app.schemas.common import MessageResponse
from app.services.audit import record_audit_event

router = APIRouter(prefix="/scheduled-jobs", tags=["scheduled-jobs"])

_CRON_PART = re.compile(r"^[0-9*/,?-]+$")


def validate_cron_expression(expr: str) -> str:
    """Validate basic 5-field cron syntax (minute hour day month weekday)."""
    parts = expr.strip().split()
    if len(parts) != 5 or not all(_CRON_PART.match(p) for p in parts):
        raise ValueError("cron_expression must be a valid 5-field cron expression.")
    return " ".join(parts)


class ScheduledJobCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    job_type: str = Field(default="pipeline", pattern=r"^(pipeline|validation|retention_sweep)$")
    pipeline_id: uuid.UUID | None = None
    cron_expression: str = Field(min_length=9, max_length=64)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    is_enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("cron_expression")
    @classmethod
    def check_cron(cls, value: str) -> str:
        return validate_cron_expression(value)


class ScheduledJobUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    cron_expression: str | None = Field(default=None, min_length=9, max_length=64)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    is_enabled: bool | None = None
    config: dict[str, Any] | None = None

    @field_validator("cron_expression")
    @classmethod
    def check_cron(cls, value: str | None) -> str | None:
        return validate_cron_expression(value) if value is not None else None


class ScheduledJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    pipeline_id: uuid.UUID | None = None
    name: str
    job_type: str
    cron_expression: str
    timezone: str
    is_enabled: bool
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_status: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


@router.get("", response_model=list[ScheduledJobResponse])
def list_scheduled_jobs(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[ScheduledJobResponse]:
    rows = db.scalars(
        select(ScheduledJob)
        .where(ScheduledJob.organization_id == ctx.organization.id)
        .order_by(ScheduledJob.created_at.desc())
    ).all()
    return [ScheduledJobResponse.model_validate(r) for r in rows]


@router.post("", response_model=ScheduledJobResponse, status_code=status.HTTP_201_CREATED)
def create_scheduled_job(
    body: ScheduledJobCreateRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_MANAGE)),
    db: Session = Depends(get_db),
) -> ScheduledJobResponse:
    if body.job_type == "pipeline":
        if body.pipeline_id is None:
            raise BadRequestError("pipeline_id is required for job_type='pipeline'.")
        pipe = db.scalar(
            select(Pipeline).where(
                Pipeline.id == body.pipeline_id, Pipeline.organization_id == ctx.organization.id
            )
        )
        if pipe is None:
            raise NotFoundError("Pipeline not found.")

    job = ScheduledJob(
        organization_id=ctx.organization.id,
        pipeline_id=body.pipeline_id,
        created_by_id=ctx.user.id,
        name=body.name.strip(),
        job_type=body.job_type,
        cron_expression=body.cron_expression,
        timezone=body.timezone,
        is_enabled=body.is_enabled,
        config=body.config,
    )
    db.add(job)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="scheduler.job_created",
        resource_type="scheduled_job",
        resource_id=str(job.id),
        details={"cron": job.cron_expression, "job_type": job.job_type},
        commit=False,
    )
    db.commit()
    db.refresh(job)
    return ScheduledJobResponse.model_validate(job)


@router.patch("/{job_id}", response_model=ScheduledJobResponse)
def update_scheduled_job(
    job_id: uuid.UUID,
    body: ScheduledJobUpdateRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_MANAGE)),
    db: Session = Depends(get_db),
) -> ScheduledJobResponse:
    job = db.scalar(
        select(ScheduledJob).where(
            ScheduledJob.id == job_id, ScheduledJob.organization_id == ctx.organization.id
        )
    )
    if job is None:
        raise NotFoundError("Scheduled job not found.")
    if body.name is not None:
        job.name = body.name.strip()
    if body.cron_expression is not None:
        job.cron_expression = body.cron_expression
    if body.timezone is not None:
        job.timezone = body.timezone
    if body.is_enabled is not None:
        job.is_enabled = body.is_enabled
    if body.config is not None:
        job.config = body.config
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="scheduler.job_updated",
        resource_type="scheduled_job",
        resource_id=str(job.id),
        details={"fields": sorted(body.model_fields_set)},
        commit=False,
    )
    db.commit()
    db.refresh(job)
    return ScheduledJobResponse.model_validate(job)


@router.delete("/{job_id}", response_model=MessageResponse)
def delete_scheduled_job(
    job_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_MANAGE)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    job = db.scalar(
        select(ScheduledJob).where(
            ScheduledJob.id == job_id, ScheduledJob.organization_id == ctx.organization.id
        )
    )
    if job is None:
        raise NotFoundError("Scheduled job not found.")
    db.delete(job)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="scheduler.job_deleted",
        resource_type="scheduled_job",
        resource_id=str(job_id),
        details={"name": job.name},
        commit=False,
    )
    db.commit()
    return MessageResponse(message="Scheduled job deleted.")


@router.post("/{job_id}/trigger", response_model=ScheduledJobResponse)
def trigger_scheduled_job(
    job_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_EXECUTE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ScheduledJobResponse:
    """Trigger immediate execution of a scheduled job (runs linked pipeline if configured)."""
    job = db.scalar(
        select(ScheduledJob).where(
            ScheduledJob.id == job_id, ScheduledJob.organization_id == ctx.organization.id
        )
    )
    if job is None:
        raise NotFoundError("Scheduled job not found.")

    job.last_run_at = utcnow()
    if job.job_type == "pipeline" and job.pipeline_id is not None:
        from app.api.v1.pipelines import run_pipeline

        res = run_pipeline(job.pipeline_id, ctx=ctx, db=db, settings=settings)
        job.last_status = res.status
    else:
        job.last_status = "completed"

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="scheduler.job_triggered",
        resource_type="scheduled_job",
        resource_id=str(job.id),
        details={"status": job.last_status},
        commit=False,
    )
    db.commit()
    db.refresh(job)
    return ScheduledJobResponse.model_validate(job)
