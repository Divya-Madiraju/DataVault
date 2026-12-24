# Performance Benchmarks

Measured locally using the reproducible benchmark script [`scripts/benchmark.py`](../scripts/benchmark.py) with synthetic data generated via `np.random.default_rng(42)` (5 columns: string ID, categorical `region`, numeric `amount`, integer `qty`, ISO timestamp `date`).

## Environment & Test Conditions

- **Runtime:** Python `3.14.4`
- **Operating System:** `Windows-11-10.0.26300-SP0`
- **Memory Profiling:** Python `tracemalloc` peak memory allocation delta per operation
- **Isolation Forest Cap:** In `scripts/benchmark.py`, `detect_anomalies` is evaluated on `min(dataset_size, 10_000)` rows (`n_estimators=100`, `contamination=0.05`, `random_state=42`).
- **Date Run:** 2026-12-24

> Note: Single-run microbenchmarks reflect in-process DataFrame compute latency on the host machine above, excluding network I/O, TLS overhead, S3/MinIO transfer, and PostgreSQL persistence latency. Hardware CPU/RAM specs and production load numbers were not measured under multi-user concurrency.

## Measured Results

### 1,000 rows (`42.5 KiB` CSV)

| Operation | Latency (ms) | Throughput (rows/s) | Peak Memory Delta (MiB) |
| --- | ---: | ---: | ---: |
| `validate_dataframe` (3 rules) | 17.95 | 55,721 | 0.18 |
| `compute_quality_scores` | 14.73 | 67,870 | 0.09 |
| `build_dataset_profile` | 18.52 | 53,981 | 0.09 |
| `transform_group_agg` (`region` -> `sum(amount)`) | 3.41 | 293,212 | 0.10 |
| `anomaly_isolation_forest` (1,000 rows) | 1,224.41 | 817 | 0.67 |

### 10,000 rows (`434.8 KiB` CSV)

| Operation | Latency (ms) | Throughput (rows/s) | Peak Memory Delta (MiB) |
| --- | ---: | ---: | ---: |
| `validate_dataframe` (3 rules) | 64.93 | 154,006 | 1.53 |
| `compute_quality_scores` | 33.75 | 296,309 | 0.84 |
| `build_dataset_profile` | 31.42 | 318,280 | 0.64 |
| `transform_group_agg` (`region` -> `sum(amount)`) | 4.97 | 2,010,737 | 0.80 |
| `anomaly_isolation_forest` (10,000 rows) | 1,434.08 | 6,973 | 1.51 |

### 50,000 rows (`2,216.5 KiB` CSV)

| Operation | Latency (ms) | Throughput (rows/s) | Peak Memory Delta (MiB) |
| --- | ---: | ---: | ---: |
| `validate_dataframe` (3 rules) | 85.88 | 582,187 | 2.33 |
| `compute_quality_scores` | 151.05 | 331,026 | 3.80 |
| `build_dataset_profile` | 96.37 | 518,835 | 3.12 |
| `transform_group_agg` (`region` -> `sum(amount)`) | 8.33 | 6,002,977 | 3.69 |
| `anomaly_isolation_forest` (capped at 10,000 rows) | 1,529.60 | 6,538 | 1.51 |

## Observations & Scaling Notes

1. **Vectorized Pandas operations scale sub-linearly from 1k to 50k rows**: `validate_dataframe`, `build_dataset_profile`, and `transform_group_agg` amortize Python/Pandas call overhead effectively at 50k rows (85.88 ms, 96.37 ms, and 8.33 ms respectively) with peak allocation deltas under 4 MiB.
2. **Isolation Forest dominates latency**: `scikit-learn` `IsolationForest` takes ~1.2–1.5 s largely due to model initialization and tree building overhead. Production API routes should execute ML jobs on bounded samples or Celery background workers for large datasets.
3. **What is not yet benchmarked**:
   - Multi-GB streaming upload/download throughput against S3/MinIO.
   - Concurrent multi-tenant API load testing (e.g., Locust/k6).
   - PostgreSQL catalog full-text search latency across 100k+ dataset records.
   - End-to-end Celery worker throughput with Redis broker.

## Reproducing

```bash
python scripts/benchmark.py
```
