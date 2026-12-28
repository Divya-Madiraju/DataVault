"""Benchmark chunked streaming ingestion, reader throughput, and validation memory footprint.

Measures wall-clock latency, rows/sec, MiB/s, and tracemalloc peak memory delta across
10,000, 50,000, and 100,000 row synthetic CSV datasets using bounded 10,000-row chunks.
"""

from __future__ import annotations

import io
import platform
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.processing.readers import inspect_dataset_bytes, iter_dataframe_chunks_from_bytes
from app.storage.local import LocalStorageBackend
from app.validation.engine import RuleSpec, validate_chunks


def build_csv_payload(n_rows: int) -> bytes:
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "id": [f"STRM-{i:07d}" for i in range(n_rows)],
            "region": rng.choice(["North", "South", "East", "West"], size=n_rows),
            "amount": rng.normal(125.0, 35.0, size=n_rows).round(2),
            "qty": rng.integers(1, 25, size=n_rows),
            "ts": pd.date_range("2026-01-01", periods=n_rows, freq="min").astype(str),
        }
    )
    return df.to_csv(index=False).encode("utf-8")


def measure(fn: Callable[[], object]) -> tuple[float, float]:
    tracemalloc.start()
    t0 = time.perf_counter()
    fn()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return elapsed_ms, peak_bytes / (1024 * 1024)


def main() -> None:
    print(f"Runtime: Python {platform.python_version()} on {platform.platform()}")
    rules = [
        RuleSpec(name="id_nn", rule_type="not_null", column_name="id"),
        RuleSpec(
            name="amt_rng",
            rule_type="range",
            column_name="amount",
            parameters={"min": -500, "max": 2000},
        ),
        RuleSpec(name="qty_num", rule_type="valid_numeric", column_name="qty"),
    ]

    for n_rows in (10_000, 50_000, 100_000):
        payload = build_csv_payload(n_rows)
        size_mib = len(payload) / (1024 * 1024)
        print(f"\n=== Streaming Size: {n_rows:,} rows ({len(payload) / 1024:.1f} KiB, {size_mib:.2f} MiB) ===")

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalStorageBackend(tmpdir)
            key = f"bench/v1_{n_rows}.csv"

            ms_write, peak_write = measure(
                lambda k=key, p=payload: store.put_stream(k, io.BytesIO(p))
            )
            ms_read, peak_read = measure(lambda k=key: sum(len(c) for c in store.iter_chunks(k, 65_536)))
            ms_inspect, peak_inspect = measure(lambda p=payload: inspect_dataset_bytes(p, "csv"))
            ms_val, peak_val = measure(
                lambda p=payload: validate_chunks(
                    iter_dataframe_chunks_from_bytes(p, "csv", chunk_size=10_000), rules
                )
            )

        for label, ms, peak in [
            ("storage_put_stream", ms_write, peak_write),
            ("storage_iter_chunks_64k", ms_read, peak_read),
            ("inspect_dataset_bytes", ms_inspect, peak_inspect),
            ("validate_chunks_10k", ms_val, peak_val),
        ]:
            rows_per_s = n_rows / max(ms / 1000.0, 1e-6)
            print(f"  {label:<24} {ms:8.2f} ms | {rows_per_s:10,.0f} rows/s | peak {peak:6.2f} MiB")


if __name__ == "__main__":
    main()
