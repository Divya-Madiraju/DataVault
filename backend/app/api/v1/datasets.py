"""REST API endpoints for dataset lifecycle, uploads, downloads, versions, and sharing."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
)
from app.core.rbac import PermissionCode
from app.core.security import decode_jwt_token
from app.db.base import utcnow
from app.db.session import get_db
from app.dependencies.auth import (
    AuthContext,
    get_app_settings,
    get_auth_context,
    require_permissions,
)
from app.models.datasets import Dataset, DatasetTag, Folder, Tag
from app.processing.exporters import export_dataframe, safe_export_filename
from app.processing.readers import load_dataframe_from_bytes
from app.repositories.datasets import DatasetRepository
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.datasets import (
    CreateDatasetRequest,
    CreateFolderRequest,
    CreateTagRequest,
    DatasetColumnResponse,
    DatasetPermissionRequest,
    DatasetPermissionResponse,
    DatasetPreviewResponse,
    DatasetResponse,
    DatasetSchemaResponse,
    DatasetVersionCompareResponse,
    DatasetVersionResponse,
    FolderResponse,
    SignedDownloadResponse,
    TagResponse,
    UpdateColumnMetadataRequest,
    UpdateDatasetRequest,
    UpdateFolderRequest,
    UpdateTagRequest,
)
from app.services.audit import record_audit_event
from app.services.datasets import DatasetService
from app.storage.factory import get_storage_backend

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _get_dataset_or_404(
    db: Session, dataset_id: uuid.UUID, org_id: uuid.UUID, *, include_deleted: bool = False
) -> object:
    ds = DatasetRepository(db).get_by_id(dataset_id, org_id, include_deleted=include_deleted)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    return ds


@router.get("/folders", response_model=list[FolderResponse])
def list_folders(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[FolderResponse]:
    folders = DatasetRepository(db).list_folders(ctx.organization.id)
    return [FolderResponse.model_validate(f) for f in folders]


@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    body: CreateFolderRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_CREATE)),
    db: Session = Depends(get_db),
) -> FolderResponse:
    folder = Folder(
        organization_id=ctx.organization.id,
        parent_id=body.parent_id,
        name=body.name.strip(),
        description=body.description,
        created_by_id=ctx.user.id,
    )
    db.add(folder)
    try:
        db.flush()
    except Exception as exc:
        db.rollback()
        raise ConflictError("Folder with this name already exists in parent.") from exc
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="folder.created",
        resource_type="folder",
        resource_id=str(folder.id),
        details={"name": folder.name},
        commit=False,
    )
    db.commit()
    db.refresh(folder)
    return FolderResponse.model_validate(folder)


@router.patch("/folders/{folder_id}", response_model=FolderResponse)
def update_folder(
    folder_id: uuid.UUID,
    body: UpdateFolderRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_MODIFY)),
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Rename or reparent a folder while preventing ancestor cycles."""
    folder = db.get(Folder, folder_id)
    if folder is None or folder.organization_id != ctx.organization.id:
        raise NotFoundError("Folder not found.")
    if "parent_id" in body.model_fields_set and body.parent_id is not None:
        if body.parent_id == folder.id:
            raise BadRequestError("A folder cannot be its own parent.")
        cursor_id: uuid.UUID | None = body.parent_id
        seen: set[uuid.UUID] = {folder.id}
        while cursor_id is not None:
            if cursor_id in seen:
                raise BadRequestError("Folder reparenting would create a cycle.")
            seen.add(cursor_id)
            parent = db.get(Folder, cursor_id)
            if parent is None or parent.organization_id != ctx.organization.id:
                raise NotFoundError("Parent folder not found.")
            cursor_id = parent.parent_id
        folder.parent_id = body.parent_id
    elif "parent_id" in body.model_fields_set:
        folder.parent_id = None
    if body.name is not None:
        folder.name = body.name.strip()
    if "description" in body.model_fields_set:
        folder.description = body.description
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="folder.updated",
        resource_type="folder",
        resource_id=str(folder.id),
        details={"fields": sorted(body.model_fields_set)},
        commit=False,
    )
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise ConflictError("Folder with this name already exists in parent.") from exc
    db.refresh(folder)
    return FolderResponse.model_validate(folder)


