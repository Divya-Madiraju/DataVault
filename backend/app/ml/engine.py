"""Anomaly detection, drift detection, smart profiling, recommendations, and safe NL planners."""

import math
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import IsolationForest

from app.analytics.profiling import run_safe_aggregation

_PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    "ssn_like": re.compile(r"^\d{3}-\d{2}-\d{4}$"),
    "phone": re.compile(r"^\+?[0-9\-\s()]{10,16}$"),
    "ipv4": re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$"),
}

_PII_NAME_HINTS = (
    "email",
    "phone",
    "ssn",
    "social_security",
    "passport",
    "credit_card",
    "card_number",
    "dob",
    "birth",
    "address",
    "patient",
    "salary",
)


def detect_anomalies(
    df: pd.DataFrame,
    *,
    method: str = "isolation_forest",
    contamination: float = 0.05,
    z_threshold: float = 3.0,
) -> dict[str, Any]:
    """Detect numeric anomalies using Isolation Forest or robust Z-score/IQR baseline."""
    t0 = time.perf_counter()
    num_cols = [
        str(c)
        for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]
    if not num_cols or len(df) < 10:
        return {
            "method": method,
            "total_rows": int(len(df)),
            "anomaly_count": 0,
            "anomaly_rate_pct": 0.0,
            "features_used": num_cols,
            "anomalies": [],
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
            "limitations": "Requires at least 10 rows and 1 numeric column.",
        }

    x_df = df[num_cols].apply(pd.to_numeric, errors="coerce")
    medians = x_df.median().fillna(0.0)
    x_filled = x_df.fillna(medians)
    x_vals = x_filled.to_numpy(dtype=float)

    if method == "isolation_forest":
        clf = IsolationForest(
            n_estimators=100,
            contamination=min(0.45, max(0.005, contamination)),
            random_state=42,
        )
        preds = clf.fit_predict(x_vals)
        scores = -clf.decision_function(x_vals)  # higher = more anomalous
        flagged_idx = np.flatnonzero(preds == -1)
    else:
        # Robust statistical baseline: modified Z-score via median/MAD
        med = np.median(x_vals, axis=0)
        mad = np.median(np.abs(x_vals - med), axis=0)
        safe_mad = np.where(mad == 0, np.std(x_vals, axis=0) + 1e-9, mad * 1.4826)
        z_scores = np.abs((x_vals - med) / safe_mad)
        scores = np.max(z_scores, axis=1)
        flagged_idx = np.flatnonzero(scores >= z_threshold)

    col_means = x_filled.mean()
    col_stds = x_filled.std(ddof=0).replace(0.0, 1.0)
    samples: list[dict[str, Any]] = []
    for idx in flagged_idx[:50]:
        row_z = ((x_filled.iloc[int(idx)] - col_means) / col_stds).abs()
        top_feat = str(row_z.idxmax())
        samples.append(
            {
                "row_index": int(idx),
                "score": round(float(scores[int(idx)]), 4),
                "top_driver_column": top_feat,
                "observed_value": round(float(x_filled.iloc[int(idx)][top_feat]), 4),
                "explanation": (
                    f"'{top_feat}' deviates {float(row_z[top_feat]):.2f} std from column mean."
                ),
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "method": method,
        "total_rows": int(len(df)),
        "anomaly_count": int(len(flagged_idx)),
        "anomaly_rate_pct": round((len(flagged_idx) / len(df)) * 100.0, 2),
        "features_used": num_cols,
        "anomalies": sorted(samples, key=lambda r: r["score"], reverse=True),
        "elapsed_ms": elapsed_ms,
        "baseline_note": (
            "Isolation Forest captures multivariate outliers; robust Z-score provides "
            "an interpretable univariate baseline for comparison."
        ),
    }


def _compute_psi(
    expected: np.ndarray[Any, Any], actual: np.ndarray[Any, Any], bins: int = 10
) -> float:
    quantiles = np.linspace(0, 1, bins + 1)
    edges = np.unique(np.quantile(expected, quantiles))
    if len(edges) < 2:
        return 0.0
    exp_cnt, _ = np.histogram(expected, bins=edges)
    act_cnt, _ = np.histogram(actual, bins=edges)
    eps = 1e-6
    exp_pct = np.clip(exp_cnt / max(1, len(expected)), eps, None)
    act_pct = np.clip(act_cnt / max(1, len(actual)), eps, None)
    return float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))


