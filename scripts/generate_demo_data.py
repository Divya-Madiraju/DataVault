"""Generate clearly labeled synthetic demonstration datasets for DataVault.

All generated records are 100% synthetic and contain zero real customer or patient data.
Covers 6 domains plus quality scenarios: valid, missing values, duplicates,
schema mismatch, anomalies, and distribution drift.
"""

from __future__ import annotations

import csv
import json
import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

RNG = random.Random(42)  # noqa: S311  # deterministic synthetic demo data
OUT_DIR = Path(__file__).resolve().parent.parent / "datasets" / "synthetic"


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_customer_transactions() -> None:
    """Valid v1 + drifted/dirty v2 (missing values, duplicates, anomalies, extra column)."""
    base_time = datetime(2026, 1, 1, tzinfo=UTC)
    regions = ["North", "South", "East", "West"]
    categories = ["electronics", "apparel", "home", "grocery", "software"]
    rows_v1: list[dict[str, object]] = []
    for i in range(1, 501):
        rows_v1.append(
            {
                "transaction_id": f"TXN-{i:06d}",
                "customer_id": f"CUST-{RNG.randint(1000, 1150)}",
                "transaction_date": (base_time + timedelta(days=i % 180)).date().isoformat(),
                "region": RNG.choice(regions),
                "category": RNG.choice(categories),
                "amount": round(max(5.0, RNG.gauss(120.0, 35.0)), 2),
                "quantity": RNG.randint(1, 6),
                "payment_status": "completed",
            }
        )
    _write_csv(
        OUT_DIR / "customer_transactions_v1_valid.csv",
        list(rows_v1[0].keys()),
        rows_v1,
    )

    # v2 introduces missing values, duplicates, anomalies, schema drift (loyalty_tier), & mean shift
    rows_v2: list[dict[str, object]] = []
    for i in range(1, 521):
        amount: object = round(max(5.0, RNG.gauss(260.0, 90.0)), 2)  # drifted upward
        if i % 37 == 0:
            amount = round(RNG.uniform(4500.0, 9800.0), 2)  # synthetic anomaly
        if i % 23 == 0:
            amount = ""  # missing value
        rows_v2.append(
            {
                "transaction_id": f"TXN-{i:06d}",
                "customer_id": "" if i % 29 == 0 else f"CUST-{RNG.randint(1000, 1150)}",
                "transaction_date": (base_time + timedelta(days=180 + (i % 120))).date().isoformat(),
                "region": RNG.choice(regions),
                "category": RNG.choice(categories),
                "amount": amount,
                "quantity": RNG.randint(1, 10),
                "payment_status": RNG.choice(["completed", "pending", "refunded"]),
                "loyalty_tier": RNG.choice(["bronze", "silver", "gold"]),
            }
        )
    rows_v2.extend(rows_v2[:10])  # intentional duplicates
    _write_csv(
        OUT_DIR / "customer_transactions_v2_drift_dirty.csv",
        list(rows_v2[0].keys()),
        rows_v2,
    )


def generate_retail_inventory() -> None:
    warehouses = ["WH-EAST", "WH-WEST", "WH-CENTRAL"]
    rows: list[dict[str, object]] = []
    for i in range(1, 301):
        stock = RNG.randint(0, 500)
        if i % 40 == 0:
            stock = -5  # intentionally invalid negative stock
        rows.append(
            {
                "sku": f"SKU-{i:05d}",
                "product_name": f"Synthetic Product {i}",
                "warehouse_code": RNG.choice(warehouses),
                "stock_on_hand": stock,
                "reorder_point": RNG.randint(20, 100),
                "unit_cost": round(RNG.uniform(4.5, 290.0), 2),
                "last_restocked": (datetime(2026, 6, 1, tzinfo=UTC) - timedelta(days=i % 90))
                .date()
                .isoformat(),
            }
        )
    _write_csv(OUT_DIR / "retail_inventory_synthetic.csv", list(rows[0].keys()), rows)


def generate_financial_records() -> None:
    accounts = ["REV-100", "REV-200", "OPEX-300", "CAPEX-400", "TAX-500"]
    rows: list[dict[str, object]] = []
    for i in range(1, 401):
        rows.append(
            {
                "entry_id": f"FIN-{i:06d}",
                "posting_date": (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i % 300))
                .date()
                .isoformat(),
                "account_code": RNG.choice(accounts),
                "cost_center": f"CC-{RNG.randint(10, 25)}",
                "debit": round(RNG.uniform(0.0, 15000.0), 2),
                "credit": round(RNG.uniform(0.0, 15000.0), 2),
                "currency": RNG.choice(["USD", "EUR", "INR"]),
                "is_reconciled": RNG.choice([True, True, True, False]),
            }
        )
    _write_csv(OUT_DIR / "financial_records_synthetic.csv", list(rows[0].keys()), rows)


