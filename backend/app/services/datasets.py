"""Dataset lifecycle, upload/download streaming, versioning, and sharing service."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthorizationError,
    BadRequestError,
    NotFoundError,
    PayloadTooLargeError,
)
from app.core.security import create_signed_download_token
from app.db.base import utcnow
from app.dependencies.auth import AuthContext
from app.models.datasets import (
    Dataset,
    DatasetColumn,
    DatasetFavorite,
    DatasetPermission,
    DatasetSchema,
    DatasetVersion,
    Folder,
)
from app.processing.readers import inspect_dataset_bytes, load_dataframe_from_bytes
from app.repositories.datasets import DatasetRepository
from app.schemas.datasets import (
    DatasetPreviewResponse,
    DatasetResponse,
    DatasetVersionCompareResponse,
    SignedDownloadResponse,
)
from app.storage.factory import get_storage_backend
from app.storage.ingestion import inspect_bytes_upload


class DatasetService:
    """Implements tenant-isolated dataset CRUD, uploads, versioning, and previews."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = DatasetRepository(db)
        self.storage = get_storage_backend(self.settings)

    def check_resource_access(
        self, dataset: Dataset, ctx: AuthContext, *, write: bool = False
    ) -> None:
        """Enforce visibility and dataset-level permission overrides inside the tenant."""
        if dataset.organization_id != ctx.organization.id:
            raise NotFoundError("Dataset not found.")
        if ctx.user.is_superadmin or ctx.role in ("org_admin", "data_admin"):
            return
        if dataset.owner_id == ctx.user.id:
            return
        perm = self.repo.get_permission(dataset.id, ctx.user.id, ctx.organization.id)
        if perm is not None:
            if perm.access_level == "deny":
                raise AuthorizationError("Access to this dataset has been explicitly denied.")
            if write and perm.access_level not in ("edit", "manage"):
                raise AuthorizationError("Write access to this dataset is denied.")
            return
        if dataset.visibility == "private":
            raise AuthorizationError("This dataset is private to its owner.")

    def serialize(
        self,
        dataset: Dataset,
        *,
        owner_names: dict[uuid.UUID, str] | None = None,
        favorite_ids: set[uuid.UUID] | None = None,
    ) -> DatasetResponse:
        owner_name = (owner_names or {}).get(dataset.owner_id)
        return DatasetResponse(
            id=dataset.id,
            organization_id=dataset.organization_id,
            owner_id=dataset.owner_id,
            owner_name=owner_name,
            folder_id=dataset.folder_id,
            name=dataset.name,
            description=dataset.description,
            file_format=dataset.file_format,
            file_size_bytes=dataset.file_size_bytes,
            row_count=dataset.row_count,
            column_count=dataset.column_count,
            current_version=dataset.current_version,
            current_version_id=dataset.current_version_id,
            validation_status=dataset.validation_status,
            quality_score=dataset.quality_score,
            classification=dataset.classification,
            visibility=dataset.visibility,
            is_archived=dataset.is_archived,
            is_synthetic=dataset.is_synthetic,
            access_count=dataset.access_count,
            is_favorite=dataset.id in (favorite_ids or set()),
            tags=sorted({dt.tag.name for dt in dataset.tags if dt.tag is not None}),
            last_accessed_at=dataset.last_accessed_at,
            created_at=dataset.created_at,
            updated_at=dataset.updated_at,
            deleted_at=dataset.deleted_at,
        )

    def create_dataset(
        self,
        ctx: AuthContext,
        *,
        name: str,
        description: str | None = None,
        folder_id: uuid.UUID | None = None,
        classification: str = "internal",
        visibility: str = "organization",
        tags: list[str] | None = None,
        is_synthetic: bool = False,
    ) -> Dataset:
        if folder_id is not None:
            folder = self.db.get(Folder, folder_id)
            if folder is None or folder.organization_id != ctx.organization.id:
                raise NotFoundError("Target folder not found.")
        dataset = Dataset(
            organization_id=ctx.organization.id,
            owner_id=ctx.user.id,
            folder_id=folder_id,
            name=name.strip(),
            description=description,
            classification=classification,
            visibility=visibility,
            is_synthetic=is_synthetic,
        )
        self.db.add(dataset)
        self.db.flush()
        if tags:
            self.repo.replace_tags(dataset, ctx.organization.id, tags)
        self.db.commit()
        refreshed = self.repo.get_by_id(dataset.id, ctx.organization.id)
        if refreshed is None:
            raise RuntimeError("Created dataset could not be reloaded.")
        return refreshed

    def ingest_bytes(
        self,
        dataset: Dataset,
        ctx: AuthContext,
        *,
        filename: str,
        data: bytes,
        change_summary: str | None = None,
        source_version_id: uuid.UUID | None = None,
    ) -> DatasetVersion:
        """Validate, quota-check, persist bytes to object storage, and create version snapshot."""
        self.check_resource_access(dataset, ctx, write=True)
        inspection = inspect_bytes_upload(
            filename,
            data,
            max_bytes=self.settings.max_upload_size_bytes,
            max_zip_uncompressed_bytes=self.settings.max_zip_uncompressed_bytes,
            max_zip_files=self.settings.max_zip_files,
        )

        # Enforce organization storage quota
        used = self.repo.org_storage_used(ctx.organization.id)
        if used + inspection.size_bytes > ctx.organization.storage_quota_bytes:
            raise PayloadTooLargeError("Upload exceeds organization storage quota.")

        next_version = dataset.current_version + 1
        version_id = uuid.uuid4()
        storage_key = (
            f"orgs/{ctx.organization.id}/datasets/{dataset.id}/"
            f"v{next_version}_{version_id.hex[:8]}.{inspection.file_format}"
        )
        self.storage.put_bytes(storage_key, data)

        row_count, col_count, columns, schema_hash = inspect_dataset_bytes(
            data, inspection.file_format
        )

        version = DatasetVersion(
            id=version_id,
            dataset_id=dataset.id,
            organization_id=ctx.organization.id,
            version_number=next_version,
            created_by_id=ctx.user.id,
            storage_key=storage_key,
            original_filename=inspection.safe_filename,
            file_format=inspection.file_format,
            file_size_bytes=inspection.size_bytes,
            checksum_sha256=inspection.checksum_sha256,
            row_count=row_count,
            column_count=col_count,
            schema_snapshot=columns,
            change_summary=change_summary or f"Uploaded version {next_version}",
            source_version_id=source_version_id,
        )
        self.db.add(version)
        self.db.flush()

        schema_record = DatasetSchema(
            dataset_id=dataset.id,
            version_id=version.id,
            organization_id=ctx.organization.id,
            schema_hash=schema_hash,
        )
        self.db.add(schema_record)
        self.db.flush()

        for col in columns:
            self.db.add(
                DatasetColumn(
                    schema_id=schema_record.id,
                    dataset_id=dataset.id,
                    name=str(col["name"])[:200],
                    position=int(col["position"]),
                    inferred_type=str(col["inferred_type"]),
                    nullable=bool(col["nullable"]),
                    classification=dataset.classification,
                    sample_values=list(col.get("sample_values", [])),
                )
            )

        dataset.current_version = next_version
        dataset.current_version_id = version.id
        dataset.storage_key = storage_key
        dataset.file_format = inspection.file_format
        dataset.file_size_bytes = inspection.size_bytes
        dataset.row_count = row_count
        dataset.column_count = col_count
        dataset.validation_status = "pending"
        self.db.commit()
        self.db.refresh(version)
        return version

    def get_preview(
        self, dataset: Dataset, ctx: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> DatasetPreviewResponse:
        self.check_resource_access(dataset, ctx, write=False)
        if not dataset.storage_key:
            return DatasetPreviewResponse(
                dataset_id=dataset.id,
                version_number=dataset.current_version,
                columns=[],
                rows=[],
                total_rows=0,
                returned_rows=0,
            )
        data = self.storage.read_bytes(dataset.storage_key)
        df = load_dataframe_from_bytes(data, dataset.file_format, max_rows=offset + limit)
        window = df.iloc[offset : offset + limit]
        records: list[dict[str, Any]] = []
        for row in window.to_dict(orient="records"):
            cleaned: dict[str, Any] = {}
            for k, v in row.items():
                if v != v:  # NaN check
                    cleaned[str(k)] = None
                elif hasattr(v, "isoformat"):
                    cleaned[str(k)] = v.isoformat()
                else:
                    cleaned[str(k)] = v
            records.append(cleaned)

        dataset.access_count += 1
        dataset.last_accessed_at = utcnow()
        self.db.commit()
        return DatasetPreviewResponse(
            dataset_id=dataset.id,
            version_number=dataset.current_version,
            columns=[str(c) for c in window.columns],
            rows=records,
            total_rows=dataset.row_count,
            returned_rows=len(records),
        )

    def create_download_link(
        self, dataset: Dataset, ctx: AuthContext, version_id: uuid.UUID | None = None
    ) -> SignedDownloadResponse:
        self.check_resource_access(dataset, ctx, write=False)
        target_vid = version_id or dataset.current_version_id
        if target_vid is None:
            raise BadRequestError("Dataset has no uploaded file versions yet.")
        version = self.repo.get_version(target_vid, dataset.id, ctx.organization.id)
        if version is None:
            raise NotFoundError("Dataset version not found.")
        token = create_signed_download_token(
            dataset.id,
            version.id,
            ctx.organization.id,
            ctx.user.id,
            settings=self.settings,
        )
        url = f"{self.settings.api_v1_prefix}/datasets/{dataset.id}/download?token={token}"
        return SignedDownloadResponse(
            dataset_id=dataset.id,
            version_number=version.version_number,
            download_url=url,
            expires_in_seconds=self.settings.signed_url_expire_seconds,
            filename=version.original_filename,
            checksum_sha256=version.checksum_sha256,
        )

    def compare_versions(
        self,
        dataset: Dataset,
        from_version_id: uuid.UUID,
        to_version_id: uuid.UUID,
        ctx: AuthContext,
    ) -> DatasetVersionCompareResponse:
        self.check_resource_access(dataset, ctx, write=False)
        v_from = self.repo.get_version(from_version_id, dataset.id, ctx.organization.id)
        v_to = self.repo.get_version(to_version_id, dataset.id, ctx.organization.id)
        if v_from is None or v_to is None:
            raise NotFoundError("One or both dataset versions were not found.")

        cols_from = {str(c["name"]): str(c["inferred_type"]) for c in v_from.schema_snapshot}
        cols_to = {str(c["name"]): str(c["inferred_type"]) for c in v_to.schema_snapshot}
        added = sorted(set(cols_to) - set(cols_from))
        removed = sorted(set(cols_from) - set(cols_to))
        type_changes = [
            {"column": col, "from_type": cols_from[col], "to_type": cols_to[col]}
            for col in sorted(set(cols_from) & set(cols_to))
            if cols_from[col] != cols_to[col]
        ]
        row_delta = (
            (v_to.row_count - v_from.row_count)
            if v_to.row_count is not None and v_from.row_count is not None
            else None
        )
        return DatasetVersionCompareResponse(
            dataset_id=dataset.id,
            from_version=v_from.version_number,
            to_version=v_to.version_number,
            row_delta=row_delta,
            size_delta_bytes=v_to.file_size_bytes - v_from.file_size_bytes,
            added_columns=added,
            removed_columns=removed,
            type_changes=type_changes,
            checksum_changed=v_from.checksum_sha256 != v_to.checksum_sha256,
        )

    def restore_version(
        self, dataset: Dataset, version_id: uuid.UUID, ctx: AuthContext
    ) -> DatasetVersion:
        self.check_resource_access(dataset, ctx, write=True)
        target = self.repo.get_version(version_id, dataset.id, ctx.organization.id)
        if target is None:
            raise NotFoundError("Dataset version not found.")
        raw = self.storage.read_bytes(target.storage_key)
        return self.ingest_bytes(
            dataset,
            ctx,
            filename=target.original_filename,
            data=raw,
            change_summary=f"Restored from version {target.version_number}",
            source_version_id=target.id,
        )

    def duplicate_dataset(self, dataset: Dataset, ctx: AuthContext, new_name: str) -> Dataset:
        self.check_resource_access(dataset, ctx, write=False)
        clone = self.create_dataset(
            ctx,
            name=new_name,
            description=dataset.description,
            folder_id=dataset.folder_id,
            classification=dataset.classification,
            visibility=dataset.visibility,
            tags=[dt.tag.name for dt in dataset.tags if dt.tag is not None],
            is_synthetic=dataset.is_synthetic,
        )
        if dataset.storage_key and dataset.current_version_id:
            ver = self.repo.get_version(dataset.current_version_id, dataset.id, ctx.organization.id)
            if ver is not None:
                raw = self.storage.read_bytes(ver.storage_key)
                self.ingest_bytes(
                    clone,
                    ctx,
                    filename=ver.original_filename,
                    data=raw,
                    change_summary=f"Duplicated from dataset {dataset.name} v{ver.version_number}",
                )
        refreshed = self.repo.get_by_id(clone.id, ctx.organization.id)
        return refreshed or clone

    def toggle_favorite(self, dataset: Dataset, ctx: AuthContext) -> bool:
        existing = self.db.get(DatasetFavorite, (ctx.user.id, dataset.id))
        if existing is not None:
            self.db.delete(existing)
            self.db.commit()
            return False
        self.db.add(DatasetFavorite(user_id=ctx.user.id, dataset_id=dataset.id))
        self.db.commit()
        return True

    def set_permission(
        self, dataset: Dataset, ctx: AuthContext, user_id: uuid.UUID, access_level: str
    ) -> DatasetPermission:
        existing = self.repo.get_permission(dataset.id, user_id, ctx.organization.id)
        if existing is None:
            existing = DatasetPermission(
                dataset_id=dataset.id,
                organization_id=ctx.organization.id,
                user_id=user_id,
                access_level=access_level,
            )
            self.db.add(existing)
        else:
            existing.access_level = access_level
        self.db.commit()
        self.db.refresh(existing)
        return existing
