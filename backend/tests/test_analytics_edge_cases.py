"""Unit tests for server-side dataset profiling, correlations, and time-series aggregations."""

import math

import pandas as pd
import pytest

from app.analytics.profiling import build_dataset_profile, run_safe_aggregation
from app.core.exceptions import BadRequestError


@pytest.mark.unit
def test_build_dataset_profile_handles_empty_constant_and_outlier_series() -> None:
    empty_prof = build_dataset_profile(pd.DataFrame({"a": [], "b": []}))
    assert empty_prof["row_count"] == 0
    assert empty_prof["correlation_matrix"]["matrix"] == []

    df = pd.DataFrame(
        {
            "const_val": [5.0, 5.0, 5.0, 5.0, 5.0],
            "amount": [10.0, 12.0, 11.0, 13.0, 500.0],
            "all_nan_num": pd.Series([None, None, None, None, None], dtype="float64"),
            "region": ["North", "South", "North", None, "East"],
        }
    )
    prof = build_dataset_profile(df)
    assert prof["row_count"] == 5
    assert prof["columns"]["amount"]["outlier_count"] == 1
    assert prof["columns"]["all_nan_num"]["count"] == 0
    assert prof["missing_summary"]["region"]["null_count"] == 1
    assert prof["columns"]["region"]["distinct"] == 3

    # Constant columns produce finite 0.0 correlations rather than JSON-breaking NaN
    for row in prof["correlation_matrix"]["matrix"]:
        assert all(math.isfinite(cell) for cell in row)


@pytest.mark.unit
def test_run_safe_aggregation_resampling_grouped_scalar_and_errors() -> None:
    df = pd.DataFrame(
        {
            "ts": ["2026-01-05", "2026-01-18", "2026-02-10", "2026-04-02", "bad-date"],
            "dept": ["Eng", "Sales", "Eng", "Ops", "Eng"],
            "spend": [100.0, 40.0, 200.0, 60.0, None],
        }
    )

    for freq in ("D", "W", "M", "Q", "Y"):
        ts_res = run_safe_aggregation(
            df, date_column="ts", metric_column="spend", agg_func="sum", date_freq=freq
        )
        assert ts_res["kind"] == "time_series"
        assert len(ts_res["points"]) >= 1

    cnt_ts = run_safe_aggregation(df, date_column="ts", agg_func="count", date_freq="M")
    assert sum(p["value"] for p in cnt_ts["points"]) == 4

    grouped = run_safe_aggregation(
        df, group_by="dept", metric_column="spend", agg_func="mean", limit=2
    )
    assert grouped["kind"] == "grouped"
    assert len(grouped["points"]) == 2
    assert grouped["points"][0]["label"] == "Eng"

    scalar_med = run_safe_aggregation(df, metric_column="spend", agg_func="median")
    assert scalar_med["kind"] == "scalar"
    assert scalar_med["value"] == 80.0

    with pytest.raises(BadRequestError, match="Unsupported aggregation"):
        run_safe_aggregation(df, agg_func="exec_eval")

    with pytest.raises(BadRequestError, match="Date column"):
        run_safe_aggregation(df, date_column="missing_dt", agg_func="count")

    with pytest.raises(BadRequestError, match="Group column"):
        run_safe_aggregation(df, group_by="missing_grp", agg_func="count")
