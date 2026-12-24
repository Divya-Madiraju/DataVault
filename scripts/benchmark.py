"""Reproducible local benchmark suite for DataVault ingestion, validation, profiling, and ML.

Outputs measured wall-clock latency, throughput (rows/s), and peak Python memory delta
using tracemalloc at multiple synthetic dataset sizes.
"""

from __future__ import annotations

import platform
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.analytics.profiling import build_dataset_profile
from app.analytics.quality import compute_quality_scores
from app.ml.engine import detect_anomalies
from app.processing.transforms import apply_transformation
from app.validation.engine import RuleSpec, validate_dataframe


def make_df(n_rows: int) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "id": [f"REC-{i}" for i in range(n_rows)],
            "region": rng.choice(["North", "South", "East", "West"], size=n_rows),
            "amount": rng.normal(120.0, 40.0, size=n_rows).round(2),
            "qty": rng.integers(1, 20, size=n_rows),
            "date": pd.date_range("2026-01-01", periods=n_rows, freq="min").astype(str),
        }
    )


def bench(name: str, fn: object, rows: int) -> tuple[float, float, float]:
    tracemalloc.start()
    t0 = time.perf_counter()
    fn()  # type: ignore[operator]
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    throughput = rows / max(elapsed, 1e-6)
    return elapsed * 1000.0, throughput, peak / (1024 * 1024)


def main() -> None:
    print(f"Hardware/Runtime: Python {platform.python_version()} on {platform.platform()}")
    rules = [
        RuleSpec(name="id_nn", rule_type="not_null", column_name="id"),
        RuleSpec(name="amt_rng", rule_type="range", column_name="amount", parameters={"min": -500, "max": 1000}),
        RuleSpec(name="qty_num", rule_type="valid_numeric", column_name="qty"),
    ]
    for size in (1_000, 10_000, 50_000):
        df = make_df(size)
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        print(f"\n=== Dataset Size: {size:,} rows ({len(csv_bytes) / 1024:.1f} KiB CSV) ===")
        for label, fn in [
            ("validate_dataframe", lambda d=df: validate_dataframe(d, rules)),
            ("compute_quality_scores", lambda d=df: compute_quality_scores(d)),
            ("build_dataset_profile", lambda d=df: build_dataset_profile(d)),
            (
                "transform_group_agg",
                lambda d=df: apply_transformation(
                    d, "group_aggregate", {"group_by": ["region"], "aggregations": {"amount": "sum"}}
                ),
            ),
            ("anomaly_isolation_forest", lambda d=df.head(min(size, 10_000)): detect_anomalies(d)),
        ]:
            ms, rps, peak_mb = bench(label, fn, size if label != "anomaly_isolation_forest" else min(size, 10_000))
            print(f"  {label:<26} {ms:8.2f} ms | {rps:10,.0f} rows/s | peak {peak_mb:6.2f} MiB")


if __name__ == "__main__":
    main()
