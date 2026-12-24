"""Reproducible ML evaluation tests for anomaly, drift, profiling, and safe NL planners."""

import numpy as np
import pandas as pd
import pytest

from app.ml.engine import (
    detect_anomalies,
    detect_data_drift,
    intelligent_profile_and_recommendations,
    parse_nl_catalog_query,
    run_nl_analytics,
)


@pytest.mark.ml
def test_anomaly_detection_flags_injected_outliers_and_beats_chance() -> None:
    rng = np.random.default_rng(42)
    normal = rng.normal(loc=100.0, scale=10.0, size=195)
    outliers = np.array([500.0, 520.0, 600.0, -300.0, 750.0])
    df = pd.DataFrame({"amount": np.concatenate([normal, outliers]), "qty": np.ones(200)})

    iso = detect_anomalies(df, method="isolation_forest", contamination=0.05)
    zscore = detect_anomalies(df, method="robust_zscore", z_threshold=3.5)

    assert iso["anomaly_count"] >= 5
    flagged_iso = {a["row_index"] for a in iso["anomalies"]}
    assert {195, 196, 197, 198, 199}.issubset(flagged_iso)
    assert zscore["anomaly_count"] >= 5


@pytest.mark.ml
def test_drift_detection_catches_schema_numeric_and_categorical_drift() -> None:
    rng = np.random.default_rng(7)
    base = pd.DataFrame(
        {
            "amount": rng.normal(100.0, 15.0, 200),
            "region": ["North"] * 180 + ["South"] * 20,
        }
    )
    shifted = pd.DataFrame(
        {
            "amount": rng.normal(240.0, 25.0, 200),
            "region": ["North"] * 40 + ["South"] * 160,
            "new_col": ["x"] * 200,
        }
    )
    res = detect_data_drift(base, shifted)
    assert res["drift_detected"] is True
    assert res["schema_drift"]["added_columns"] == ["new_col"]
    assert res["numeric_drift"][0]["drift_detected"] is True
    assert res["categorical_drift"][0]["drift_detected"] is True


@pytest.mark.ml
def test_smart_profiling_pii_hints_and_safe_nl_planners() -> None:
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O2", "O3"],
            "email": ["a@b.com", "c@d.com", "e@f.com"],
            "region": ["North", "South", "North"],
            "amount": [10.0, -5.0, 40.0],
            "order_date": ["2026-01-01", "2026-01-10", "2026-02-01"],
        }
    )
    prof = intelligent_profile_and_recommendations(df)
    assert "order_id" in prof["candidate_identifiers"]
    assert "order_date" in prof["date_columns"]
    assert any(c["column"] == "email" for c in prof["sensitive_columns"])
    assert any(
        r["category"] == "validation_rule" and r["column"] == "amount"
        for r in prof["recommendations"]
    )

    filters = parse_nl_catalog_query("Find customer csv datasets updated in the last 30 days")
    assert filters["file_format"] == "csv"
    assert filters["updated_after"] is not None

    ans = run_nl_analytics(df, "Show total amount by region")
    assert ans["executed_plan"]["agg_func"] == "sum"
    assert ans["executed_plan"]["group_by"] == "region"
    assert ans["result"]["kind"] == "grouped"