@router.delete("/folders/{folder_id}", response_model=MessageResponse)
def delete_folder(
    folder_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a folder and detach child datasets/subfolders without deleting data."""
    folder = db.get(Folder, folder_id)
    if folder is None or folder.organization_id != ctx.organization.id:
        raise NotFoundError("Folder not found.")
    from sqlalchemy import update

    db.execute(
        update(Dataset)
        .where(Dataset.folder_id == folder_id, Dataset.organization_id == ctx.organization.id)
        .values(folder_id=None)
    )
    db.execute(
        update(Folder)
        .where(Folder.parent_id == folder_id, Folder.organization_id == ctx.organization.id)
        .values(parent_id=folder.parent_id)
    )
    name = folder.name
    db.delete(folder)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="folder.deleted",
        resource_type="folder",
        resource_id=str(folder_id),
        details={"name": name},
        commit=False,
    )
    db.commit()
    return MessageResponse(message="Folder deleted; datasets moved to root.")


@router.get("/tags", response_model=list[TagResponse])
def list_tags(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[TagResponse]:
    tags = DatasetRepository(db).list_tags(ctx.organization.id)
    return [TagResponse.model_validate(t) for t in tags]


@router.post("/tags", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
def create_tag(
    body: CreateTagRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_MODIFY)),
    db: Session = Depends(get_db),
) -> TagResponse:
    tag = DatasetRepository(db).get_or_create_tag(ctx.organization.id, body.name)
    tag.color = body.color
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="tag.created",
        resource_type="tag",
        resource_id=str(tag.id),
        details={"name": tag.name},
        commit=False,
    )
    db.commit()
    db.refresh(tag)
    return TagResponse.model_validate(tag)


@router.patch("/tags/{tag_id}", response_model=TagResponse)
def update_tag(
    tag_id: uuid.UUID,
    body: UpdateTagRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_MODIFY)),
    db: Session = Depends(get_db),
) -> TagResponse:
    """Rename or recolor an organization tag while enforcing uniqueness."""
    tag = db.get(Tag, tag_id)
    if tag is None or tag.organization_id != ctx.organization.id:
        raise NotFoundError("Tag not found.")
    if body.name is not None:
        cleaned = body.name.strip().lower()[:64]
        if not cleaned:
            raise BadRequestError("Tag name cannot be blank.")
        tag.name = cleaned
    if body.color is not None:
        tag.color = body.color
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="tag.updated",
        resource_type="tag",
        resource_id=str(tag.id),
        details={"fields": sorted(body.model_fields_set)},
        commit=False,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Tag with this name already exists.") from exc
    db.refresh(tag)
    return TagResponse.model_validate(tag)


@router.delete("/tags/{tag_id}", response_model=MessageResponse)
def delete_tag(
    tag_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an organization tag and detach it from all datasets."""
    tag = db.get(Tag, tag_id)
    if tag is None or tag.organization_id != ctx.organization.id:
        raise NotFoundError("Tag not found.")
    name = tag.name
    db.execute(delete(DatasetTag).where(DatasetTag.tag_id == tag_id))
    db.delete(tag)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="tag.deleted",
        resource_type="tag",
        resource_id=str(tag_id),
        details={"name": name},
        commit=False,
    )
    db.commit()
    return MessageResponse(message="Tag deleted and detached from datasets.")


