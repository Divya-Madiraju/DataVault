"""Validation profiles, execution, issue explorer, report export, and quality endpoints."""

import csv
import io
import json
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.analytics.quality import compute_quality_scores
from app.core.config import Settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rbac import PermissionCode
from app.db.base import utcnow
from app.db.session import get_db
from app.dependencies.auth import AuthContext, get_app_settings, require_permissions
from app.models.governance import Notification
from app.models.validation import (
    QualityMetric,
    ValidationIssue,
    ValidationProfile,
    ValidationResult,
    ValidationRule,
    ValidationRun,
)
from app.processing.readers import iter_dataframe_chunks_from_bytes, load_dataframe_from_bytes
from app.repositories.datasets import DatasetRepository
from app.schemas.common import MessageResponse
from app.schemas.validation import (
    CreateProfileRequest,
    QualityMetricResponse,
    RunValidationRequest,
    ValidationIssueResponse,
    ValidationProfileResponse,
    ValidationRunResponse,
)
from app.services.audit import record_audit_event
from app.services.datasets import DatasetService
from app.storage.factory import get_storage_backend
from app.validation.engine import RuleSpec, validate_chunks

router = APIRouter(tags=["validation", "quality"])


@router.get("/validation/profiles", response_model=list[ValidationProfileResponse])
def list_profiles(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[ValidationProfileResponse]:
    profiles = (
        db.scalars(
            select(ValidationProfile)
            .options(joinedload(ValidationProfile.rules))
            .where(ValidationProfile.organization_id == ctx.organization.id)
            .order_by(ValidationProfile.created_at.desc())
        )
        .unique()
        .all()
    )
    return [ValidationProfileResponse.model_validate(p) for p in profiles]


@router.post(
    "/validation/profiles",
    response_model=ValidationProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_profile(
    body: CreateProfileRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.VALIDATION_CONFIGURE)),
    db: Session = Depends(get_db),
) -> ValidationProfileResponse:
    profile = ValidationProfile(
        organization_id=ctx.organization.id,
        name=body.name.strip(),
        description=body.description,
        is_template=body.is_template,
        created_by_id=ctx.user.id,
    )
    db.add(profile)
    db.flush()
    for r in body.rules:
        db.add(
            ValidationRule(
                profile_id=profile.id,
                organization_id=ctx.organization.id,
                name=r.name,
                rule_type=r.rule_type,
                column_name=r.column_name,
                severity=r.severity,
                parameters=r.parameters,
                is_active=r.is_active,
            )
        )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="validation.profile_created",
        resource_type="validation_profile",
        resource_id=str(profile.id),
        details={"name": profile.name, "rule_count": len(body.rules)},
        commit=False,
    )
    db.commit()
    loaded = db.scalar(
        select(ValidationProfile)
        .options(joinedload(ValidationProfile.rules))
        .where(ValidationProfile.id == profile.id)
    )
    return ValidationProfileResponse.model_validate(loaded)


@router.delete("/validation/profiles/{profile_id}", response_model=MessageResponse)
def delete_profile(
    profile_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.VALIDATION_CONFIGURE)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a validation profile and its rules inside the caller's organization."""
    profile = db.scalar(
        select(ValidationProfile).where(
            ValidationProfile.id == profile_id,
            ValidationProfile.organization_id == ctx.organization.id,
        )
    )
    if profile is None:
        raise NotFoundError("Validation profile not found.")
    name = profile.name
    db.delete(profile)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="validation.profile_deleted",
        resource_type="validation_profile",
        resource_id=str(profile_id),
        details={"name": name},
        commit=False,
    )
    db.commit()
    return MessageResponse(message="Validation profile deleted.")


