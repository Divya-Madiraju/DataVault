"""ETL pipeline management, DAG execution, run logs, retry, and cancellation APIs."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rbac import PermissionCode
from app.db.base import utcnow
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, require_permissions
from app.models.governance import LineageEdge, LineageNode
from app.models.pipelines import Pipeline, PipelineLog, PipelineRun, PipelineStep
from app.processing.readers import load_dataframe_from_bytes
from app.processing.transforms import apply_transformation, validate_dag_order
from app.repositories.datasets import DatasetRepository
from app.services.audit import record_audit_event
from app.services.datasets import DatasetService
from app.storage.factory import get_storage_backend

router = APIRouter(prefix="/pipelines", tags=["pipelines"])


class PipelineStepInput(BaseModel):
    step_order: int = 1
    name: str = Field(min_length=1, max_length=120)
    operation: str = Field(min_length=1, max_length=64)
    config: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)


class CreatePipelineRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    pipeline_type: str = Field(default="transform", pattern=r"^(ingestion|transform|validation)$")
    source_dataset_id: uuid.UUID | None = None
    target_dataset_id: uuid.UUID | None = None
    schedule_cron: str | None = Field(default=None, max_length=64)
    max_retries: int = Field(default=2, ge=0, le=5)
    steps: list[PipelineStepInput] = Field(default_factory=list)


class PipelineStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    step_order: int
    name: str
    operation: str
    config: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)


class PipelineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None = None
    pipeline_type: str
    source_dataset_id: uuid.UUID | None = None
    target_dataset_id: uuid.UUID | None = None
    schedule_cron: str | None = None
    is_active: bool
    max_retries: int
    steps: list[PipelineStepResponse] = Field(default_factory=list)
    created_at: datetime


class PipelineLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    level: str
    step_name: str | None = None
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class PipelineRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    pipeline_id: uuid.UUID
    status: str
    attempt: int
    cancel_requested: bool
    started_at: datetime | None = None
    finished_at: datetime | None = None
    rows_input: int
    rows_output: int
    output_version_id: uuid.UUID | None = None
    error_message: str | None = None
    logs: list[PipelineLogResponse] = Field(default_factory=list)


def _ensure_lineage_node(
    db: Session, org_id: uuid.UUID, node_type: str, entity_id: uuid.UUID, label: str
) -> LineageNode:
    node = db.scalar(
        select(LineageNode).where(
            LineageNode.organization_id == org_id,
            LineageNode.node_type == node_type,
            LineageNode.entity_id == entity_id,
        )
    )
    if node is None:
        node = LineageNode(
            organization_id=org_id,
            node_type=node_type,
            entity_id=entity_id,
            label=label[:200],
        )
        db.add(node)
        db.flush()
    return node


@router.get("", response_model=list[PipelineResponse])
def list_pipelines(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[PipelineResponse]:
    rows = (
        db.scalars(
            select(Pipeline)
            .options(joinedload(Pipeline.steps))
            .where(Pipeline.organization_id == ctx.organization.id)
            .order_by(Pipeline.created_at.desc())
        )
        .unique()
        .all()
    )
    return [PipelineResponse.model_validate(p) for p in rows]


@router.post("", response_model=PipelineResponse, status_code=status.HTTP_201_CREATED)
def create_pipeline(
    body: CreatePipelineRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_MANAGE)),
    db: Session = Depends(get_db),
) -> PipelineResponse:
    # Validate DAG before persisting
    validate_dag_order([s.model_dump() for s in body.steps])

    pipeline = Pipeline(
        organization_id=ctx.organization.id,
        name=body.name.strip(),
        description=body.description,
        pipeline_type=body.pipeline_type,
        source_dataset_id=body.source_dataset_id,
        target_dataset_id=body.target_dataset_id,
        created_by_id=ctx.user.id,
        schedule_cron=body.schedule_cron,
        max_retries=body.max_retries,
    )
    db.add(pipeline)
    db.flush()
    for s in body.steps:
        db.add(
            PipelineStep(
                pipeline_id=pipeline.id,
                step_order=s.step_order,
                name=s.name,
                operation=s.operation,
                config=s.config,
                depends_on=s.depends_on,
            )
        )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="pipeline.created",
        resource_type="pipeline",
        resource_id=str(pipeline.id),
        details={"name": pipeline.name, "step_count": len(body.steps)},
        commit=False,
    )
    db.commit()
    loaded = db.scalar(
        select(Pipeline).options(joinedload(Pipeline.steps)).where(Pipeline.id == pipeline.id)
    )
    return PipelineResponse.model_validate(loaded)


@router.post(
    "/{pipeline_id}/run",
    response_model=PipelineRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_pipeline(
    pipeline_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_EXECUTE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PipelineRunResponse:
    pipeline = db.scalar(
        select(Pipeline)
        .options(joinedload(Pipeline.steps))
        .where(Pipeline.id == pipeline_id, Pipeline.organization_id == ctx.organization.id)
    )
    if pipeline is None:
        raise NotFoundError("Pipeline not found.")
    if pipeline.source_dataset_id is None:
        raise BadRequestError("Pipeline requires a source_dataset_id.")

    ds_repo = DatasetRepository(db)
    src_ds = ds_repo.get_by_id(pipeline.source_dataset_id, ctx.organization.id)
    if src_ds is None or not src_ds.storage_key:
        raise NotFoundError("Source dataset or uploaded file not found.")

    run = PipelineRun(
        pipeline_id=pipeline.id,
        organization_id=ctx.organization.id,
        triggered_by_id=ctx.user.id,
        status="running",
        started_at=utcnow(),
    )
    db.add(run)
    db.flush()

    try:
        raw = get_storage_backend(settings).read_bytes(src_ds.storage_key)
        df = load_dataframe_from_bytes(raw, src_ds.file_format)
        run.rows_input = len(df)
        db.add(
            PipelineLog(
                run_id=run.id,
                level="INFO",
                step_name="extract",
                message=f"Loaded {len(df)} row(s) from '{src_ds.name}'.",
            )
        )

        ordered_steps = validate_dag_order(
            [
                {
                    "name": s.name,
                    "operation": s.operation,
                    "config": dict(s.config or {}),
                    "depends_on": list(s.depends_on or []),
                    "step_order": s.step_order,
                }
                for s in pipeline.steps
            ]
        )
        for step in ordered_steps:
            df = apply_transformation(df, step["operation"], step["config"])
            db.add(
                PipelineLog(
                    run_id=run.id,
                    level="INFO",
                    step_name=step["name"],
                    message=f"Applied '{step['operation']}' -> {len(df)} row(s).",
                )
            )

        out_bytes = df.to_csv(index=False).encode("utf-8")
        target_ds = (
            ds_repo.get_by_id(pipeline.target_dataset_id, ctx.organization.id)
            if pipeline.target_dataset_id
            else src_ds
        )
        if target_ds is None:
            raise NotFoundError("Target dataset not found.")

        ver = DatasetService(db, settings).ingest_bytes(
            target_ds,
            ctx,
            filename=f"{pipeline.name.replace(' ', '_').lower()}_out.csv",
            data=out_bytes,
            change_summary=f"Produced by pipeline '{pipeline.name}' run {run.id}",
        )
        # Record lineage graph edges
        src_node = _ensure_lineage_node(db, ctx.organization.id, "dataset", src_ds.id, src_ds.name)
        pipe_node = _ensure_lineage_node(
            db, ctx.organization.id, "pipeline", pipeline.id, pipeline.name
        )
        tgt_node = _ensure_lineage_node(
            db, ctx.organization.id, "dataset", target_ds.id, target_ds.name
        )
        db.add(
            LineageEdge(
                organization_id=ctx.organization.id,
                source_node_id=src_node.id,
                target_node_id=pipe_node.id,
                edge_type="consumed_by",
            )
        )
        db.add(
            LineageEdge(
                organization_id=ctx.organization.id,
                source_node_id=pipe_node.id,
                target_node_id=tgt_node.id,
                edge_type="produced",
                metadata_json={"run_id": str(run.id), "version_id": str(ver.id)},
            )
        )
        run.rows_output = len(df)
        run.output_version_id = ver.id
        run.status = "completed"
        run.finished_at = utcnow()
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utcnow()
        db.add(PipelineLog(run_id=run.id, level="ERROR", message=f"Pipeline failed: {exc}"))

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="pipeline.executed",
        resource_type="pipeline_run",
        resource_id=str(run.id),
        outcome="success" if run.status == "completed" else "failure",
        details={
            "pipeline_id": str(pipeline.id),
            "status": run.status,
            "rows_input": run.rows_input,
            "rows_output": run.rows_output,
        },
        commit=False,
    )
    db.commit()
    loaded = db.scalar(
        select(PipelineRun).options(joinedload(PipelineRun.logs)).where(PipelineRun.id == run.id)
    )
    return PipelineRunResponse.model_validate(loaded)


@router.get("/{pipeline_id}/runs", response_model=list[PipelineRunResponse])
def list_pipeline_runs(
    pipeline_id: uuid.UUID,
    limit: int = Query(default=25, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[PipelineRunResponse]:
    runs = (
        db.scalars(
            select(PipelineRun)
            .options(joinedload(PipelineRun.logs))
            .where(
                PipelineRun.pipeline_id == pipeline_id,
                PipelineRun.organization_id == ctx.organization.id,
            )
            .order_by(PipelineRun.created_at.desc())
            .limit(limit)
        )
        .unique()
        .all()
    )
    return [PipelineRunResponse.model_validate(r) for r in runs]


@router.post("/runs/{run_id}/cancel", response_model=PipelineRunResponse)
def cancel_pipeline_run(
    run_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.PIPELINE_EXECUTE)),
    db: Session = Depends(get_db),
) -> PipelineRunResponse:
    run = db.scalar(
        select(PipelineRun)
        .options(joinedload(PipelineRun.logs))
        .where(PipelineRun.id == run_id, PipelineRun.organization_id == ctx.organization.id)
    )
    if run is None:
        raise NotFoundError("Pipeline run not found.")
    if run.status in ("completed", "failed", "cancelled"):
        return PipelineRunResponse.model_validate(run)
    run.cancel_requested = True
    run.status = "cancelled"
    run.finished_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="pipeline.cancelled",
        resource_type="pipeline_run",
        resource_id=str(run.id),
        commit=False,
    )
    db.commit()
    return PipelineRunResponse.model_validate(run)