def generate_iot_sensors() -> None:
    path = OUT_DIR / "iot_sensor_measurements_synthetic.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    start = datetime(2026, 11, 1, tzinfo=UTC)
    with path.open("w", encoding="utf-8") as handle:
        for i in range(600):
            temp = round(22.0 + 3.0 * math.sin(i / 20.0) + RNG.gauss(0, 0.6), 2)
            if i in (120, 345, 512):
                temp = round(RNG.uniform(72.0, 95.0), 2)  # spike anomaly
            rec = {
                "timestamp": (start + timedelta(minutes=i * 5)).isoformat(),
                "device_id": f"SENSOR-{(i % 8) + 1:02d}",
                "temperature_c": temp,
                "humidity_pct": round(min(100.0, max(10.0, 50.0 + RNG.gauss(0, 8.0))), 2),
                "voltage_v": round(3.3 + RNG.gauss(0, 0.04), 3),
                "status": "alert" if temp > 50.0 else "ok",
            }
            handle.write(json.dumps(rec) + "\n")


def generate_synthetic_healthcare() -> None:
    """Purely synthetic encounter metrics — NO real patient information."""
    depts = ["cardiology", "orthopedics", "neurology", "pediatrics", "general"]
    rows: list[dict[str, object]] = []
    for i in range(1, 251):
        rows.append(
            {
                "synthetic_case_id": f"SYN-HC-{i:05d}",
                "encounter_date": (datetime(2026, 3, 1, tzinfo=UTC) + timedelta(days=i % 180))
                .date()
                .isoformat(),
                "department": RNG.choice(depts),
                "age_band": RNG.choice(["18-30", "31-45", "46-60", "61-75", "76+"]),
                "length_of_stay_days": max(1, int(RNG.expovariate(1 / 4.2))),
                "wait_time_minutes": round(max(5.0, RNG.gauss(34.0, 14.0)), 1),
                "readmission_flag": RNG.random() < 0.11,
                "data_origin": "SYNTHETIC_DEMO",
            }
        )
    _write_csv(OUT_DIR / "healthcare_operations_synthetic.csv", list(rows[0].keys()), rows)


def generate_operational_metrics() -> None:
    start = datetime(2026, 10, 1, tzinfo=UTC)
    rows: list[dict[str, object]] = []
    for i in range(365):
        rows.append(
            {
                "metric_date": (start + timedelta(hours=i * 4)).isoformat(),
                "service_name": RNG.choice(["api-gateway", "ingestion-worker", "analytics-engine"]),
                "requests_count": RNG.randint(1200, 18000),
                "p95_latency_ms": round(max(12.0, RNG.gauss(85.0, 22.0)), 2),
                "error_rate_pct": round(max(0.0, RNG.gauss(0.45, 0.35)), 3),
                "cpu_utilization_pct": round(min(99.0, max(5.0, RNG.gauss(48.0, 15.0))), 2),
            }
        )
    _write_csv(OUT_DIR / "operational_metrics_synthetic.csv", list(rows[0].keys()), rows)


def main() -> None:
    generate_customer_transactions()
    generate_retail_inventory()
    generate_financial_records()
    generate_iot_sensors()
    generate_synthetic_healthcare()
    generate_operational_metrics()
    readme = OUT_DIR / "README.md"
    readme.write_text(
        "# Synthetic Demonstration Datasets\n\n"
        "All files in this directory are **100% synthetic** and generated deterministically by "
        "`scripts/generate_demo_data.py` (seed=42). They contain **no real customer, financial, "
        "or patient information**.\n\n"
        "| File | Domain | Scenario |\n"
        "| --- | --- | --- |\n"
        "| `customer_transactions_v1_valid.csv` | Customer Transactions | Clean baseline |\n"
        "| `customer_transactions_v2_drift_dirty.csv` | Customer Transactions | Missing values, duplicates, anomalies, schema & distribution drift |\n"
        "| `retail_inventory_synthetic.csv` | Retail Inventory | Negative stock validation defects |\n"
        "| `financial_records_synthetic.csv` | Financial Records | Multi-currency journal entries |\n"
        "| `iot_sensor_measurements_synthetic.jsonl` | IoT Sensors | JSONL time-series with temperature spikes |\n"
        "| `healthcare_operations_synthetic.csv` | Healthcare Ops | Synthetic encounters (no real PII/PHI) |\n"
        "| `operational_metrics_synthetic.csv` | Operational Metrics | Service latency, errors, CPU |\n",
        encoding="utf-8",
    )
    print(f"Generated synthetic demo datasets in {OUT_DIR}")  # noqa: T201


if __name__ == "__main__":
    main()