@router.post(
    "/validation/profiles/{profile_id}/clone",
    response_model=ValidationProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def clone_profile(
    profile_id: uuid.UUID,
    name: str = Query(min_length=1, max_length=160),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.VALIDATION_CONFIGURE)),
    db: Session = Depends(get_db),
) -> ValidationProfileResponse:
    """Clone an existing validation profile and all of its rules."""
    src = db.scalar(
        select(ValidationProfile)
        .options(joinedload(ValidationProfile.rules))
        .where(
            ValidationProfile.id == profile_id,
            ValidationProfile.organization_id == ctx.organization.id,
        )
    )
    if src is None:
        raise NotFoundError("Validation profile not found.")
    cloned = ValidationProfile(
        organization_id=ctx.organization.id,
        name=name.strip(),
        description=src.description,
        is_template=False,
        created_by_id=ctx.user.id,
    )
    db.add(cloned)
    db.flush()
    for r in src.rules:
        db.add(
            ValidationRule(
                profile_id=cloned.id,
                organization_id=ctx.organization.id,
                name=r.name,
                rule_type=r.rule_type,
                column_name=r.column_name,
                severity=r.severity,
                parameters=dict(r.parameters or {}),
                is_active=r.is_active,
            )
        )
    db.commit()
    loaded = db.scalar(
        select(ValidationProfile)
        .options(joinedload(ValidationProfile.rules))
        .where(ValidationProfile.id == cloned.id)
    )
    return ValidationProfileResponse.model_validate(loaded)


