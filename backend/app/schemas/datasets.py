"""Pydantic schemas for datasets, versions, schemas, folders, tags, and sharing."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ClassificationLevel = Literal["public", "internal", "confidential", "restricted"]
VisibilityLevel = Literal["private", "organization", "restricted"]
AccessLevel = Literal["view", "edit", "manage", "deny"]


class CreateFolderRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    parent_id: uuid.UUID | None = None


class UpdateFolderRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    parent_id: uuid.UUID | None = None


class FolderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    parent_id: uuid.UUID | None = None
    created_at: datetime


class CreateTagRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: str = Field(default="#3b82f6", pattern=r"^#[0-9a-fA-F]{6}$")


class UpdateTagRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str


class CreateDatasetRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    folder_id: uuid.UUID | None = None
    classification: ClassificationLevel = "internal"
    visibility: VisibilityLevel = "organization"
    tags: list[str] = Field(default_factory=list)
    is_synthetic: bool = False


class UpdateDatasetRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    folder_id: uuid.UUID | None = None
    classification: ClassificationLevel | None = None
    visibility: VisibilityLevel | None = None
    tags: list[str] | None = None


class DatasetColumnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    position: int
    inferred_type: str
    nullable: bool
    description: str | None = None
    classification: str
    is_pii_candidate: bool
    sample_values: list[str] = Field(default_factory=list)


class UpdateColumnMetadataRequest(BaseModel):
    description: str | None = Field(default=None, max_length=1000)
    classification: ClassificationLevel | None = None
    is_pii_candidate: bool | None = None


class DatasetSchemaResponse(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    version_id: uuid.UUID
    schema_hash: str
    columns: list[DatasetColumnResponse] = Field(default_factory=list)


class DatasetVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    version_number: int
    original_filename: str
    file_format: str
    file_size_bytes: int
    checksum_sha256: str
    row_count: int | None = None
    column_count: int | None = None
    schema_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    change_summary: str | None = None
    source_version_id: uuid.UUID | None = None
    created_at: datetime


class DatasetVersionCompareResponse(BaseModel):
    dataset_id: uuid.UUID
    from_version: int
    to_version: int
    row_delta: int | None = None
    size_delta_bytes: int
    added_columns: list[str]
    removed_columns: list[str]
    type_changes: list[dict[str, str]]
    checksum_changed: bool


class DatasetPermissionRequest(BaseModel):
    user_id: uuid.UUID
    access_level: AccessLevel


class DatasetPermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    user_id: uuid.UUID
    access_level: str


class DatasetResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    owner_id: uuid.UUID
    owner_name: str | None = None
    folder_id: uuid.UUID | None = None
    name: str
    description: str | None = None
    file_format: str
    file_size_bytes: int
    row_count: int | None = None
    column_count: int | None = None
    current_version: int
    current_version_id: uuid.UUID | None = None
    validation_status: str
    quality_score: float | None = None
    classification: str
    visibility: str
    is_archived: bool
    is_synthetic: bool
    access_count: int
    is_favorite: bool = False
    tags: list[str] = Field(default_factory=list)
    last_accessed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


class DatasetPreviewResponse(BaseModel):
    dataset_id: uuid.UUID
    version_number: int
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int | None = None
    returned_rows: int


class SignedDownloadResponse(BaseModel):
    dataset_id: uuid.UUID
    version_number: int
    download_url: str
    expires_in_seconds: int
    filename: str
    checksum_sha256: str
