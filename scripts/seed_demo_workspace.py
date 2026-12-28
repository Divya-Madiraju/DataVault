"""CLI entrypoint to idempotently seed DataVault with synthetic demo datasets."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.demo_seed import seed_demo_workspace


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed DataVault workspace with synthetic demo data."
    )
    parser.add_argument(
        "--demo-dir",
        type=Path,
        default=ROOT / "datasets" / "synthetic",
        help="Path to directory containing synthetic demonstration datasets.",
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("DATAVAULT_DEMO_EMAIL", "demo@datavault.io"),
        help="Demo workspace owner email.",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("DATAVAULT_DEMO_PASSWORD", "DemoVault!2026"),
        help="Demo workspace owner password (override via DATAVAULT_DEMO_PASSWORD).",
    )
    parser.add_argument(
        "--org-name",
        default="DataVault Synthetic Demo",
        help="Demo workspace organization name.",
    )
    args = parser.parse_args()

    settings = get_settings()
    with SessionLocal() as db:
        summary = seed_demo_workspace(
            db,
            settings,
            demo_dir=args.demo_dir,
            admin_email=args.email,
            admin_password=args.password,
            org_name=args.org_name,
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