@router.post(
    "/datasets/{dataset_id}/validate",
    response_model=ValidationRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_validation(
    dataset_id: uuid.UUID,
    body: RunValidationRequest,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.VALIDATION_RUN)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ValidationRunResponse:
    ds_repo = DatasetRepository(db)
    ds = ds_repo.get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    DatasetService(db, settings).check_resource_access(ds, ctx, write=False)
    if not ds.storage_key:
        raise BadRequestError("Upload a dataset file before running validation.")

    specs: list[RuleSpec] = []
    ruleset_version = 1
    if body.profile_id is not None:
        profile = db.scalar(
            select(ValidationProfile)
            .options(joinedload(ValidationProfile.rules))
            .where(
                ValidationProfile.id == body.profile_id,
                ValidationProfile.organization_id == ctx.organization.id,
            )
        )
        if profile is None:
            raise NotFoundError("Validation profile not found.")
        ruleset_version = profile.version
        for r in profile.rules:
            if r.is_active:
                specs.append(
                    RuleSpec(
                        name=r.name,
                        rule_type=r.rule_type,
                        column_name=r.column_name,
                        severity=r.severity,
                        parameters=dict(r.parameters or {}),
                    )
                )
    for ir in body.inline_rules:
        if ir.is_active:
            specs.append(
                RuleSpec(
                    name=ir.name,
                    rule_type=ir.rule_type,
                    column_name=ir.column_name,
                    severity=ir.severity,
                    parameters=ir.parameters,
                )
            )
    if not specs:
        # Sensible default baseline check: no duplicate rows & no duplicate columns
        specs = [
            RuleSpec(name="No duplicate columns", rule_type="no_duplicate_columns"),
            RuleSpec(name="No duplicate rows", rule_type="no_duplicate_rows", severity="warning"),
        ]

    started_at = utcnow()
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    report = validate_chunks(
        iter_dataframe_chunks_from_bytes(raw, ds.file_format, chunk_size=5000),
        specs,
    )
    finished_at = utcnow()

    df_sample = load_dataframe_from_bytes(raw, ds.file_format, max_rows=20_000)
    total_checks = sum(r.checked_count for r in report.results)
    q = compute_quality_scores(
        df_sample,
        validation_error_count=report.error_count,
        total_checks=total_checks,
        last_updated_at=ds.updated_at,
    )

    run = ValidationRun(
        dataset_id=ds.id,
        version_id=ds.current_version_id,
        organization_id=ctx.organization.id,
        profile_id=body.profile_id,
        triggered_by_id=ctx.user.id,
        ruleset_version=ruleset_version,
        status="completed",
        started_at=started_at,
        finished_at=finished_at,
        total_rows_checked=report.total_rows_checked,
        valid_rows=report.valid_rows,
        invalid_rows=report.invalid_rows,
        warning_count=report.warning_count,
        error_count=report.error_count,
        quality_score=q.overall_score,
        column_stats=report.column_stats,
    )
    db.add(run)
    db.flush()

    for res in report.results:
        db.add(
            ValidationResult(
                run_id=run.id,
                rule_name=res.rule_name,
                rule_type=res.rule_type,
                column_name=res.column_name,
                severity=res.severity,
                passed=res.passed,
                failed_count=res.failed_count,
                checked_count=res.checked_count,
                message=res.message,
            )
        )
    for iss in report.issues:
        db.add(
            ValidationIssue(
                run_id=run.id,
                organization_id=ctx.organization.id,
                rule_name=iss.rule_name,
                rule_type=iss.rule_type,
                severity=iss.severity,
                row_index=iss.row_index,
                column_name=iss.column_name,
                observed_value=iss.observed_value,
                message=iss.message,
            )
        )

    db.add(
        QualityMetric(
            dataset_id=ds.id,
            version_id=ds.current_version_id,
            organization_id=ctx.organization.id,
            overall_score=q.overall_score,
            completeness=q.completeness,
            uniqueness=q.uniqueness,
            validity=q.validity,
            consistency=q.consistency,
            accuracy_proxy=q.accuracy_proxy,
            timeliness=q.timeliness,
            schema_conformity=q.schema_conformity,
            null_pct=q.null_pct,
            duplicate_pct=q.duplicate_pct,
            column_scores=q.column_scores,
            assumptions_note=q.assumptions_note,
        )
    )
    ds.validation_status = "failed" if report.error_count > 0 else "passed"
    ds.quality_score = q.overall_score
    if report.error_count > 0:
        db.add(
            Notification(
                organization_id=ctx.organization.id,
                user_id=ctx.user.id,
                title=f"Validation failed for '{ds.name}'",
                message=(
                    f"{report.error_count} rule error(s) detected across "
                    f"{report.total_rows_checked} rows (score {q.overall_score:.1f}%)."
                ),
                category="quality",
            )
        )
    db.commit()

    loaded = db.scalar(
        select(ValidationRun)
        .options(joinedload(ValidationRun.results))
        .where(ValidationRun.id == run.id)
    )
    return ValidationRunResponse.model_validate(loaded)


@router.get("/datasets/{dataset_id}/validation-runs", response_model=list[ValidationRunResponse])
def list_dataset_validation_runs(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[ValidationRunResponse]:
    runs = (
        db.scalars(
            select(ValidationRun)
            .options(joinedload(ValidationRun.results))
            .where(
                ValidationRun.dataset_id == dataset_id,
                ValidationRun.organization_id == ctx.organization.id,
            )
            .order_by(ValidationRun.created_at.desc())
        )
        .unique()
        .all()
    )
    return [ValidationRunResponse.model_validate(r) for r in runs]


@router.get("/validation-runs/{run_id}", response_model=ValidationRunResponse)
def get_validation_run(
    run_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> ValidationRunResponse:
    run = db.scalar(
        select(ValidationRun)
        .options(joinedload(ValidationRun.results))
        .where(
            ValidationRun.id == run_id,
            ValidationRun.organization_id == ctx.organization.id,
        )
    )
    if run is None:
        raise NotFoundError("Validation run not found.")
    return ValidationRunResponse.model_validate(run)


@router.get("/validation-runs/{run_id}/issues", response_model=list[ValidationIssueResponse])
def list_validation_issues(
    run_id: uuid.UUID,
    severity: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[ValidationIssueResponse]:
    stmt = select(ValidationIssue).where(
        ValidationIssue.run_id == run_id,
        ValidationIssue.organization_id == ctx.organization.id,
    )
    if severity:
        stmt = stmt.where(ValidationIssue.severity == severity.lower())
    issues = db.scalars(stmt.order_by(ValidationIssue.row_index.asc()).limit(limit)).all()
    return [ValidationIssueResponse.model_validate(i) for i in issues]


@router.get("/validation-runs/{run_id}/report")
def export_validation_report(
    run_id: uuid.UUID,
    fmt: str = Query(default="json", pattern=r"^(json|csv)$"),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> Response:
    run = db.scalar(
        select(ValidationRun)
        .options(joinedload(ValidationRun.results))
        .where(
            ValidationRun.id == run_id,
            ValidationRun.organization_id == ctx.organization.id,
        )
    )
    if run is None:
        raise NotFoundError("Validation run not found.")
    issues = db.scalars(
        select(ValidationIssue).where(ValidationIssue.run_id == run_id).limit(1000)
    ).all()

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["rule_name", "rule_type", "severity", "row_index", "column", "value", "message"]
        )
        for iss in issues:
            writer.writerow(
                [
                    iss.rule_name,
                    iss.rule_type,
                    iss.severity,
                    iss.row_index,
                    iss.column_name,
                    iss.observed_value,
                    iss.message,
                ]
            )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="validation_{run_id}.csv"'},
        )

    payload = {
        "run": ValidationRunResponse.model_validate(run).model_dump(mode="json"),
        "issues": [
            ValidationIssueResponse.model_validate(i).model_dump(mode="json") for i in issues
        ],
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="validation_{run_id}.json"'},
    )


@router.get("/datasets/{dataset_id}/quality", response_model=QualityMetricResponse)
def get_dataset_quality(
    dataset_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> QualityMetricResponse:
    latest = db.scalar(
        select(QualityMetric)
        .where(
            QualityMetric.dataset_id == dataset_id,
            QualityMetric.organization_id == ctx.organization.id,
        )
        .order_by(QualityMetric.created_at.desc())
    )
    if latest is not None:
        return QualityMetricResponse.model_validate(latest)

    ds = DatasetRepository(db).get_by_id(dataset_id, ctx.organization.id)
    if ds is None:
        raise NotFoundError("Dataset not found.")
    if not ds.storage_key:
        raise BadRequestError("Upload a dataset file before computing quality metrics.")
    raw = get_storage_backend(settings).read_bytes(ds.storage_key)
    df = load_dataframe_from_bytes(raw, ds.file_format, max_rows=20_000)
    q = compute_quality_scores(df, last_updated_at=ds.updated_at)
    metric = QualityMetric(
        dataset_id=ds.id,
        version_id=ds.current_version_id,
        organization_id=ctx.organization.id,
        overall_score=q.overall_score,
        completeness=q.completeness,
        uniqueness=q.uniqueness,
        validity=q.validity,
        consistency=q.consistency,
        accuracy_proxy=q.accuracy_proxy,
        timeliness=q.timeliness,
        schema_conformity=q.schema_conformity,
        null_pct=q.null_pct,
        duplicate_pct=q.duplicate_pct,
        column_scores=q.column_scores,
        assumptions_note=q.assumptions_note,
    )
    ds.quality_score = q.overall_score
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return QualityMetricResponse.model_validate(metric)


@router.get("/datasets/{dataset_id}/quality/history", response_model=list[QualityMetricResponse])
def get_quality_history(
    dataset_id: uuid.UUID,
    limit: int = Query(default=30, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> list[QualityMetricResponse]:
    rows = db.scalars(
        select(QualityMetric)
        .where(
            QualityMetric.dataset_id == dataset_id,
            QualityMetric.organization_id == ctx.organization.id,
        )
        .order_by(QualityMetric.created_at.desc())
        .limit(limit)
    ).all()
    return [QualityMetricResponse.model_validate(r) for r in rows]


@router.get("/quality/overview", response_model=dict)
def get_quality_overview(
    ctx: AuthContext = Depends(require_permissions(PermissionCode.DATASET_VIEW)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return org-wide average scores across all 7 data quality dimensions."""
    metrics = db.scalars(
        select(QualityMetric)
        .where(QualityMetric.organization_id == ctx.organization.id)
        .order_by(QualityMetric.created_at.desc())
    ).all()
    latest_by_ds: dict[uuid.UUID, QualityMetric] = {}
    for m in metrics:
        if m.dataset_id not in latest_by_ds:
            latest_by_ds[m.dataset_id] = m

    if not latest_by_ds:
        return {
            "measured_datasets": 0,
            "averages": {},
            "accuracy_disclosure": (
                "Semantic accuracy cannot be measured without a verified ground-truth reference; "
                "accuracy_proxy reflects only measurable structural/range validity proxies."
            ),
        }

    vals = list(latest_by_ds.values())
    dims = (
        "overall_score",
        "completeness",
        "uniqueness",
        "validity",
        "consistency",
        "accuracy_proxy",
        "timeliness",
        "schema_conformity",
    )
    averages = {d: round(sum(float(getattr(v, d)) for v in vals) / len(vals), 2) for d in dims}
    return {
        "measured_datasets": len(vals),
        "averages": averages,
        "accuracy_disclosure": (
            "Semantic accuracy cannot be measured without a verified ground-truth reference; "
            "accuracy_proxy reflects only measurable structural/range validity proxies."
        ),
    }
