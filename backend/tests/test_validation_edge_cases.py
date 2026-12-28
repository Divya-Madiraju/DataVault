"""Edge-case unit tests for chunked validation rules, AST safety, and issue capping."""

import pandas as pd
import pytest

from app.validation.engine import MAX_ISSUES_PER_RULE, RuleSpec, validate_chunks, validate_dataframe


@pytest.mark.unit
def test_multichunk_uniqueness_referential_regex_date_and_safe_expressions() -> None:
    chunk1 = pd.DataFrame(
        {
            "id": ["u1", "u2"],
            "sku": ["SKU-10", "BADSKU"],
            "dept_id": ["D1", "ORPHAN"],
            "created": ["2026-01-01", "not-a-date"],
            "total": [100, 50],
            "discount": [10, 75],
            "extra_col": ["x", "y"],
        }
    )
    chunk2 = pd.DataFrame(
        {
            "id": ["u1", "u3"],  # duplicate across chunks!
            "sku": ["SKU-20", "SKU-30"],
            "dept_id": ["D2", "D1"],
            "created": ["2026-02-01", "2026-02-02"],
            "total": [80, 90],
            "discount": [5, 10],
            "extra_col": ["x", "z"],
        }
    )
    # Row u1 identical in chunk2 matches no_duplicate_rows across chunks
    chunk2.loc[0, "sku"] = "SKU-10"
    chunk2.loc[0, "dept_id"] = "D1"
    chunk2.loc[0, "created"] = "2026-01-01"
    chunk2.loc[0, "total"] = 100
    chunk2.loc[0, "discount"] = 10
    chunk2.loc[0, "extra_col"] = "x"

    rules = [
        RuleSpec("uniq_id", "unique", "id"),
        RuleSpec("dup_rows", "no_duplicate_rows"),
        RuleSpec("sku_fmt", "regex", "sku", parameters={"pattern": r"^SKU-\d+$"}),
        RuleSpec("dept_ref", "referential_integrity", "dept_id"),
        RuleSpec("dt_valid", "valid_date", "created"),
        RuleSpec(
            "disc_ok", "custom_expression", None, parameters={"expression": "discount <= total"}
        ),
        RuleSpec(
            "unsafe_expr",
            "custom_expression",
            None,
            parameters={"expression": "__import__('os').system('echo pwned')"},
        ),
        RuleSpec(
            "strict_cols",
            "no_unexpected_columns",
            None,
            parameters={"columns": ["id", "sku", "dept_id", "created", "total", "discount"]},
        ),
        RuleSpec(
            "exact_schema",
            "schema_match",
            None,
            parameters={"columns": ["id", "sku", "dept_id", "created", "total", "discount"]},
        ),
    ]

    report = validate_chunks(
        [chunk1, chunk2],
        rules,
        reference_values={"dept_id": {"D1", "D2"}},
    )
    by_name = {r.rule_name: r for r in report.results}

    assert report.total_rows_checked == 4
    assert by_name["uniq_id"].failed_count == 1
    assert by_name["dup_rows"].failed_count == 1
    assert by_name["sku_fmt"].failed_count == 1
    assert by_name["dept_ref"].failed_count == 1
    assert by_name["dt_valid"].failed_count == 1
    assert by_name["disc_ok"].failed_count == 1
    assert by_name["unsafe_expr"].passed is False
    assert "binary comparison" in by_name["unsafe_expr"].message.lower()
    assert by_name["strict_cols"].failed_count == 1
    assert by_name["exact_schema"].failed_count == 1

    # Duplicate cross-chunk unique issue points cleanly to row index 2 (chunk2 row 0)
    uniq_issues = [i for i in report.issues if i.rule_name == "uniq_id"]
    assert len(uniq_issues) == 1
    assert uniq_issues[0].row_index == 2


@pytest.mark.unit
def test_duplicate_column_headers_and_issue_record_capping() -> None:
    dup_df = pd.DataFrame([[1, 2]], columns=["id", "id"])
    dup_report = validate_dataframe(dup_df, [RuleSpec("no_dup_cols", "no_duplicate_columns")])
    assert dup_report.results[0].passed is False
    assert dup_report.results[0].failed_count == 1

    many_nulls = pd.DataFrame({"val": [None] * 120})
    cap_report = validate_dataframe(many_nulls, [RuleSpec("nn_cap", "not_null", "val")])
    assert cap_report.total_rows_checked == 120
    assert cap_report.results[0].failed_count == 120
    assert cap_report.error_count == 120
    assert len([i for i in cap_report.issues if i.rule_name == "nn_cap"]) == MAX_ISSUES_PER_RULE
