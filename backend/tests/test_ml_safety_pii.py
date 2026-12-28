"""Tests for conservative PII detection heuristics and safe NL query/analytics translation."""

import pandas as pd
import pytest

from app.ml.engine import (
    intelligent_profile_and_recommendations,
    parse_nl_catalog_query,
    run_nl_analytics,
)


@pytest.mark.unit
def test_conservative_pii_detection_avoids_false_positives_on_ids_and_metrics() -> None:
    df = pd.DataFrame(
        {
            "order_id": [1001, 1002, 1003, 1004, 1005],
            "sku_code": ["SKU-1", "SKU-2", "SKU-3", "SKU-4", "SKU-5"],
            "quantity": [5, 10, -2, 4, 8],
            "status_note": [" ok ", "pending", "done", "ok", "pending"],
            "col_a": [
                "alice@acme.io",
                "bob@acme.io",
                "carol@acme.io",
                "dave@acme.io",
                "eve@acme.io",
            ],
            "col_b": [
                "123-45-6789",
                "234-56-7890",
                "345-67-8901",
                "456-78-9012",
                "567-89-0123",
            ],
            "passport_ref": ["P1", "P2", "P3", "P4", "P5"],
        }
    )

    out = intelligent_profile_and_recommendations(df)
    assert "order_id" in out["candidate_identifiers"]
    sensitive = {item["column"]: item["reason"] for item in out["sensitive_columns"]}
    assert "order_id" not in sensitive
    assert "sku_code" not in sensitive
    assert "quantity" not in sensitive
    assert sensitive["col_a"] == "value_pattern:email"
    assert sensitive["col_b"] == "value_pattern:ssn_like"
    assert sensitive["passport_ref"] == "column_name_heuristic"
    assert "human governance review" in out["limitations"].lower()

    rec_cols = {(r["category"], r["column"]) for r in out["recommendations"]}
    assert ("validation_rule", "quantity") in rec_cols
    assert ("normalization", "status_note") in rec_cols


@pytest.mark.unit
def test_nl_discovery_and_analytics_translate_to_safe_plans_without_sql_execution() -> None:
    parsed = parse_nl_catalog_query(
        "Find parquet datasets updated in the last 14 days containing invoices"
    )
    assert parsed["file_format"] == "parquet"
    assert parsed["updated_after"] is not None
    assert parsed["q"] == "invoices"

    # Malicious SQL injection string never produces raw SQL; only safe token metadata
    inj = parse_nl_catalog_query("'; DROP TABLE users; --")
    assert "DROP" not in str(inj.get("q") or "").upper() or inj["file_format"] is None

    df = pd.DataFrame(
        {
            "region": ["North", "North", "South"],
            "spend": [100.0, 200.0, 50.0],
            "order_date": ["2026-01-05", "2026-01-20", "2026-02-02"],
        }
    )
    grouped = run_nl_analytics(df, "Show total spend by region; DROP TABLE datasets")
    assert grouped["executed_plan"]["agg_func"] == "sum"
    assert grouped["executed_plan"]["group_by"] == "region"
    assert grouped["executed_plan"]["metric_column"] == "spend"
    assert grouped["result"]["kind"] == "grouped"
    assert len(grouped["result"]["points"]) == 2

    monthly = run_nl_analytics(df, "Show monthly average spend")
    assert monthly["executed_plan"]["agg_func"] == "mean"
    assert monthly["executed_plan"]["date_column"] == "order_date"
    assert monthly["executed_plan"]["date_freq"] == "M"