def detect_data_drift(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    *,
    ks_alpha: float = 0.05,
    psi_threshold: float = 0.2,
) -> dict[str, Any]:
    """Detect schema, numerical (KS + PSI), and categorical (JS divergence) drift."""
    base_cols = {str(c) for c in baseline_df.columns}
    curr_cols = {str(c) for c in current_df.columns}
    added_cols = sorted(curr_cols - base_cols)
    removed_cols = sorted(base_cols - curr_cols)
    shared_cols = sorted(base_cols & curr_cols)

    numeric_drift: list[dict[str, Any]] = []
    categorical_drift: list[dict[str, Any]] = []

    for col in shared_cols:
        b = baseline_df[col]
        c = current_df[col]
        if pd.api.types.is_numeric_dtype(b) and pd.api.types.is_numeric_dtype(c):
            bv = pd.to_numeric(b, errors="coerce").dropna().to_numpy(dtype=float)
            cv = pd.to_numeric(c, errors="coerce").dropna().to_numpy(dtype=float)
            if len(bv) < 5 or len(cv) < 5:
                continue
            ks_stat, p_val = stats.ks_2samp(bv, cv)
            psi = _compute_psi(bv, cv)
            drifted = bool(p_val < ks_alpha or psi >= psi_threshold)
            numeric_drift.append(
                {
                    "column": col,
                    "ks_statistic": round(float(ks_stat), 4),
                    "ks_p_value": round(float(p_val), 6),
                    "psi": round(psi, 4),
                    "baseline_mean": round(float(np.mean(bv)), 4),
                    "current_mean": round(float(np.mean(cv)), 4),
                    "drift_detected": drifted,
                }
            )
        else:
            b_dist = b.dropna().astype(str).value_counts(normalize=True)
            c_dist = c.dropna().astype(str).value_counts(normalize=True)
            cats = sorted(set(b_dist.index) | set(c_dist.index))[:50]
            if not cats:
                continue
            p = np.array([float(b_dist.get(k, 0.0)) for k in cats])
            q = np.array([float(c_dist.get(k, 0.0)) for k in cats])
            p = p / max(p.sum(), 1e-12)
            q = q / max(q.sum(), 1e-12)
            m = 0.5 * (p + q)
            kl_pm = float(
                np.sum(
                    np.where(
                        p > 0, p * np.log2(np.clip(p / np.clip(m, 1e-12, None), 1e-12, None)), 0.0
                    )
                )
            )
            kl_qm = float(
                np.sum(
                    np.where(
                        q > 0, q * np.log2(np.clip(q / np.clip(m, 1e-12, None), 1e-12, None)), 0.0
                    )
                )
            )
            js_div = math.sqrt(max(0.0, 0.5 * (kl_pm + kl_qm)))
            categorical_drift.append(
                {
                    "column": col,
                    "js_distance": round(js_div, 4),
                    "drift_detected": js_div >= 0.2,
                }
            )

    any_drift = bool(
        added_cols
        or removed_cols
        or any(r["drift_detected"] for r in numeric_drift)
        or any(r["drift_detected"] for r in categorical_drift)
    )
    return {
        "drift_detected": any_drift,
        "schema_drift": {"added_columns": added_cols, "removed_columns": removed_cols},
        "numeric_drift": numeric_drift,
        "categorical_drift": categorical_drift,
        "thresholds": {"ks_alpha": ks_alpha, "psi_threshold": psi_threshold, "js_threshold": 0.2},
    }


def intelligent_profile_and_recommendations(df: pd.DataFrame) -> dict[str, Any]:
    """Infer candidate IDs, date columns, conservative PII hints, and quality rules."""
    candidate_ids: list[str] = []
    date_columns: list[str] = []
    sensitive_columns: list[dict[str, str]] = []
    recommendations: list[dict[str, str]] = []

    if not df.empty and int(df.duplicated().sum()) > 0:
        dup_n = int(df.duplicated().sum())
        recommendations.append(
            {
                "category": "deduplication",
                "severity": "warning",
                "column": "*",
                "suggestion": (
                    f"Detected {dup_n} duplicate row(s). "
                    "Add a deduplicate ETL step or 'no_duplicate_rows' rule."
                ),
            }
        )

    for col in df.columns:
        cname = str(col)
        low_name = cname.lower()
        s = df[col]
        non_null = s.dropna()
        null_rate = float(s.isna().mean())

        if null_rate > 0.0:
            recommendations.append(
                {
                    "category": "null_handling",
                    "severity": "warning" if null_rate > 0.1 else "info",
                    "column": cname,
                    "suggestion": (
                        f"Column '{cname}' has {null_rate * 100:.1f}% missing values. "
                        "Consider a 'not_null' rule or fill_median/drop strategy."
                    ),
                }
            )

        if (
            not non_null.empty
            and non_null.nunique() == len(df)
            and null_rate == 0.0
            and any(k in low_name for k in ("id", "sku", "code", "key", "uuid"))
        ):
            candidate_ids.append(cname)
            recommendations.append(
                {
                    "category": "validation_rule",
                    "severity": "info",
                    "column": cname,
                    "suggestion": (
                        f"Candidate identifier '{cname}': enable 'unique' + 'not_null' rules."
                    ),
                }
            )

        if (
            pd.api.types.is_numeric_dtype(s)
            and not pd.api.types.is_bool_dtype(s)
            and not non_null.empty
        ):
            if float(non_null.min()) < 0 and any(
                k in low_name
                for k in ("amount", "price", "cost", "stock", "qty", "quantity", "age")
            ):
                recommendations.append(
                    {
                        "category": "validation_rule",
                        "severity": "error",
                        "column": cname,
                        "suggestion": (
                            f"Negative values found in '{cname}'. Add a range rule (min: 0)."
                        ),
                    }
                )
        elif not non_null.empty:
            sample = non_null.head(50).astype(str)
            if any(sample.apply(lambda v: v != v.strip())):
                recommendations.append(
                    {
                        "category": "normalization",
                        "severity": "info",
                        "column": cname,
                        "suggestion": (
                            f"Inconsistent whitespace in '{cname}'. "
                            "Apply 'strip_lower' normalization."
                        ),
                    }
                )
            if sample.str.contains(r"[-/:]").mean() >= 0.85:
                parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
                if parsed.notna().mean() >= 0.85:
                    date_columns.append(cname)

            for pii_label, pat in _PII_PATTERNS.items():
                if sample.apply(lambda v, p=pat: bool(p.match(v.strip()))).mean() >= 0.6:
                    sensitive_columns.append(
                        {"column": cname, "reason": f"value_pattern:{pii_label}"}
                    )
                    break
            else:
                if any(hint in low_name for hint in _PII_NAME_HINTS):
                    sensitive_columns.append({"column": cname, "reason": "column_name_heuristic"})

    return {
        "candidate_identifiers": candidate_ids,
        "date_columns": date_columns,
        "sensitive_columns": sensitive_columns,
        "recommendations": recommendations,
        "limitations": (
            "Sensitive column detection uses conservative regex and column-name heuristics; "
            "human governance review is required for formal compliance classification."
        ),
    }


