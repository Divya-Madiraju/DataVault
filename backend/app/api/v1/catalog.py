"""Centralized data catalog, metadata search, data dictionary, and discovery endpoints."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundError
from app.core.rbac import PermissionCode
from app.db.session import get_db
from app.dependencies.auth import AuthContext, require_permissions
from app.models.datasets import Dataset, DatasetColumn, DatasetSchema, DatasetTag, Tag
from app.repositories.datasets import DatasetRepository
from app.schemas.common import PaginatedResponse
from app.schemas.datasets import DatasetColumnResponse, DatasetResponse, TagResponse
from app.services.datasets import DatasetService

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/search", response_model=PaginatedResponse[DatasetResponse])
def search_catalog(
    q: str | None = Query(default=None, max_length=200),
    file_format: str | None = Query(default=None, max_length=16),
    classification: str | None = Query(default=None, max_length=32),
    tag: str | None = Query(default=None, max_length=64),
    owner_id: uuid.UUID | None = Query(default=None),
    min_quality: float | None = Query(default=None, ge=0.0, le=100.0),
    updated_after: datetime | None = Query(default=None),
    mode: str = Query(default="all", pattern=r"^(all|recent|popular|favorites)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DatasetResponse]:
    """Faceted metadata search across authorized datasets in the active tenant."""
    stmt = select(Dataset).where(
        Dataset.organization_id == ctx.organization.id,
        Dataset.deleted_at.is_(None),
        Dataset.is_archived.is_(False),
    )
    count_stmt = select(func.count(func.distinct(Dataset.id))).where(
        Dataset.organization_id == ctx.organization.id,
        Dataset.deleted_at.is_(None),
        Dataset.is_archived.is_(False),
    )

    if q:
        pattern = f"%{q.strip()}%"
        col_match = select(DatasetColumn.dataset_id).where(
            or_(
                DatasetColumn.name.ilike(pattern),
                DatasetColumn.description.ilike(pattern),
            )
        )
        cond = or_(
            Dataset.name.ilike(pattern),
            Dataset.description.ilike(pattern),
            Dataset.id.in_(col_match),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if file_format:
        stmt = stmt.where(Dataset.file_format == file_format.lower())
        count_stmt = count_stmt.where(Dataset.file_format == file_format.lower())
    if classification:
        stmt = stmt.where(Dataset.classification == classification.lower())
        count_stmt = count_stmt.where(Dataset.classification == classification.lower())
    if owner_id is not None:
        stmt = stmt.where(Dataset.owner_id == owner_id)
        count_stmt = count_stmt.where(Dataset.owner_id == owner_id)
    if min_quality is not None:
        stmt = stmt.where(Dataset.quality_score >= min_quality)
        count_stmt = count_stmt.where(Dataset.quality_score >= min_quality)
    if updated_after is not None:
        stmt = stmt.where(Dataset.updated_at >= updated_after)
        count_stmt = count_stmt.where(Dataset.updated_at >= updated_after)
    if tag:
        tag_sub = (
            select(DatasetTag.dataset_id)
            .join(Tag, Tag.id == DatasetTag.tag_id)
            .where(
                Tag.organization_id == ctx.organization.id,
                func.lower(Tag.name) == tag.strip().lower(),
            )
        )
        stmt = stmt.where(Dataset.id.in_(tag_sub))
        count_stmt = count_stmt.where(Dataset.id.in_(tag_sub))

    if mode == "favorites":
        repo = DatasetRepository(db)
        fav_sub = select(Dataset.id).where(
            Dataset.id.in_(
                repo.get_favorite_ids(
                    ctx.user.id,
                    list(
                        db.scalars(
                            select(Dataset.id).where(Dataset.organization_id == ctx.organization.id)
                        ).all()
                    ),
                )
            )
        )
        stmt = stmt.where(Dataset.id.in_(fav_sub))
        count_stmt = count_stmt.where(Dataset.id.in_(fav_sub))

    total = int(db.scalar(count_stmt) or 0)
    order: Any
    if mode == "popular":
        order = Dataset.access_count.desc()
    elif mode == "recent":
        order = Dataset.last_accessed_at.desc().nulls_last()
    else:
        order = Dataset.updated_at.desc()

    items = list(
        db.scalars(
            stmt.options(joinedload(Dataset.tags).joinedload(DatasetTag.tag))
            .order_by(order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    ds_repo = DatasetRepository(db)
    svc = DatasetService(db)
    owners = ds_repo.get_owner_names({d.owner_id for d in items})
    favs = ds_repo.get_favorite_ids(ctx.user.id, [d.id for d in items])
    serialized = [svc.serialize(d, owner_names=owners, favorite_ids=favs) for d in items]
    return PaginatedResponse.create(items=serialized, total=total, page=page, page_size=page_size)


@router.get("/tags", response_model=list[TagResponse])
def list_catalog_tags(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[TagResponse]:
    tags = DatasetRepository(db).list_tags(ctx.organization.id)
    return [TagResponse.model_validate(t) for t in tags]


@router.get("/metadata/{dataset_id}", response_model=dict[str, Any])
def get_catalog_metadata(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full dataset metadata, schema dictionary, and related datasets sharing tags."""
    ds_repo = DatasetRepository(db)
    ds = ds_repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db)
    svc.check_resource_access(ds, ctx, write=False)

    columns: list[dict[str, Any]] = []
    if ds.current_version_id is not None:
        schema = ds_repo.get_schema_for_version(ds.current_version_id, ctx.organization.id)
        if schema is not None:
            columns = [
                DatasetColumnResponse.model_validate(c).model_dump(mode="json")
                for c in sorted(schema.columns, key=lambda c: c.position)
            ]

    tag_ids = [dt.tag_id for dt in ds.tags]
    related: list[dict[str, Any]] = []
    if tag_ids:
        rel_ids = list(
            db.scalars(
                select(DatasetTag.dataset_id)
                .join(Dataset, Dataset.id == DatasetTag.dataset_id)
                .where(
                    DatasetTag.tag_id.in_(tag_ids),
                    DatasetTag.dataset_id != ds.id,
                    Dataset.organization_id == ctx.organization.id,
                    Dataset.deleted_at.is_(None),
                )
                .distinct()
                .limit(6)
            ).all()
        )
        for rid in rel_ids:
            rds = ds_repo.get_by_id(rid, ctx.organization.id)
            if rds is not None:
                related.append(
                    {"id": str(rds.id), "name": rds.name, "file_format": rds.file_format}
                )

    owners = ds_repo.get_owner_names({ds.owner_id})
    return {
        "dataset": svc.serialize(ds, owner_names=owners).model_dump(mode="json"),
        "columns": columns,
        "related_datasets": related,
    }


@router.get("/dictionary", response_model=list[dict[str, Any]])
def search_data_dictionary(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Search column definitions across all active datasets inside the tenant."""
    stmt = (
        select(DatasetColumn, Dataset.name)
        .join(DatasetSchema, DatasetSchema.id == DatasetColumn.schema_id)
        .join(Dataset, Dataset.id == DatasetColumn.dataset_id)
        .where(
            Dataset.organization_id == ctx.organization.id,
            Dataset.deleted_at.is_(None),
            DatasetSchema.version_id == Dataset.current_version_id,
        )
    )
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(DatasetColumn.name.ilike(pat), DatasetColumn.description.ilike(pat)))
    rows = db.execute(stmt.order_by(DatasetColumn.name.asc()).limit(limit)).all()
    return [
        {
            "column_id": str(col.id),
            "dataset_id": str(col.dataset_id),
            "dataset_name": ds_name,
            "name": col.name,
            "inferred_type": col.inferred_type,
            "nullable": col.nullable,
            "description": col.description,
            "classification": col.classification,
            "is_pii_candidate": col.is_pii_candidate,
        }
        for col, ds_name in rows
    ]
