"""Applied AI/ML intelligence REST endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rbac import PermissionCode
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, require_permissions
from app.ml.engine import (
    detect_anomalies,
    detect_data_drift,
    intelligent_profile_and_recommendations,
    parse_nl_catalog_query,
    run_nl_analytics,
)
from app.models.datasets import Dataset, DatasetColumn, DatasetTag
from app.models.governance import AnomalyResult, DriftResult
from app.processing.readers import load_dataframe_from_bytes
from app.repositories.datasets import DatasetRepository
from app.services.datasets import DatasetService
from app.storage.factory import get_storage_backend

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class AnomalyRequest(BaseModel):
    method: str = Field(default="isolation_forest", pattern=r"^(isolation_forest|robust_zscore)$")
    contamination: float = Field(default=0.05, ge=0.005, le=0.45)
    z_threshold: float = Field(default=3.0, ge=1.5, le=10.0)


class DriftRequest(BaseModel):
    baseline_version_id: uuid.UUID
    current_version_id: uuid.UUID
    ks_alpha: float = Field(default=0.05, ge=0.001, le=0.2)
    psi_threshold: float = Field(default=0.2, ge=0.05, le=1.0)


class NlQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)


@router.post("/datasets/{dataset_id}/anomalies", response_model=dict[str, Any])
def run_anomaly_detection(
    dataset_id: uuid.UUID,
    body: AnomalyRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None or not ds.storage_key:
        raise NotFoundError("Dataset or uploaded file not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=20_000)
    res = detect_anomalies(
        df,
        method=body.method,
        contamination=body.contamination,
        z_threshold=body.z_threshold,
    )
    db.add(
        AnomalyResult(
            dataset_id=ds.id,
            organization_id=ctx.organization.id,
            method=body.method,
            anomaly_count=int(res["anomaly_count"]),
            total_rows=int(res["total_rows"]),
            payload=res,
        )
    )
    db.commit()
    return res


@router.post("/datasets/{dataset_id}/drift", response_model=dict[str, Any])
def run_drift_detection(
    dataset_id: uuid.UUID,
    body: DriftRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    v_base = repo.get_version(body.baseline_version_id, dataset_id, ctx.organization.id)
    v_curr = repo.get_version(body.current_version_id, dataset_id, ctx.organization.id)
    if v_base is None or v_curr is None:
        raise NotFoundError("One or both dataset versions not found.")
    storage = get_storage_backend(settings)
    base_df = load_dataframe_from_bytes(
        storage.read_bytes(v_base.storage_key), v_base.file_format, max_rows=20_000
    )
    curr_df = load_dataframe_from_bytes(
        storage.read_bytes(v_curr.storage_key), v_curr.file_format, max_rows=20_000
    )
    res = detect_data_drift(
        base_df, curr_df, ks_alpha=body.ks_alpha, psi_threshold=body.psi_threshold
    )
    db.add(
        DriftResult(
            dataset_id=ds.id,
            organization_id=ctx.organization.id,
            baseline_version_id=v_base.id,
            current_version_id=v_curr.id,
            drift_detected=bool(res["drift_detected"]),
            payload=res,
        )
    )
    db.commit()
    return res


@router.get("/datasets/{dataset_id}/anomalies/history", response_model=list[dict[str, Any]])
def list_anomaly_history(
    dataset_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List persisted anomaly detection runs for a dataset."""
    rows = db.scalars(
        select(AnomalyResult)
        .where(
            AnomalyResult.dataset_id == dataset_id,
            AnomalyResult.organization_id == ctx.organization.id,
        )
        .order_by(AnomalyResult.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(r.id),
            "method": r.method,
            "anomaly_count": r.anomaly_count,
            "total_rows": r.total_rows,
            "created_at": r.created_at.isoformat(),
            "elapsed_ms": r.payload.get("elapsed_ms"),
            "anomaly_rate_pct": r.payload.get("anomaly_rate_pct"),
        }
        for r in rows
    ]


@router.get("/datasets/{dataset_id}/drift/history", response_model=list[dict[str, Any]])
def list_drift_history(
    dataset_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List persisted dataset drift comparison runs."""
    rows = db.scalars(
        select(DriftResult)
        .where(
            DriftResult.dataset_id == dataset_id,
            DriftResult.organization_id == ctx.organization.id,
        )
        .order_by(DriftResult.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(r.id),
            "baseline_version_id": str(r.baseline_version_id),
            "current_version_id": str(r.current_version_id),
            "drift_detected": r.drift_detected,
            "created_at": r.created_at.isoformat(),
            "schema_drift": r.payload.get("schema_drift", {}),
        }
        for r in rows
    ]


@router.get("/datasets/{dataset_id}/recommendations", response_model=dict[str, Any])
def get_smart_recommendations(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None or not ds.storage_key:
        raise NotFoundError("Dataset or uploaded file not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=10_000)
    return intelligent_profile_and_recommendations(df)


@router.post("/discover", response_model=dict[str, Any])
def nl_dataset_discovery(
    body: NlQueryRequest,
    limit: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Translate natural language into a safe, permission-filtered catalog search."""
    plan = parse_nl_catalog_query(body.query)
    stmt = select(Dataset).where(
        Dataset.organization_id == ctx.organization.id,
        Dataset.deleted_at.is_(None),
        Dataset.is_archived.is_(False),
    )
    if plan["file_format"]:
        stmt = stmt.where(Dataset.file_format == plan["file_format"])
    if plan["updated_after"]:
        stmt = stmt.where(Dataset.updated_at >= plan["updated_after"])
    if plan["q"]:
        pat = f"%{plan['q']}%"
        col_sub = select(DatasetColumn.dataset_id).where(DatasetColumn.name.ilike(pat))
        stmt = stmt.where(
            or_(Dataset.name.ilike(pat), Dataset.description.ilike(pat), Dataset.id.in_(col_sub))
        )
    items = list(
        db.scalars(
            stmt.options(joinedload(Dataset.tags).joinedload(DatasetTag.tag))
            .order_by(Dataset.updated_at.desc())
            .limit(limit)
        )
        .unique()
        .all()
    )
    svc = DatasetService(db)
    return {
        "query": body.query,
        "interpreted_filters": plan,
        "matches": [svc.serialize(d).model_dump(mode="json") for d in items],
    }


@router.post("/datasets/{dataset_id}/ask", response_model=dict[str, Any])
def nl_dataset_analytics(
    dataset_id: uuid.UUID,
    body: NlQueryRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.INTELLIGENCE_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None or not ds.storage_key:
        raise BadRequestError("Dataset or uploaded file not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=50_000)
    return run_nl_analytics(df, body.query)