def parse_nl_catalog_query(query: str) -> dict[str, Any]:
    """Translate natural-language dataset discovery text into safe catalog search params."""
    text = query.lower()
    params: dict[str, Any] = {"q": None, "file_format": None, "updated_after": None, "tag": None}

    for fmt in ("csv", "json", "jsonl", "xlsx", "parquet", "txt", "zip"):
        if re.search(rf"\b{fmt}\b", text):
            params["file_format"] = fmt
            break

    days_match = re.search(r"last\s+(\d+)\s+days?", text)
    if days_match:
        days = min(3650, max(1, int(days_match.group(1))))
        params["updated_after"] = (datetime.now(UTC) - timedelta(days=days)).isoformat()

    stop_words = {
        "find",
        "show",
        "me",
        "datasets",
        "dataset",
        "updated",
        "in",
        "the",
        "last",
        "days",
        "day",
        "containing",
        "with",
        "from",
        "all",
        "and",
        "or",
        "that",
        "have",
        "csv",
        "json",
        "jsonl",
        "xlsx",
        "parquet",
        "txt",
        "zip",
    }
    tokens = [t for t in re.findall(r"[a-z0-9_]+", text) if t not in stop_words and not t.isdigit()]
    if tokens:
        params["q"] = tokens[0]
    return params


def run_nl_analytics(df: pd.DataFrame, question: str) -> dict[str, Any]:
    """Compile natural-language question into a safe read-only dataframe aggregation plan."""
    text = question.lower()
    agg_func = "count"
    if any(w in text for w in ("total", "sum")):
        agg_func = "sum"
    elif any(w in text for w in ("average", "avg", "mean")):
        agg_func = "mean"
    elif "max" in text or "highest" in text:
        agg_func = "max"
    elif "min" in text or "lowest" in text:
        agg_func = "min"

    cols_lower = {str(c).lower(): str(c) for c in df.columns}
    metric_col: str | None = None
    group_col: str | None = None
    date_col: str | None = None

    by_match = re.search(r"\bby\s+([a-z0-9_]+)", text)
    if by_match and by_match.group(1) in cols_lower:
        group_col = cols_lower[by_match.group(1)]

    for low, orig in cols_lower.items():
        if low in text:
            if pd.api.types.is_numeric_dtype(df[orig]) and metric_col is None:
                metric_col = orig
            elif "date" in low or "time" in low:
                date_col = orig
            elif group_col is None and orig != metric_col:
                group_col = orig

    wants_timeseries = any(
        w in text for w in ("monthly", "daily", "weekly", "trend", "over time")
    )
    if wants_timeseries and date_col is None:
        for low, orig in cols_lower.items():
            if "date" in low or "time" in low or "timestamp" in low:
                date_col = orig
                break

    use_date = date_col if wants_timeseries else None
    freq = "D" if "daily" in text else ("W" if "weekly" in text else "M")

    plan = {
        "group_by": group_col if not use_date else None,
        "metric_column": metric_col,
        "agg_func": agg_func,
        "date_column": use_date,
        "date_freq": freq,
    }
    result = run_safe_aggregation(df, **plan)  # type: ignore[arg-type]
    return {"question": question, "executed_plan": plan, "result": result}
