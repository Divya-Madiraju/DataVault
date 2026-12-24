"""Analytics profiling, safe aggregation, and data lineage explorer API endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analytics.profiling import build_dataset_profile, run_safe_aggregation
from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rbac import PermissionCode
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, require_permissions
from app.models.governance import LineageEdge, LineageNode
from app.processing.readers import load_dataframe_from_bytes
from app.repositories.datasets import DatasetRepository
from app.services.datasets import DatasetService
from app.storage.factory import get_storage_backend

router = APIRouter(tags=["analytics", "lineage"])


class AnalyticsQueryRequest(BaseModel):
    group_by: str | None = Field(default=None, max_length=200)
    metric_column: str | None = Field(default=None, max_length=200)
    agg_func: str = Field(default="count", max_length=32)
    date_column: str | None = Field(default=None, max_length=200)
    date_freq: str = Field(default="M", max_length=8)
    limit: int = Field(default=50, ge=1, le=500)


@router.get("/datasets/{dataset_id}/profile", response_model=dict[str, Any])
def get_dataset_profile(
    dataset_id: uuid.UUID,
    max_rows: int = Query(default=25_000, ge=100, le=100_000),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.ANALYTICS_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    if not ds.storage_key:
        raise BadRequestError("Upload a dataset file before profiling.")
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=max_rows)
    profile = build_dataset_profile(df)
    profile["dataset_id"] = str(ds.id)
    profile["dataset_name"] = ds.name
    profile["is_synthetic"] = ds.is_synthetic
    return profile


@router.post("/datasets/{dataset_id}/analytics", response_model=dict[str, Any])
def query_dataset_analytics(
    dataset_id: uuid.UUID,
    body: AnalyticsQueryRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.ANALYTICS_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    if not ds.storage_key:
        raise BadRequestError("Upload a dataset file before running analytics.")
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=50_000)
    return run_safe_aggregation(
        df,
        group_by=body.group_by,
        metric_column=body.metric_column,
        agg_func=body.agg_func,
        date_column=body.date_column,
        date_freq=body.date_freq,
        limit=body.limit,
    )


@router.get("/datasets/{dataset_id}/lineage", response_model=dict[str, Any])
def get_dataset_lineage(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return upstream and downstream lineage graph surrounding a dataset (cycle-safe BFS)."""
    seed_nodes = list(
        db.scalars(
            select(LineageNode).where(
                LineageNode.organization_id == ctx.organization.id,
                LineageNode.entity_id == dataset_id,
            )
        ).all()
    )
    if not seed_nodes:
        return {"dataset_id": str(dataset_id), "nodes": [], "edges": []}

    visited_ids: set[uuid.UUID] = {n.id for n in seed_nodes}
    frontier: set[uuid.UUID] = set(visited_ids)
    collected_edges: dict[uuid.UUID, LineageEdge] = {}

    for _ in range(5):  # bounded depth prevents runaway graph expansion
        if not frontier:
            break
        edges = list(
            db.scalars(
                select(LineageEdge).where(
                    LineageEdge.organization_id == ctx.organization.id,
                    or_(
                        LineageEdge.source_node_id.in_(frontier),
                        LineageEdge.target_node_id.in_(frontier),
                    ),
                )
            ).all()
        )
        next_frontier: set[uuid.UUID] = set()
        for e in edges:
            collected_edges[e.id] = e
            for nid in (e.source_node_id, e.target_node_id):
                if nid not in visited_ids:
                    visited_ids.add(nid)
                    next_frontier.add(nid)
        frontier = next_frontier

    nodes = list(
        db.scalars(
            select(LineageNode).where(
                LineageNode.organization_id == ctx.organization.id,
                LineageNode.id.in_(visited_ids),
            )
        ).all()
    )
    return {
        "dataset_id": str(dataset_id),
        "nodes": [
            {
                "id": str(n.id),
                "node_type": n.node_type,
                "entity_id": str(n.entity_id),
                "label": n.label,
            }
            for n in nodes
        ],
        "edges": [
            {
                "id": str(e.id),
                "source": str(e.source_node_id),
                "target": str(e.target_node_id),
                "edge_type": e.edge_type,
                "metadata": e.metadata_json,
            }
            for e in collected_edges.values()
        ],
    }


@router.get("/lineage/graph", response_model=dict[str, Any])
def get_org_lineage_graph(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full tenant-scoped lineage graph for visualization."""
    nodes = list(
        db.scalars(
            select(LineageNode).where(LineageNode.organization_id == ctx.organization.id).limit(200)
        ).all()
    )
    edges = list(
        db.scalars(
            select(LineageEdge).where(LineageEdge.organization_id == ctx.organization.id).limit(500)
        ).all()
    )
    return {
        "nodes": [
            {
                "id": str(n.id),
                "node_type": n.node_type,
                "entity_id": str(n.entity_id),
                "label": n.label,
            }
            for n in nodes
        ],
        "edges": [
            {
                "id": str(e.id),
                "source": str(e.source_node_id),
                "target": str(e.target_node_id),
                "edge_type": e.edge_type,
                "metadata": e.metadata_json,
            }
            for e in edges
        ],
    }
