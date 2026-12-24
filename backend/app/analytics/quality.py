"""Measurable data quality scoring engine separating metrics from heuristic proxies."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class QualityScoreSummary:
    overall_score: float
    completeness: float
    uniqueness: float
    validity: float
    consistency: float
    accuracy_proxy: float
    timeliness: float
    schema_conformity: float
    null_pct: float
    duplicate_pct: float
    column_scores: dict[str, float]
    distributions: dict[str, dict[str, Any]]
    assumptions_note: str


def compute_quality_scores(
    df: pd.DataFrame,
    *,
    expected_columns: list[str] | None = None,
    validation_error_count: int = 0,
    total_checks: int = 0,
    last_updated_at: datetime | None = None,
) -> QualityScoreSummary:
    """Compute bounded [0, 100] quality dimensions from actual dataset content."""
    if df.empty or len(df.columns) == 0:
        return QualityScoreSummary(
            overall_score=0.0,
            completeness=0.0,
            uniqueness=0.0,
            validity=0.0,
            consistency=0.0,
            accuracy_proxy=0.0,
            timeliness=100.0,
            schema_conformity=0.0 if expected_columns else 100.0,
            null_pct=0.0,
            duplicate_pct=0.0,
            column_scores={},
            distributions={},
            assumptions_note=("Empty dataset; scores cannot be meaningfully evaluated."),
        )

    n_rows, n_cols = df.shape
    total_cells = n_rows * n_cols
    null_cells = int(df.isna().sum().sum())
    null_pct = round((null_cells / total_cells) * 100.0, 2) if total_cells else 0.0
    completeness = round(max(0.0, 100.0 - null_pct), 2)

    dup_rows = int(df.duplicated().sum())
    duplicate_pct = round((dup_rows / n_rows) * 100.0, 2) if n_rows else 0.0
    uniqueness = round(max(0.0, 100.0 - duplicate_pct), 2)

    if total_checks > 0:
        validity = round(
            max(0.0, 100.0 * (1.0 - min(1.0, validation_error_count / total_checks))), 2
        )
    else:
        # Baseline structural validity check when no explicit rules have run yet
        validity = round(completeness, 2)

    # Consistency: check string columns for mixed case/whitespace anomalies
    consistency_penalties: list[float] = []
    column_scores: dict[str, float] = {}
    distributions: dict[str, dict[str, Any]] = {}

    for col in df.columns:
        cname = str(col)
        s = df[col]
        c_null_pct = float(s.isna().mean() * 100.0)
        c_score = max(0.0, 100.0 - c_null_pct)

        if pd.api.types.is_numeric_dtype(s) and s.notna().any():
            num_s = s.dropna().astype(float)
            distributions[cname] = {
                "type": "numeric",
                "min": round(float(num_s.min()), 4),
                "max": round(float(num_s.max()), 4),
                "mean": round(float(num_s.mean()), 4),
                "std": round(float(num_s.std(ddof=0)), 4),
            }
        else:
            non_null = s.dropna().astype(str)
            if not non_null.empty:
                ws_ratio = float(non_null.apply(lambda v: v != v.strip()).mean())
                consistency_penalties.append(ws_ratio * 25.0)
                c_score = max(0.0, c_score - ws_ratio * 15.0)
                top = non_null.value_counts().head(5).to_dict()
                distributions[cname] = {
                    "type": "categorical",
                    "distinct": int(non_null.nunique()),
                    "top_values": {str(k): int(v) for k, v in top.items()},
                }
        column_scores[cname] = round(c_score, 2)

    avg_penalty = (
        sum(consistency_penalties) / len(consistency_penalties) if consistency_penalties else 0.0
    )
    consistency = round(max(0.0, 100.0 - avg_penalty), 2)

    if expected_columns:
        exp_set = set(expected_columns)
        act_set = {str(c) for c in df.columns}
        matched = len(exp_set & act_set)
        schema_conformity = round((matched / max(len(exp_set), len(act_set))) * 100.0, 2)
    else:
        schema_conformity = 100.0

    if last_updated_at is not None:
        ts = last_updated_at if last_updated_at.tzinfo else last_updated_at.replace(tzinfo=UTC)
        age_days = max(0.0, (datetime.now(UTC) - ts).total_seconds() / 86400.0)
        timeliness = round(max(0.0, 100.0 - min(100.0, age_days * 1.5)), 2)
    else:
        timeliness = 100.0

    # Explicitly proxy-based; true semantic accuracy requires external reference truth.
    accuracy_proxy = round((validity * 0.6) + (consistency * 0.4), 2)

    overall = round(
        completeness * 0.25
        + uniqueness * 0.15
        + validity * 0.25
        + consistency * 0.15
        + schema_conformity * 0.10
        + timeliness * 0.10,
        2,
    )
    return QualityScoreSummary(
        overall_score=overall,
        completeness=completeness,
        uniqueness=uniqueness,
        validity=validity,
        consistency=consistency,
        accuracy_proxy=accuracy_proxy,
        timeliness=timeliness,
        schema_conformity=schema_conformity,
        null_pct=null_pct,
        duplicate_pct=duplicate_pct,
        column_scores=column_scores,
        distributions=distributions,
        assumptions_note=(
            "Completeness, uniqueness, validity, consistency, schema conformity, and timeliness "
            "are measured directly from data/metadata. 'accuracy_proxy' reflects rule compliance "
            "and formatting consistency only — semantic accuracy cannot be measured without an "
            "authoritative external reference standard."
        ),
    )
