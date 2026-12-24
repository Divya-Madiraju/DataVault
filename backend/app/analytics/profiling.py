"""Server-side dataset profiling, distributions, correlations, and safe aggregations."""

from typing import Any

import numpy as np
import pandas as pd

from app.core.exceptions import BadRequestError


def build_dataset_profile(df: pd.DataFrame) -> dict[str, Any]:
    """Compute descriptive stats, histograms, box plots, correlations, and missing analysis."""
    if df.empty:
        return {
            "row_count": 0,
            "column_count": len(df.columns),
            "numeric_columns": [],
            "categorical_columns": [],
            "missing_summary": {},
            "correlation_matrix": {"columns": [], "matrix": []},
            "columns": {},
        }

    numeric_cols: list[str] = []
    categorical_cols: list[str] = []
    missing_summary: dict[str, dict[str, Any]] = {}
    columns_profile: dict[str, dict[str, Any]] = {}

    for col in df.columns:
        cname = str(col)
        s = df[col]
        null_cnt = int(s.isna().sum())
        total = len(s)
        missing_summary[cname] = {
            "null_count": null_cnt,
            "null_pct": round((null_cnt / total) * 100.0, 2) if total else 0.0,
        }

        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            numeric_cols.append(cname)
            clean = s.dropna().astype(float)
            if clean.empty:
                columns_profile[cname] = {"type": "numeric", "count": 0}
                continue
            q1 = float(clean.quantile(0.25))
            median = float(clean.quantile(0.50))
            q3 = float(clean.quantile(0.75))
            iqr = q3 - q1
            low_fence = q1 - 1.5 * iqr
            high_fence = q3 + 1.5 * iqr
            outlier_count = int(((clean < low_fence) | (clean > high_fence)).sum())

            counts, edges = np.histogram(
                clean.to_numpy(), bins=min(10, max(3, int(np.sqrt(len(clean)))))
            )
            histogram = [
                {
                    "bin": f"{edges[i]:.2f}-{edges[i + 1]:.2f}",
                    "count": int(counts[i]),
                    "start": round(float(edges[i]), 4),
                    "end": round(float(edges[i + 1]), 4),
                }
                for i in range(len(counts))
            ]
            columns_profile[cname] = {
                "type": "numeric",
                "count": int(len(clean)),
                "min": round(float(clean.min()), 4),
                "max": round(float(clean.max()), 4),
                "mean": round(float(clean.mean()), 4),
                "std": round(float(clean.std(ddof=0)), 4),
                "q1": round(q1, 4),
                "median": round(median, 4),
                "q3": round(q3, 4),
                "iqr": round(iqr, 4),
                "outlier_count": outlier_count,
                "histogram": histogram,
            }
        else:
            categorical_cols.append(cname)
            clean_cat = s.dropna().astype(str)
            vc = clean_cat.value_counts().head(10)
            columns_profile[cname] = {
                "type": "categorical",
                "count": int(len(clean_cat)),
                "distinct": int(clean_cat.nunique()),
                "top_values": [{"value": str(k), "count": int(v)} for k, v in vc.items()],
            }

    corr_cols = numeric_cols[:12]
    corr_matrix: list[list[float]] = []
    if len(corr_cols) >= 2:
        corr_df = df[corr_cols].corr(numeric_only=True).fillna(0.0)
        corr_matrix = [[round(float(val), 4) for val in row] for row in corr_df.to_numpy()]

    return {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "missing_summary": missing_summary,
        "correlation_matrix": {"columns": corr_cols, "matrix": corr_matrix},
        "columns": columns_profile,
    }


def run_safe_aggregation(
    df: pd.DataFrame,
    *,
    group_by: str | None = None,
    metric_column: str | None = None,
    agg_func: str = "count",
    date_column: str | None = None,
    date_freq: str = "M",
    limit: int = 50,
) -> dict[str, Any]:
    """Compute bounded, server-side aggregated chart data without raw SQL."""
    allowed_aggs = {"count", "sum", "mean", "min", "max", "median"}
    fn = agg_func.lower()
    if fn not in allowed_aggs:
        raise BadRequestError(f"Unsupported aggregation '{agg_func}'.")

    if date_column:
        if date_column not in df.columns:
            raise BadRequestError(f"Date column '{date_column}' not found.")
        tmp = df.copy()
        tmp["_period"] = pd.to_datetime(tmp[date_column], errors="coerce", format="mixed")
        tmp = tmp.dropna(subset=["_period"])
        freq_map = {"D": "D", "W": "W", "M": "ME", "Q": "QE", "Y": "YE"}
        pd_freq = freq_map.get(date_freq.upper(), "ME")
        if metric_column and metric_column in tmp.columns and fn != "count":
            tmp["_metric"] = pd.to_numeric(tmp[metric_column], errors="coerce")
            series = tmp.set_index("_period").resample(pd_freq)["_metric"].agg(fn).fillna(0.0)
        else:
            series = tmp.set_index("_period").resample(pd_freq).size()
        points = [
            {"label": idx.strftime("%Y-%m-%d"), "value": round(float(val), 4)}
            for idx, val in list(series.items())[:limit]
        ]
        return {"kind": "time_series", "aggregation": fn, "points": points}

    if group_by:
        if group_by not in df.columns:
            raise BadRequestError(f"Group column '{group_by}' not found.")
        if metric_column and metric_column in df.columns and fn != "count":
            tmp = df.copy()
            tmp["_metric"] = pd.to_numeric(tmp[metric_column], errors="coerce")
            grouped = (
                tmp.groupby(group_by, dropna=False)["_metric"]
                .agg(fn)
                .fillna(0.0)
                .sort_values(ascending=False)
                .head(limit)
            )
        else:
            grouped = df[group_by].astype(str).value_counts().head(limit)
        points = [
            {"label": str(idx), "value": round(float(val), 4)} for idx, val in grouped.items()
        ]
        return {"kind": "grouped", "group_by": group_by, "aggregation": fn, "points": points}

    if metric_column and metric_column in df.columns and fn != "count":
        s = pd.to_numeric(df[metric_column], errors="coerce").dropna()
        val = float(getattr(s, fn)()) if not s.empty else 0.0
        return {
            "kind": "scalar",
            "metric": metric_column,
            "aggregation": fn,
            "value": round(val, 4),
        }

    return {"kind": "scalar", "aggregation": "count", "value": int(len(df))}
