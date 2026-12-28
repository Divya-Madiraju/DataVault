"""Tests verifying idempotent synthetic demo workspace seeding from datasets/synthetic."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.datasets import Dataset
from app.services.demo_seed import seed_demo_workspace

SYNTHETIC_DIR = Path(__file__).resolve().parents[2] / "datasets" / "synthetic"


def test_seed_demo_workspace_is_idempotent_and_marks_synthetic(
    db_session: Session, test_settings: Settings
) -> None:
    first = seed_demo_workspace(db_session, test_settings, demo_dir=SYNTHETIC_DIR)
    assert first["datasets_created"] == 6
    assert first["versions_ingested"] == 7  # customer transactions loads both v1 & v2
    assert first["profiles_created"] == 1
    assert first["pipelines_created"] == 1

    datasets = list(db_session.scalars(select(Dataset)).all())
    assert len(datasets) == 6
    assert all(d.is_synthetic is True for d in datasets)

    # Re-running the seeder performs zero duplicate inserts
    second = seed_demo_workspace(db_session, test_settings, demo_dir=SYNTHETIC_DIR)
    assert second == {
        "datasets_created": 0,
        "versions_ingested": 0,
        "profiles_created": 0,
        "pipelines_created": 0,
    }
