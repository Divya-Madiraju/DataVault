"""Tenant-scoped SQLAlchemy repositories for datasets, versions, folders, and tags."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.datasets import (
    Dataset,
    DatasetColumn,
    DatasetFavorite,
    DatasetPermission,
    DatasetSchema,
    DatasetTag,
    DatasetVersion,
    Folder,
    Tag,
)
from app.models.identity import User


class DatasetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(
        self,
        dataset_id: uuid.UUID,
        organization_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Dataset | None:
        stmt = (
            select(Dataset)
            .options(joinedload(Dataset.tags).joinedload(DatasetTag.tag))
            .where(Dataset.id == dataset_id, Dataset.organization_id == organization_id)
        )
        if not include_deleted:
            stmt = stmt.where(Dataset.deleted_at.is_(None))
        return self.db.scalar(stmt)

    def org_storage_used(self, organization_id: uuid.UUID) -> int:
        used = self.db.scalar(
            select(func.coalesce(func.sum(DatasetVersion.file_size_bytes), 0)).where(
                DatasetVersion.organization_id == organization_id
            )
        )
        return int(used or 0)

    def list_datasets(
        self,
        organization_id: uuid.UUID,
        *,
        search: str | None = None,
        file_format: str | None = None,
        classification: str | None = None,
        validation_status: str | None = None,
        folder_id: uuid.UUID | None = None,
        tag_name: str | None = None,
        owner_id: uuid.UUID | None = None,
        include_archived: bool = False,
        only_archived: bool = False,
        only_deleted: bool = False,
        favorite_user_id: uuid.UUID | None = None,
        sort_by: str = "updated_at",
        sort_dir: str = "desc",
        offset: int = 0,
        limit: int = 25,
    ) -> tuple[list[Dataset], int]:
        stmt = select(Dataset).where(Dataset.organization_id == organization_id)
        count_stmt = select(func.count(func.distinct(Dataset.id))).where(
            Dataset.organization_id == organization_id
        )

        if only_deleted:
            stmt = stmt.where(Dataset.deleted_at.is_not(None))
            count_stmt = count_stmt.where(Dataset.deleted_at.is_not(None))
        else:
            stmt = stmt.where(Dataset.deleted_at.is_(None))
            count_stmt = count_stmt.where(Dataset.deleted_at.is_(None))

        if only_archived:
            stmt = stmt.where(Dataset.is_archived.is_(True))
            count_stmt = count_stmt.where(Dataset.is_archived.is_(True))
        elif not include_archived and not only_deleted:
            stmt = stmt.where(Dataset.is_archived.is_(False))
            count_stmt = count_stmt.where(Dataset.is_archived.is_(False))

        if search:
            pattern = f"%{search.strip()}%"
            cond = or_(Dataset.name.ilike(pattern), Dataset.description.ilike(pattern))
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)
        if file_format:
            stmt = stmt.where(Dataset.file_format == file_format.lower())
            count_stmt = count_stmt.where(Dataset.file_format == file_format.lower())
        if classification:
            stmt = stmt.where(Dataset.classification == classification.lower())
            count_stmt = count_stmt.where(Dataset.classification == classification.lower())
        if validation_status:
            stmt = stmt.where(Dataset.validation_status == validation_status.lower())
            count_stmt = count_stmt.where(Dataset.validation_status == validation_status.lower())
        if folder_id is not None:
            stmt = stmt.where(Dataset.folder_id == folder_id)
            count_stmt = count_stmt.where(Dataset.folder_id == folder_id)
        if owner_id is not None:
            stmt = stmt.where(Dataset.owner_id == owner_id)
            count_stmt = count_stmt.where(Dataset.owner_id == owner_id)
        if tag_name:
            tag_sub = (
                select(DatasetTag.dataset_id)
                .join(Tag, Tag.id == DatasetTag.tag_id)
                .where(
                    Tag.organization_id == organization_id,
                    func.lower(Tag.name) == tag_name.strip().lower(),
                )
            )
            stmt = stmt.where(Dataset.id.in_(tag_sub))
            count_stmt = count_stmt.where(Dataset.id.in_(tag_sub))
        if favorite_user_id is not None:
            fav_sub = select(DatasetFavorite.dataset_id).where(
                DatasetFavorite.user_id == favorite_user_id
            )
            stmt = stmt.where(Dataset.id.in_(fav_sub))
            count_stmt = count_stmt.where(Dataset.id.in_(fav_sub))

        total = int(self.db.scalar(count_stmt) or 0)
        sort_col = {
            "name": Dataset.name,
            "created_at": Dataset.created_at,
            "updated_at": Dataset.updated_at,
            "file_size_bytes": Dataset.file_size_bytes,
            "row_count": Dataset.row_count,
            "quality_score": Dataset.quality_score,
            "access_count": Dataset.access_count,
        }.get(sort_by, Dataset.updated_at)
        order_expr = sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()
        items = list(
            self.db.scalars(
                stmt.options(joinedload(Dataset.tags).joinedload(DatasetTag.tag))
                .order_by(order_expr)
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        return items, total

    def get_owner_names(self, owner_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not owner_ids:
            return {}
        rows = self.db.execute(
            select(User.id, User.full_name).where(User.id.in_(owner_ids))
        ).all()
        return {r[0]: r[1] for r in rows}

    def get_favorite_ids(self, user_id: uuid.UUID, dataset_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        if not dataset_ids:
            return set()
        return set(
            self.db.scalars(
                select(DatasetFavorite.dataset_id).where(
                    DatasetFavorite.user_id == user_id,
                    DatasetFavorite.dataset_id.in_(dataset_ids),
                )
            ).all()
        )

    def get_or_create_tag(self, organization_id: uuid.UUID, name: str) -> Tag:
        cleaned = name.strip().lower()[:64]
        tag = self.db.scalar(
            select(Tag).where(
                Tag.organization_id == organization_id,
                func.lower(Tag.name) == cleaned,
            )
        )
        if tag is None:
            tag = Tag(organization_id=organization_id, name=cleaned)
            self.db.add(tag)
            self.db.flush()
        return tag

    def replace_tags(
        self, dataset: Dataset, organization_id: uuid.UUID, tag_names: list[str]
    ) -> None:
        self.db.query(DatasetTag).filter(DatasetTag.dataset_id == dataset.id).delete()
        seen: set[str] = set()
        for raw in tag_names:
            cleaned = raw.strip().lower()[:64]
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            tag = self.get_or_create_tag(organization_id, cleaned)
            self.db.add(DatasetTag(dataset_id=dataset.id, tag_id=tag.id))
        self.db.flush()

    def get_version(
        self, version_id: uuid.UUID, dataset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> DatasetVersion | None:
        return self.db.scalar(
            select(DatasetVersion).where(
                DatasetVersion.id == version_id,
                DatasetVersion.dataset_id == dataset_id,
                DatasetVersion.organization_id == organization_id,
            )
        )

    def list_versions(
        self, dataset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> list[DatasetVersion]:
        return list(
            self.db.scalars(
                select(DatasetVersion)
                .where(
                    DatasetVersion.dataset_id == dataset_id,
                    DatasetVersion.organization_id == organization_id,
                )
                .order_by(DatasetVersion.version_number.desc())
            ).all()
        )

    def get_schema_for_version(
        self, version_id: uuid.UUID, organization_id: uuid.UUID
    ) -> DatasetSchema | None:
        return self.db.scalar(
            select(DatasetSchema)
            .options(joinedload(DatasetSchema.columns))
            .where(
                DatasetSchema.version_id == version_id,
                DatasetSchema.organization_id == organization_id,
            )
        )

    def get_column(
        self, column_id: uuid.UUID, dataset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> DatasetColumn | None:
        return self.db.scalar(
            select(DatasetColumn)
            .join(DatasetSchema, DatasetSchema.id == DatasetColumn.schema_id)
            .where(
                DatasetColumn.id == column_id,
                DatasetColumn.dataset_id == dataset_id,
                DatasetSchema.organization_id == organization_id,
            )
        )

    def list_folders(self, organization_id: uuid.UUID) -> list[Folder]:
        return list(
            self.db.scalars(
                select(Folder)
                .where(Folder.organization_id == organization_id)
                .order_by(Folder.name.asc())
            ).all()
        )

    def list_tags(self, organization_id: uuid.UUID) -> list[Tag]:
        return list(
            self.db.scalars(
                select(Tag)
                .where(Tag.organization_id == organization_id)
                .order_by(Tag.name.asc())
            ).all()
        )

    def get_permission(
        self, dataset_id: uuid.UUID, user_id: uuid.UUID, organization_id: uuid.UUID
    ) -> DatasetPermission | None:
        return self.db.scalar(
            select(DatasetPermission).where(
                DatasetPermission.dataset_id == dataset_id,
                DatasetPermission.user_id == user_id,
                DatasetPermission.organization_id == organization_id,
            )
        )

    def list_permissions(
        self, dataset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> list[DatasetPermission]:
        return list(
            self.db.scalars(
                select(DatasetPermission).where(
                    DatasetPermission.dataset_id == dataset_id,
                    DatasetPermission.organization_id == organization_id,
                )
            ).all()
        )
