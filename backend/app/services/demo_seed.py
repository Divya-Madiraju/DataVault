"""Idempotent workspace seeder importing DataVault synthetic demo datasets and templates."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rbac import PermissionCode
from app.dependencies.auth import AuthContext
from app.models.datasets import Dataset
from app.models.pipelines import Pipeline, PipelineStep
from app.models.validation import ValidationProfile, ValidationRule
from app.repositories.identity import OrganizationRepository, UserRepository
from app.services.auth import AuthService
from app.services.datasets import DatasetService
from app.services.rbac_seed import seed_rbac

DEMO_DATASETS: tuple[tuple[str, list[str], str, list[str], str], ...] = (
    (
        "Customer Transactions (Synthetic)",
        ["customer_transactions_v1_valid.csv", "customer_transactions_v2_drift_dirty.csv"],
        "internal",
        ["synthetic", "finance", "transactions"],
        "Synthetic customer orders (v1 baseline clean + v2 drifted/dirty with outliers).",
    ),
    (
        "Retail Inventory (Synthetic)",
        ["retail_inventory_synthetic.csv"],
        "internal",
        ["synthetic", "retail", "inventory"],
        (
            "Synthetic warehouse SKU stock levels with simulated missing values "
            "and negative quantities."
        ),
    ),
    (
        "Financial Records (Synthetic)",
        ["financial_records_synthetic.csv"],
        "confidential",
        ["synthetic", "finance", "ledger"],
        "Synthetic journal entries and settlement amounts across corporate cost centers.",
    ),
    (
        "Healthcare Operations (Synthetic)",
        ["healthcare_operations_synthetic.csv"],
        "restricted",
        ["synthetic", "healthcare", "operations"],
        "100% synthetic hospital clinic visit metrics containing zero real patient data.",
    ),
    (
        "IoT Sensor Telemetry (Synthetic)",
        ["iot_sensor_measurements_synthetic.jsonl"],
        "internal",
        ["synthetic", "iot", "telemetry"],
        "Synthetic streaming IoT JSONL device readings with injected sensor spike anomalies.",
    ),
    (
        "Operational Metrics (Synthetic)",
        ["operational_metrics_synthetic.csv"],
        "internal",
        ["synthetic", "operations", "timeseries"],
        "Synthetic daily platform latency, throughput, and error-rate operational metrics.",
    ),
)


def seed_demo_workspace(
    db: Session,
    settings: Settings,
    *,
    demo_dir: Path,
    admin_email: str = "demo@datavault.io",
    admin_password: str = "DemoVault!2026",
    org_name: str = "DataVault Synthetic Demo",
) -> dict[str, int]:
    """Idempotently seed synthetic demo datasets, sample validation profile, and ETL pipeline."""
    seed_rbac(db)
    user_repo = UserRepository(db)
    user = user_repo.get_by_email(admin_email)
    if user is None:
        AuthService(db, settings).register(
            email=admin_email,
            password=admin_password,
            full_name="DataVault Demo Architect",
            organization_name=org_name,
        )
        user = user_repo.get_by_email(admin_email)
        assert user is not None

    org_rows = OrganizationRepository(db).list_for_user(user.id)
    if not org_rows:
        raise RuntimeError("Demo user has no organization membership.")
    org, membership, role = org_rows[0]

    ctx = AuthContext(
        user=user,
        organization=org,
        membership=membership,
        role=role.name,
        permissions=frozenset(p.value for p in PermissionCode),
        session_id=None,
    )
    ds_svc = DatasetService(db, settings)

    datasets_created = 0
    versions_ingested = 0
    customer_ds_id = None

    for ds_name, filenames, classification, tags, description in DEMO_DATASETS:
        existing = db.scalar(
            select(Dataset).where(
                Dataset.organization_id == org.id,
                Dataset.name == ds_name,
                Dataset.deleted_at.is_(None),
            )
        )
        if existing is not None:
            if ds_name.startswith("Customer Transactions"):
                customer_ds_id = existing.id
            continue

        ds = ds_svc.create_dataset(
            ctx,
            name=ds_name,
            description=description,
            classification=classification,
            visibility="organization",
            tags=tags,
            is_synthetic=True,
        )
        datasets_created += 1
        if ds_name.startswith("Customer Transactions"):
            customer_ds_id = ds.id

        for idx, fname in enumerate(filenames, start=1):
            fpath = demo_dir / fname
            if not fpath.is_file():
                continue
            ds_svc.ingest_bytes(
                ds,
                ctx,
                filename=fname,
                data=fpath.read_bytes(),
                change_summary=f"Synthetic demo seed v{idx} ({fname})",
            )
            versions_ingested += 1

    profiles_created = 0
    prof_name = "Synthetic Transactions Baseline"
    existing_prof = db.scalar(
        select(ValidationProfile).where(
            ValidationProfile.organization_id == org.id,
            ValidationProfile.name == prof_name,
        )
    )
    if existing_prof is None:
        prof = ValidationProfile(
            organization_id=org.id,
            name=prof_name,
            description="Sample rules for synthetic customer transaction records.",
            is_template=True,
            created_by_id=user.id,
        )
        db.add(prof)
        db.flush()
        db.add(
            ValidationRule(
                profile_id=prof.id,
                organization_id=org.id,
                name="tx_id_present",
                rule_type="not_null",
                column_name="transaction_id",
                severity="error",
                parameters={},
            )
        )
        db.add(
            ValidationRule(
                profile_id=prof.id,
                organization_id=org.id,
                name="amount_range",
                rule_type="range",
                column_name="amount",
                severity="error",
                parameters={"min": 0, "max": 5000},
            )
        )
        profiles_created = 1

    pipelines_created = 0
    pipe_name = "Clean Synthetic Transactions"
    existing_pipe = db.scalar(
        select(Pipeline).where(
            Pipeline.organization_id == org.id,
            Pipeline.name == pipe_name,
        )
    )
    if existing_pipe is None and customer_ds_id is not None:
        pipe = Pipeline(
            organization_id=org.id,
            name=pipe_name,
            description="Sample ETL pipeline deduplicating and cleaning synthetic transactions.",
            pipeline_type="transform",
            source_dataset_id=customer_ds_id,
            created_by_id=user.id,
        )
        db.add(pipe)
        db.flush()
        db.add(
            PipelineStep(
                pipeline_id=pipe.id,
                step_order=1,
                name="dedup_tx",
                operation="deduplicate",
                config={"subset": ["transaction_id"]},
            )
        )
        db.add(
            PipelineStep(
                pipeline_id=pipe.id,
                step_order=2,
                name="drop_missing_amount",
                operation="null_handling",
                config={"strategy": "drop", "columns": ["amount"]},
                depends_on=["dedup_tx"],
            )
        )
        pipelines_created = 1

    db.commit()
    return {
        "datasets_created": datasets_created,
        "versions_ingested": versions_ingested,
        "profiles_created": profiles_created,
        "pipelines_created": pipelines_created,
    }
