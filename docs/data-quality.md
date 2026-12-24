# Data Quality Intelligence

DataVault computes seven quality indicators bounded to `[0, 100]` (`backend/app/analytics/quality.py`):

| Dimension | Measurement Type | Basis |
| --- | --- | --- |
| **Completeness** | Measured | `100 - null_cell_percentage` across all cells. |
| **Uniqueness** | Measured | `100 - duplicate_row_percentage`. |
| **Validity** | Measured | Rule compliance rate from validation runs (defaults to completeness before first validation run). |
| **Consistency** | Measured | Penalizes leading/trailing whitespace inconsistencies in string columns. |
| **Schema Conformity** | Measured | Fraction of expected columns matching actual dataset columns. |
| **Timeliness** | Measured | Decays linearly based on age since last update (`1.5 pts/day`, floor `0`). |
| **Accuracy Proxy** | **Heuristic Proxy** | Weighted blend (`0.6 * validity + 0.4 * consistency`). |

> **Important Epistemic Distinction:** True *semantic accuracy* (whether recorded numbers correspond to real-world facts) cannot be computed without an authoritative external ground-truth reference dataset. DataVault explicitly labels `accuracy_proxy` as a proxy and records `assumptions_note` on every persisted `QualityMetric` snapshot.

## Overall Score Formula

```
overall = 0.25 * completeness
        + 0.15 * uniqueness
        + 0.25 * validity
        + 0.15 * consistency
        + 0.10 * schema_conformity
        + 0.10 * timeliness
```
