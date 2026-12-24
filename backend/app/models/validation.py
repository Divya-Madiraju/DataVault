"""Validation rules, profiles, runs, issues, and data quality metric ORM models."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, PortableJSON, TimestampMixin, UUIDPrimaryKeyMixin


class ValidationProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Reusable collection of validation rules (template or dataset-specific)."""

    __tablename__ = "validation_profiles"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    rules: Mapped[list["ValidationRule"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class ValidationRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable declarative validation rule belonging to a profile."""

    __tablename__ = "validation_rules"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("validation_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    column_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="error")
    parameters: Mapped[dict[str, object]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    profile: Mapped[ValidationProfile] = relationship(back_populates="rules")


class ValidationRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Execution record for a validation job against a specific dataset version."""

    __tablename__ = "validation_runs"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("validation_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    triggered_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    ruleset_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_rows_checked: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    invalid_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    column_stats: Mapped[dict[str, object]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    results: Mapped[list["ValidationResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    issues: Mapped[list["ValidationIssue"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ValidationResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-rule summary outcome inside a ValidationRun."""

    __tablename__ = "validation_results"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_name: Mapped[str] = mapped_column(String(150), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="error")
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    run: Mapped[ValidationRun] = relationship(back_populates="results")


class ValidationIssue(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Row-level validation failure or warning sample recorded during a run."""

    __tablename__ = "validation_issues"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("validation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_name: Mapped[str] = mapped_column(String(150), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="error")
    row_index: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    column_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    observed_value: Mapped[str | None] = mapped_column(String(500), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    run: Mapped[ValidationRun] = relationship(back_populates="issues")


class QualityMetric(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Historical snapshot of measurable data quality dimensions for a dataset."""

    __tablename__ = "quality_metrics"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    completeness: Mapped[float] = mapped_column(Float, nullable=False)
    uniqueness: Mapped[float] = mapped_column(Float, nullable=False)
    validity: Mapped[float] = mapped_column(Float, nullable=False)
    consistency: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_proxy: Mapped[float] = mapped_column(Float, nullable=False)
    timeliness: Mapped[float] = mapped_column(Float, nullable=False)
    schema_conformity: Mapped[float] = mapped_column(Float, nullable=False)
    null_pct: Mapped[float] = mapped_column(Float, nullable=False)
    duplicate_pct: Mapped[float] = mapped_column(Float, nullable=False)
    column_scores: Mapped[dict[str, float]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    assumptions_note: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=(
            "Accuracy proxy reflects rule/format compliance only; semantic accuracy "
            "requires an authoritative external reference dataset."
        ),
    )