@router.post("", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
def create_dataset(
    body: CreateDatasetRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_CREATE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    svc = DatasetService(db, settings)
    ds = svc.create_dataset(
        ctx,
        name=body.name,
        description=body.description,
        folder_id=body.folder_id,
        classification=body.classification,
        visibility=body.visibility,
        tags=body.tags,
        is_synthetic=body.is_synthetic,
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.created",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"name": ds.name, "classification": ds.classification},
    )
    return svc.serialize(ds, owner_names={ctx.user.id: ctx.user.full_name})


@router.get("", response_model=PaginatedResponse[DatasetResponse])
def list_datasets(
    search: str | None = Query(default=None, max_length=200),
    file_format: str | None = Query(default=None, max_length=16),
    classification: str | None = Query(default=None, max_length=32),
    validation_status: str | None = Query(default=None, max_length=32),
    folder_id: uuid.UUID | None = Query(default=None),
    tag: str | None = Query(default=None, max_length=64),
    include_archived: bool = Query(default=False),
    only_archived: bool = Query(default=False),
    only_deleted: bool = Query(default=False),
    favorites_only: bool = Query(default=False),
    sort_by: str = Query(default="updated_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PaginatedResponse[DatasetResponse]:
    repo = DatasetRepository(db)
    svc = DatasetService(db, settings)
    items, total = repo.list_datasets(
        ctx.organization.id,
        search=search,
        file_format=file_format,
        classification=classification,
        validation_status=validation_status,
        folder_id=folder_id,
        tag_name=tag,
        include_archived=include_archived,
        only_archived=only_archived,
        only_deleted=only_deleted,
        favorite_user_id=ctx.user.id if favorites_only else None,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    owner_names = repo.get_owner_names({d.owner_id for d in items})
    fav_ids = repo.get_favorite_ids(ctx.user.id, [d.id for d in items])
    serialized = [svc.serialize(d, owner_names=owner_names, favorite_ids=fav_ids) for d in items]
    return PaginatedResponse.create(items=serialized, total=total, page=page, page_size=page_size)


@router.get("/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db, settings)
    svc.check_resource_access(ds, ctx, write=False)
    owner_names = repo.get_owner_names({ds.owner_id})
    fav_ids = repo.get_favorite_ids(ctx.user.id, [ds.id])
    return svc.serialize(ds, owner_names=owner_names, favorite_ids=fav_ids)


@router.patch("/{dataset_id}", response_model=DatasetResponse)
def update_dataset(
    dataset_id: uuid.UUID,
    body: UpdateDatasetRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_MODIFY)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db, settings)
    svc.check_resource_access(ds, ctx, write=True)
    if body.name is not None:
        ds.name = body.name.strip()
    if body.description is not None:
        ds.description = body.description
    if body.folder_id is not None:
        ds.folder_id = body.folder_id
    if body.classification is not None:
        ds.classification = body.classification
    if body.visibility is not None:
        ds.visibility = body.visibility
    if body.tags is not None:
        repo.replace_tags(ds, ctx.organization.id, body.tags)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.updated",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"fields": sorted(body.model_fields_set)},
        commit=False,
    )
    db.commit()
    refreshed = repo.get_by_id(dataset_id, ctx.organization.id)
    if refreshed is None:
        raise NotFoundError("Dataset not found.")
    return svc.serialize(refreshed, owner_names=repo.get_owner_names({refreshed.owner_id}))


@router.delete("/{dataset_id}", response_model=MessageResponse)
def delete_dataset(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> MessageResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=True)
    ds.deleted_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.deleted",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"name": ds.name, "soft_delete": True},
        commit=False,
    )
    db.commit()
    return MessageResponse(message="Dataset moved to trash (soft-deleted).")


@router.post("/{dataset_id}/restore", response_model=DatasetResponse)
def restore_deleted_dataset(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id, include_deleted=True)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db, settings)
    ds.deleted_at = None
    ds.is_archived = False
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.restored",
        resource_type="dataset",
        resource_id=str(ds.id),
        commit=False,
    )
    db.commit()
    return svc.serialize(ds, owner_names=repo.get_owner_names({ds.owner_id}))


@router.post("/{dataset_id}/archive", response_model=DatasetResponse)
def archive_dataset(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    ds.is_archived = True
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.archived",
        resource_type="dataset",
        resource_id=str(ds.id),
        commit=False,
    )
    db.commit()
    return DatasetService(db, settings).serialize(ds)


@router.post("/{dataset_id}/unarchive", response_model=DatasetResponse)
def unarchive_dataset(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_DELETE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    ds.is_archived = False
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.unarchived",
        resource_type="dataset",
        resource_id=str(ds.id),
        commit=False,
    )
    db.commit()
    return DatasetService(db, settings).serialize(ds)


@router.post("/{dataset_id}/duplicate", response_model=DatasetResponse)
def duplicate_dataset(
    dataset_id: uuid.UUID,
    new_name: str = Query(min_length=1, max_length=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_CREATE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db, settings)
    clone = svc.duplicate_dataset(ds, ctx, new_name)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.duplicated",
        resource_type="dataset",
        resource_id=str(clone.id),
        details={"source_dataset_id": str(ds.id), "new_name": new_name},
    )
    return svc.serialize(clone, owner_names={ctx.user.id: ctx.user.full_name})


@router.post("/{dataset_id}/favorite", response_model=dict[str, bool])
def toggle_favorite(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, bool]:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    svc = DatasetService(db, settings)
    svc.check_resource_access(ds, ctx, write=False)
    is_fav = svc.toggle_favorite(ds, ctx)
    return {"is_favorite": is_fav}


@router.post(
    "/{dataset_id}/upload",
    response_model=DatasetVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset_file(
    dataset_id: uuid.UUID,
    file: UploadFile = File(...),
    change_summary: str | None = Form(default=None),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_UPLOAD)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(settings.upload_chunk_size_bytes)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.max_upload_size_bytes:
            raise PayloadTooLargeError("Upload exceeds configured maximum file size.")
        chunks.append(chunk)
    raw = b"".join(chunks)

    ver = DatasetService(db, settings).ingest_bytes(
        ds,
        ctx,
        filename=file.filename or "upload.csv",
        data=raw,
        change_summary=change_summary,
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.uploaded",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={
            "version_number": ver.version_number,
            "file_size_bytes": ver.file_size_bytes,
            "file_format": ver.file_format,
        },
    )
    return DatasetVersionResponse.model_validate(ver)


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset(
    dataset_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetPreviewResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    return DatasetService(db, settings).get_preview(ds, ctx, limit=limit, offset=offset)


@router.get("/{dataset_id}/download-link", response_model=SignedDownloadResponse)
def get_signed_download_link(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_EXPORT)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SignedDownloadResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    link = DatasetService(db, settings).create_download_link(ds, ctx, version_id=version_id)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.download_link_created",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"version_id": str(version_id) if version_id else "current"},
    )
    return link


@router.get("/{dataset_id}/export")
def export_dataset(
    dataset_id: uuid.UUID,
    fmt: str = Query(default="csv", max_length=16),
    max_rows: int = Query(default=50_000, ge=1, le=200_000),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_EXPORT)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> StreamingResponse:
    """Export the active dataset version in CSV, JSON, JSONL, XLSX, or Parquet format."""
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    if not ds.storage_key:
        raise BadRequestError("Upload a dataset file before exporting.")
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=max_rows)
    payload, media_type, ext = export_dataframe(df, fmt)
    filename = safe_export_filename(ds.name, ext)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.exported",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"format": ext, "rows_exported": len(df), "bytes": len(payload)},
    )
    return StreamingResponse(
        iter([payload]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{dataset_id}/download")
def download_dataset(
    dataset_id: uuid.UUID,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> StreamingResponse:
    """Stream a dataset version authorized by a short-lived signed download token."""
    if not token:
        raise AuthenticationError("Missing signed download token.")
    claims = decode_jwt_token(token, expected_type="download", settings=settings)
    if claims.get("dataset_id") != str(dataset_id):
        raise AuthenticationError("Download token does not match requested dataset.")
    org_id = uuid.UUID(str(claims["org_id"]))
    ver_id = uuid.UUID(str(claims["version_id"]))
    ver = DatasetRepository(db).get_version(ver_id, dataset_id, org_id)
    if ver is None:
        raise NotFoundError("Dataset version not found.")
    actor_id = uuid.UUID(str(claims["sub"])) if claims.get("sub") else None
    record_audit_event(
        db,
        organization_id=org_id,
        actor_id=actor_id,
        actor_email=None,
        action="dataset.downloaded",
        resource_type="dataset",
        resource_id=str(dataset_id),
        details={"version_id": str(ver_id), "file_size_bytes": ver.file_size_bytes},
    )
    storage = get_storage_backend(settings)
    headers = {
        "Content-Disposition": f'attachment; filename="{ver.original_filename}"',
        "X-Checksum-SHA256": ver.checksum_sha256,
    }
    return StreamingResponse(
        storage.iter_chunks(ver.storage_key),
        media_type="application/octet-stream",
        headers=headers,
    )


@router.get("/{dataset_id}/schema", response_model=DatasetSchemaResponse)
def get_dataset_schema(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetSchemaResponse:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    target_vid = version_id or ds.current_version_id
    if target_vid is None:
        raise NotFoundError("No schema available; upload a dataset file first.")
    schema = repo.get_schema_for_version(target_vid, ctx.organization.id)
    if schema is None:
        raise NotFoundError("Schema not found for version.")
    cols = sorted(schema.columns, key=lambda c: c.position)
    return DatasetSchemaResponse(
        id=schema.id,
        dataset_id=schema.dataset_id,
        version_id=schema.version_id,
        schema_hash=schema.schema_hash,
        columns=[DatasetColumnResponse.model_validate(c) for c in cols],
    )


@router.patch("/{dataset_id}/columns/{column_id}", response_model=DatasetColumnResponse)
def update_column_metadata(
    dataset_id: uuid.UUID,
    column_id: uuid.UUID,
    body: UpdateColumnMetadataRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.SCHEMA_MODIFY)),
    db: Session = Depends(get_db),
) -> DatasetColumnResponse:
    col = DatasetRepository(db).get_column(column_id, dataset_id, ctx.organization.id)
    if col is None:
        raise NotFoundError("Column not found.")
    if body.description is not None:
        col.description = body.description
    if body.classification is not None:
        col.classification = body.classification
    if body.is_pii_candidate is not None:
        col.is_pii_candidate = body.is_pii_candidate
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.column_updated",
        resource_type="dataset_column",
        resource_id=str(column_id),
        details={"dataset_id": str(dataset_id), "column_name": col.name},
        commit=False,
    )
    db.commit()
    db.refresh(col)
    return DatasetColumnResponse.model_validate(col)


@router.get("/{dataset_id}/versions", response_model=list[DatasetVersionResponse])
def list_versions(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[DatasetVersionResponse]:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    return [
        DatasetVersionResponse.model_validate(v)
        for v in repo.list_versions(dataset_id, ctx.organization.id)
    ]


@router.get("/{dataset_id}/versions/compare", response_model=DatasetVersionCompareResponse)
def compare_versions(
    dataset_id: uuid.UUID,
    from_version_id: uuid.UUID = Query(...),
    to_version_id: uuid.UUID = Query(...),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionCompareResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    return DatasetService(db, settings).compare_versions(ds, from_version_id, to_version_id, ctx)


@router.post("/{dataset_id}/restore/{version_id}", response_model=DatasetVersionResponse)
def restore_dataset_version(
    dataset_id: uuid.UUID,
    version_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_UPLOAD)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    ver = DatasetService(db, settings).restore_version(ds, version_id, ctx)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.version_restored",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"restored_from_version_id": str(version_id), "new_version": ver.version_number},
    )
    return DatasetVersionResponse.model_validate(ver)


@router.get("/{dataset_id}/permissions", response_model=list[DatasetPermissionResponse])
def list_dataset_permissions(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_SHARE)),
    db: Session = Depends(get_db),
) -> list[DatasetPermissionResponse]:
    repo = DatasetRepository(db)
    ds = repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    return [
        DatasetPermissionResponse.model_validate(p)
        for p in repo.list_permissions(dataset_id, ctx.organization.id)
    ]


@router.put("/{dataset_id}/permissions", response_model=DatasetPermissionResponse)
def upsert_dataset_permission(
    dataset_id: uuid.UUID,
    body: DatasetPermissionRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_SHARE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetPermissionResponse:
    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    perm = DatasetService(db, settings).set_permission(ds, ctx, body.user_id, body.access_level)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="dataset.permission_updated",
        resource_type="dataset",
        resource_id=str(ds.id),
        details={"target_user_id": str(body.user_id), "access_level": body.access_level},
    )
    return DatasetPermissionResponse.model_validate(perm)
