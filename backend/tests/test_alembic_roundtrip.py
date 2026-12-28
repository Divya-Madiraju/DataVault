"""Verification tests for Alembic single-head linearity and upgrade/downgrade roundtrip."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.unit
def test_alembic_single_head_and_upgrade_downgrade_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "alembic_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))

    heads = ScriptDirectory.from_config(cfg).get_heads()
    assert heads == ["0006_scheduled_jobs"]

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    try:
        tables = set(inspect(eng).get_table_names())
        assert {
            "users",
            "organizations",
            "datasets",
            "dataset_versions",
            "validation_runs",
            "pipelines",
            "pipeline_runs",
            "scheduled_jobs",
            "audit_events",
            "alembic_version",
        }.issubset(tables)

        command.downgrade(cfg, "base")
        tables_after_down = set(inspect(eng).get_table_names())
        assert tables_after_down <= {"alembic_version"}

        command.upgrade(cfg, "head")
        tables_after_reup = set(inspect(eng).get_table_names())
        assert "scheduled_jobs" in tables_after_reup
        assert "users" in tables_after_reup
    finally:
        eng.dispose()
