"""Enterprise RBAC role and granular permission definitions."""

from enum import StrEnum


class RoleName(StrEnum):
    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    DATA_ADMIN = "data_admin"
    DATA_ENGINEER = "data_engineer"
    DATA_ANALYST = "data_analyst"
    DATA_VIEWER = "data_viewer"
    AUDITOR = "auditor"


class PermissionCode(StrEnum):
    DATASET_CREATE = "dataset:create"
    DATASET_UPLOAD = "dataset:upload"
    DATASET_VIEW = "dataset:view"
    DATASET_MODIFY = "dataset:modify"
    DATASET_DELETE = "dataset:delete"
    DATASET_SHARE = "dataset:share"
    DATASET_EXPORT = "dataset:export"
    SCHEMA_MODIFY = "schema:modify"
    VALIDATION_CONFIGURE = "validation:configure"
    VALIDATION_RUN = "validation:run"
    PIPELINE_EXECUTE = "pipeline:execute"
    PIPELINE_MANAGE = "pipeline:manage"
    ANALYTICS_VIEW = "analytics:view"
    INTELLIGENCE_USE = "intelligence:use"
    USER_MANAGE = "user:manage"
    ORG_MANAGE = "org:manage"
    AUDIT_VIEW = "audit:view"
    GOVERNANCE_MANAGE = "governance:manage"


PERMISSION_METADATA: dict[PermissionCode, tuple[str, str]] = {
    PermissionCode.DATASET_CREATE: ("dataset", "Create new dataset containers."),
    PermissionCode.DATASET_UPLOAD: ("dataset", "Upload dataset files and new versions."),
    PermissionCode.DATASET_VIEW: ("dataset", "View dataset metadata, previews, and schemas."),
    PermissionCode.DATASET_MODIFY: ("dataset", "Edit dataset metadata, tags, and folders."),
    PermissionCode.DATASET_DELETE: ("dataset", "Archive, soft-delete, or restore datasets."),
    PermissionCode.DATASET_SHARE: ("dataset", "Manage dataset-level access policies."),
    PermissionCode.DATASET_EXPORT: ("dataset", "Download and export dataset artifacts."),
    PermissionCode.SCHEMA_MODIFY: ("dataset", "Modify dataset schemas and column dictionaries."),
    PermissionCode.VALIDATION_CONFIGURE: (
        "validation",
        "Create and edit validation rules and profiles.",
    ),
    PermissionCode.VALIDATION_RUN: ("validation", "Execute validation runs against datasets."),
    PermissionCode.PIPELINE_EXECUTE: ("pipeline", "Trigger manual ETL pipeline executions."),
    PermissionCode.PIPELINE_MANAGE: ("pipeline", "Create, edit, schedule, and delete pipelines."),
    PermissionCode.ANALYTICS_VIEW: ("analytics", "Run dataset profiling and analytics queries."),
    PermissionCode.INTELLIGENCE_USE: (
        "intelligence",
        "Run anomaly, drift, and NL discovery/analytics tools.",
    ),
    PermissionCode.USER_MANAGE: ("admin", "Invite users and manage role assignments."),
    PermissionCode.ORG_MANAGE: ("admin", "Manage organization quotas and settings."),
    PermissionCode.AUDIT_VIEW: ("governance", "View and export audit logs and access events."),
    PermissionCode.GOVERNANCE_MANAGE: (
        "governance",
        "Configure retention policies and classifications.",
    ),
}

ALL_PERMISSIONS: frozenset[PermissionCode] = frozenset(PermissionCode)

ROLE_DEFINITIONS: dict[RoleName, tuple[str, str, frozenset[PermissionCode]]] = {
    RoleName.SUPER_ADMIN: (
        "Super Administrator",
        "Unrestricted platform administration across all organizations.",
        ALL_PERMISSIONS,
    ),
    RoleName.ORG_ADMIN: (
        "Organization Administrator",
        "Full administrative control within assigned organization.",
        ALL_PERMISSIONS,
    ),
    RoleName.DATA_ADMIN: (
        "Data Administrator",
        "Manages datasets, schemas, validation, sharing, and governance policies.",
        frozenset(
            {
                PermissionCode.DATASET_CREATE,
                PermissionCode.DATASET_UPLOAD,
                PermissionCode.DATASET_VIEW,
                PermissionCode.DATASET_MODIFY,
                PermissionCode.DATASET_DELETE,
                PermissionCode.DATASET_SHARE,
                PermissionCode.DATASET_EXPORT,
                PermissionCode.SCHEMA_MODIFY,
                PermissionCode.VALIDATION_CONFIGURE,
                PermissionCode.VALIDATION_RUN,
                PermissionCode.PIPELINE_EXECUTE,
                PermissionCode.PIPELINE_MANAGE,
                PermissionCode.ANALYTICS_VIEW,
                PermissionCode.INTELLIGENCE_USE,
                PermissionCode.AUDIT_VIEW,
                PermissionCode.GOVERNANCE_MANAGE,
            }
        ),
    ),
    RoleName.DATA_ENGINEER: (
        "Data Engineer",
        "Ingests datasets, maintains schemas, configures validation, and runs pipelines.",
        frozenset(
            {
                PermissionCode.DATASET_CREATE,
                PermissionCode.DATASET_UPLOAD,
                PermissionCode.DATASET_VIEW,
                PermissionCode.DATASET_MODIFY,
                PermissionCode.DATASET_EXPORT,
                PermissionCode.SCHEMA_MODIFY,
                PermissionCode.VALIDATION_CONFIGURE,
                PermissionCode.VALIDATION_RUN,
                PermissionCode.PIPELINE_EXECUTE,
                PermissionCode.PIPELINE_MANAGE,
                PermissionCode.ANALYTICS_VIEW,
                PermissionCode.INTELLIGENCE_USE,
            }
        ),
    ),
    RoleName.DATA_ANALYST: (
        "Data Analyst",
        "Explores catalog, validates data, runs analytics, and uses AI intelligence.",
        frozenset(
            {
                PermissionCode.DATASET_VIEW,
                PermissionCode.DATASET_EXPORT,
                PermissionCode.VALIDATION_RUN,
                PermissionCode.ANALYTICS_VIEW,
                PermissionCode.INTELLIGENCE_USE,
            }
        ),
    ),
    RoleName.DATA_VIEWER: (
        "Data Viewer",
        "Read-only access to authorized datasets and summaries.",
        frozenset(
            {
                PermissionCode.DATASET_VIEW,
                PermissionCode.ANALYTICS_VIEW,
            }
        ),
    ),
    RoleName.AUDITOR: (
        "Auditor",
        "Read-only oversight of audit logs, compliance metadata, and dataset lineage.",
        frozenset(
            {
                PermissionCode.DATASET_VIEW,
                PermissionCode.AUDIT_VIEW,
            }
        ),
    ),
}
