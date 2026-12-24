"""Pydantic schemas for validation profiles, rules, runs, issues, and quality metrics."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["error", "warning", "info"]


class ValidationRuleInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    rule_type: str = Field(min_length=1, max_length=64)
    column_name: str | None = Field(default=None, max_length=200)
    severity: Severity = "error"
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class ValidationRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    profile_id: uuid.UUID
    name: str
    rule_type: str
    column_name: str | None = None
    severity: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    is_active: bool


class CreateProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    is_template: bool = False
    rules: list[ValidationRuleInput] = Field(default_factory=list)


class ValidationProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    version: int
    is_template: bool
    rules: list[ValidationRuleResponse] = Field(default_factory=list)
    created_at: datetime


class RunValidationRequest(BaseModel):
    profile_id: uuid.UUID | None = None
    inline_rules: list[ValidationRuleInput] = Field(default_factory=list)


class ValidationResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_name: str
    rule_type: str
    column_name: str | None = None
    severity: str
    passed: bool
    failed_count: int
    checked_count: int
    message: str


class ValidationIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_name: str
    rule_type: str
    severity: str
    row_index: int | None = None
    column_name: str | None = None
    observed_value: str | None = None
    message: str


class ValidationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    version_id: uuid.UUID | None = None
    profile_id: uuid.UUID | None = None
    ruleset_version: int
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    total_rows_checked: int
    valid_rows: int
    invalid_rows: int
    warning_count: int
    error_count: int
    quality_score: float | None = None
    column_stats: dict[str, Any] = Field(default_factory=dict)
    results: list[ValidationResultResponse] = Field(default_factory=list)


class QualityMetricResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    version_id: uuid.UUID | None = None
    overall_score: float
    completeness: float
    uniqueness: float
    validity: float
    consistency: float
    accuracy_proxy: float
    timeliness: float
    schema_conformity: float
    null_pct: float
    duplicate_pct: float
    column_scores: dict[str, float] = Field(default_factory=dict)
    assumptions_note: str
    created_at: datetime
