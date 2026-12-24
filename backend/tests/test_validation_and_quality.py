"""Unit tests for chunked validation engine and data quality scoring."""

import pandas as pd
import pytest

from app.analytics.quality import compute_quality_scores
from app.validation.engine import RuleSpec, validate_dataframe


@pytest.mark.unit
def test_validation_engine_covers_core_rules_and_safe_expressions() -> None:
    df = pd.DataFrame(
        {
            "id": ["1", "2", "2", "4"],
            "amount": [100.0, -5.0, 50.0, None],
            "discount": [10.0, 20.0, 10.0, 0.0],
            "email": ["a@b.com", "not-an-email", "c@d.com", "e@f.com"],
            "status": ["paid", "paid", "bad_status", "pending"],
            "date": ["2026-01-01", "not-a-date", "2026-01-03", "2026-01-04"],
            "ref_code": ["R1", "R2", "R99", "R1"],
        }
    )
    rules = [
        RuleSpec(
            name="req_cols",
            rule_type="required_columns",
            parameters={"columns": ["id", "amount", "missing_col"]},
        ),
        RuleSpec(name="id_unique", rule_type="unique", column_name="id"),
        RuleSpec(name="amt_not_null", rule_type="not_null", column_name="amount"),
        RuleSpec(
            name="amt_range",
            rule_type="range",
            column_name="amount",
            parameters={"min": 0, "max": 1000},
        ),
        RuleSpec(
            name="email_regex",
            rule_type="regex",
            column_name="email",
            parameters={"pattern": r"^[^@]+@[^@]+\.[^@]+$"},
        ),
        RuleSpec(
            name="status_enum",
            rule_type="allowed_values",
            column_name="status",
            parameters={"values": ["paid", "pending"]},
        ),
        RuleSpec(name="date_valid", rule_type="valid_date", column_name="date"),
        RuleSpec(
            name="ref_fk",
            rule_type="referential_integrity",
            column_name="ref_code",
            parameters={"reference_key": "refs"},
        ),
        RuleSpec(
            name="amt_gt_disc",
            rule_type="custom_expression",
            parameters={"expression": "amount >= discount"},
        ),
    ]
    report = validate_dataframe(df, rules, reference_values={"refs": {"R1", "R2"}})
    assert report.total_rows_checked == 4
    by_name = {r.rule_name: r for r in report.results}
    assert by_name["req_cols"].passed is False
    assert by_name["id_unique"].failed_count == 1
    assert by_name["amt_not_null"].failed_count == 1
    assert by_name["amt_range"].failed_count == 1
    assert by_name["email_regex"].failed_count == 1
    assert by_name["status_enum"].failed_count == 1
    assert by_name["date_valid"].failed_count == 1
    assert by_name["ref_fk"].failed_count == 1
    assert by_name["amt_gt_disc"].failed_count >= 2


@pytest.mark.security
def test_validation_rejects_unsafe_custom_expression() -> None:
    df = pd.DataFrame({"a": [1, 2]})
    rule = RuleSpec(
        name="bad_expr",
        rule_type="custom_expression",
        parameters={"expression": "__import__('os').system('echo hi')"},
    )
    report = validate_dataframe(df, [rule])
    assert report.results[0].passed is False


@pytest.mark.unit
def test_quality_scoring_metrics_and_proxy_disclosure() -> None:
    df = pd.DataFrame(
        {
            "id": [1, 2, 2, 3],
            "val": [10.0, 20.0, 20.0, None],
            "label": ["ok", "ok", "ok", " ok "],
        }
    )
    q = compute_quality_scores(
        df,
        expected_columns=["id", "val", "label", "extra"],
        validation_error_count=2,
        total_checks=20,
    )
    assert 0.0 <= q.overall_score <= 100.0
    assert q.duplicate_pct == 25.0
    assert q.schema_conformity == 75.0
    assert q.validity == 90.0
    assert "semantic accuracy" in q.assumptions_note.lower()
