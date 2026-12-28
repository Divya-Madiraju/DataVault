"""Declarative chunk-based validation engine supporting 14+ rule types without eval()."""

import ast
import operator
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

MAX_ISSUES_PER_RULE = 50


@dataclass(frozen=True)
class RuleSpec:
    name: str
    rule_type: str
    column_name: str | None = None
    severity: str = "error"  # error | warning | info
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class IssueRecord:
    rule_name: str
    rule_type: str
    severity: str
    row_index: int | None
    column_name: str | None
    observed_value: str | None
    message: str


@dataclass
class RuleOutcome:
    rule_name: str
    rule_type: str
    column_name: str | None
    severity: str
    passed: bool
    failed_count: int
    checked_count: int
    message: str


@dataclass
class ValidationReport:
    total_rows_checked: int
    valid_rows: int
    invalid_rows: int
    warning_count: int
    error_count: int
    results: list[RuleOutcome]
    issues: list[IssueRecord]
    column_stats: dict[str, dict[str, Any]]


_SAFE_BIN_OPS: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _eval_safe_comparison(df: pd.DataFrame, expression: str) -> pd.Series:
    """Safely evaluate a single binary column comparison via AST (never calls eval)."""
    tree = ast.parse(expression, mode="eval")
    node = tree.body
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or len(node.comparators) != 1:
        raise ValueError("Custom expression must be a single binary comparison (e.g. a >= b).")
    op_func = _SAFE_BIN_OPS.get(type(node.ops[0]))
    if op_func is None:
        raise ValueError("Unsupported comparison operator in custom expression.")

    def _resolve(operand: ast.expr) -> Any:
        if isinstance(operand, ast.Name):
            if operand.id not in df.columns:
                raise ValueError(f"Unknown column '{operand.id}' in expression.")
            return df[operand.id]
        if isinstance(operand, ast.Constant) and isinstance(operand.value, (int, float, str, bool)):
            return operand.value
        raise ValueError("Only column names and scalar literals are permitted in expressions.")

    left = _resolve(node.left)
    right = _resolve(node.comparators[0])
    result: pd.Series = pd.Series(op_func(left, right), index=df.index).fillna(False).astype(bool)
    return result


def validate_dataframe(
    df: pd.DataFrame,
    rules: list[RuleSpec],
    *,
    reference_values: dict[str, set[str]] | None = None,
) -> ValidationReport:
    """Validate a DataFrame against declarative RuleSpecs and return row-level issues."""
    return validate_chunks([df], rules, reference_values=reference_values)


def validate_chunks(
    chunks: Iterable[pd.DataFrame],
    rules: list[RuleSpec],
    *,
    reference_values: dict[str, set[str]] | None = None,
) -> ValidationReport:
    """Execute validation rules incrementally across bounded DataFrame chunks."""
    ref_map = reference_values or {}
    total_rows = 0
    invalid_row_indices: set[int] = set()
    issues: list[IssueRecord] = []
    rule_failed: dict[int, int] = dict.fromkeys(range(len(rules)), 0)
    rule_checked: dict[int, int] = dict.fromkeys(range(len(rules)), 0)
    rule_notes: dict[int, str] = {}
    seen_unique: dict[int, set[str]] = {}
    seen_row_hashes: set[int] = set()
    schema_checked: set[int] = set()
    col_nulls: dict[str, int] = {}
    col_counts: dict[str, int] = {}
    col_uniques: dict[str, set[str]] = {}

    def _add_issue(idx: int, spec: RuleSpec, row_idx: int | None, val: Any, msg: str) -> None:
        if len([x for x in issues if x.rule_name == spec.name]) < MAX_ISSUES_PER_RULE:
            issues.append(
                IssueRecord(
                    rule_name=spec.name,
                    rule_type=spec.rule_type,
                    severity=spec.severity,
                    row_index=row_idx,
                    column_name=spec.column_name,
                    observed_value=None if val is None else str(val)[:200],
                    message=msg,
                )
            )
        if row_idx is not None and spec.severity == "error":
            invalid_row_indices.add(row_idx)

    for chunk in chunks:
        if chunk.empty:
            continue
        row_offset = total_rows
        n_rows = len(chunk)
        total_rows += n_rows

        for col_idx, col in enumerate(chunk.columns):
            cname = str(col)
            s = chunk.iloc[:, col_idx]
            col_counts[cname] = col_counts.get(cname, 0) + n_rows
            col_nulls[cname] = col_nulls.get(cname, 0) + int(s.isna().sum())
            bucket = col_uniques.setdefault(cname, set())
            if len(bucket) < 10_000:
                for v in s.dropna().head(5000).astype(str):
                    bucket.add(v)
                    if len(bucket) >= 10_000:
                        break

        for r_idx, spec in enumerate(rules):
            rt = spec.rule_type.lower()
            col = spec.column_name

            # Schema / table-level rules (run once on first chunk)
            if rt == "required_columns":
                if r_idx in schema_checked:
                    continue
                schema_checked.add(r_idx)
                required = [str(c) for c in spec.parameters.get("columns", [])]
                missing = [c for c in required if c not in chunk.columns]
                rule_checked[r_idx] = len(required)
                rule_failed[r_idx] = len(missing)
                if missing:
                    rule_notes[r_idx] = f"Missing required column(s): {', '.join(missing)}"
                    _add_issue(r_idx, spec, None, missing, rule_notes[r_idx])
                continue

            if rt == "no_unexpected_columns":
                if r_idx in schema_checked:
                    continue
                schema_checked.add(r_idx)
                allowed = {str(c) for c in spec.parameters.get("columns", [])}
                extra = [str(c) for c in chunk.columns if str(c) not in allowed]
                rule_checked[r_idx] = len(chunk.columns)
                rule_failed[r_idx] = len(extra)
                if extra:
                    rule_notes[r_idx] = f"Unexpected column(s): {', '.join(extra)}"
                    _add_issue(r_idx, spec, None, extra, rule_notes[r_idx])
                continue

            if rt == "no_duplicate_columns":
                if r_idx in schema_checked:
                    continue
                schema_checked.add(r_idx)
                seen_cols: set[str] = set()
                dups: list[str] = []
                for c in chunk.columns:
                    cs = str(c)
                    if cs in seen_cols:
                        dups.append(cs)
                    seen_cols.add(cs)
                rule_checked[r_idx] = len(chunk.columns)
                rule_failed[r_idx] = len(dups)
                if dups:
                    rule_notes[r_idx] = f"Duplicate column name(s): {', '.join(dups)}"
                    _add_issue(r_idx, spec, None, dups, rule_notes[r_idx])
                continue

            if rt == "schema_match":
                if r_idx in schema_checked:
                    continue
                schema_checked.add(r_idx)
                expected = [str(c) for c in spec.parameters.get("columns", [])]
                actual = [str(c) for c in chunk.columns]
                mismatches = sorted(set(expected) ^ set(actual))
                rule_checked[r_idx] = max(len(expected), len(actual))
                rule_failed[r_idx] = len(mismatches)
                if mismatches:
                    rule_notes[r_idx] = f"Schema mismatch on column(s): {', '.join(mismatches)}"
                    _add_issue(r_idx, spec, None, mismatches, rule_notes[r_idx])
                continue

            if rt == "no_duplicate_rows":
                rule_checked[r_idx] += n_rows
                hashes = pd.util.hash_pandas_object(chunk, index=False)
                for pos, h in enumerate(hashes):
                    hv = int(h)
                    if hv in seen_row_hashes:
                        rule_failed[r_idx] += 1
                        _add_issue(
                            r_idx,
                            spec,
                            row_offset + pos,
                            None,
                            f"Duplicate record detected at row {row_offset + pos}",
                        )
                    else:
                        seen_row_hashes.add(hv)
                continue

            if rt == "custom_expression":
                expr = str(spec.parameters.get("expression", "")).strip()
                rule_checked[r_idx] += n_rows
                try:
                    passed_mask = _eval_safe_comparison(chunk, expr)
                except ValueError as exc:
                    rule_failed[r_idx] = n_rows
                    rule_notes[r_idx] = str(exc)
                    _add_issue(r_idx, spec, None, expr, str(exc))
                    continue
                bad_positions = np.flatnonzero(~passed_mask.to_numpy())
                rule_failed[r_idx] += len(bad_positions)
                for pos in bad_positions[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + int(pos),
                        expr,
                        f"Expression '{expr}' evaluated false at row {row_offset + int(pos)}",
                    )
                continue

            # Column-scoped rules
            if not col or col not in chunk.columns:
                if r_idx not in schema_checked:
                    schema_checked.add(r_idx)
                    rule_failed[r_idx] += 1
                    rule_notes[r_idx] = f"Target column '{col}' does not exist."
                    _add_issue(r_idx, spec, None, col, rule_notes[r_idx])
                continue

            selected = chunk[col]
            series = selected.iloc[:, 0] if isinstance(selected, pd.DataFrame) else selected
            rule_checked[r_idx] += n_rows

            if rt in ("not_null", "missing_values"):
                mask = series.isna() | (series.astype(str).str.strip().eq("") & series.notna())
                bad_pos = np.flatnonzero(mask.to_numpy())
                rule_failed[r_idx] += len(bad_pos)
                for pos in bad_pos[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + int(pos),
                        None,
                        f"Missing or null value in '{col}'",
                    )

            elif rt == "unique":
                seen = seen_unique.setdefault(r_idx, set())
                for pos, raw_val in enumerate(series):
                    if pd.isna(raw_val):
                        continue
                    key = str(raw_val)
                    if key in seen:
                        rule_failed[r_idx] += 1
                        _add_issue(
                            r_idx,
                            spec,
                            row_offset + pos,
                            key,
                            f"Duplicate value '{key}' in unique column '{col}'",
                        )
                    else:
                        seen.add(key)

            elif rt == "valid_numeric":
                coerced = pd.to_numeric(series, errors="coerce")
                bad_mask = series.notna() & coerced.isna()
                bad_pos = np.flatnonzero(bad_mask.to_numpy())
                rule_failed[r_idx] += len(bad_pos)
                for pos in bad_pos[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + int(pos),
                        series.iloc[int(pos)],
                        f"Invalid numeric value in '{col}'",
                    )

            elif rt == "range":
                coerced = pd.to_numeric(series, errors="coerce")
                min_v = spec.parameters.get("min")
                max_v = spec.parameters.get("max")
                bad_mask = series.notna() & coerced.isna()
                if min_v is not None:
                    bad_mask = bad_mask | (coerced < float(min_v))
                if max_v is not None:
                    bad_mask = bad_mask | (coerced > float(max_v))
                bad_pos = np.flatnonzero(bad_mask.to_numpy())
                rule_failed[r_idx] += len(bad_pos)
                for pos in bad_pos[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + int(pos),
                        series.iloc[int(pos)],
                        f"Value out of range [{min_v}, {max_v}] in '{col}'",
                    )

            elif rt == "valid_date":
                parsed = pd.to_datetime(series, errors="coerce", format="mixed")
                bad_mask = series.notna() & parsed.isna()
                bad_pos = np.flatnonzero(bad_mask.to_numpy())
                rule_failed[r_idx] += len(bad_pos)
                for pos in bad_pos[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + int(pos),
                        series.iloc[int(pos)],
                        f"Invalid date value in '{col}'",
                    )

            elif rt == "regex":
                pattern = str(spec.parameters.get("pattern", ""))
                compiled = re.compile(pattern)
                for pos, raw_val in enumerate(series):
                    if pd.isna(raw_val):
                        continue
                    sval = str(raw_val)
                    if not compiled.search(sval):
                        rule_failed[r_idx] += 1
                        _add_issue(
                            r_idx,
                            spec,
                            row_offset + pos,
                            sval,
                            f"Value in '{col}' violates pattern '{pattern}'",
                        )

            elif rt == "allowed_values":
                allowed_vals = {str(v) for v in spec.parameters.get("values", [])}
                for pos, raw_val in enumerate(series):
                    if pd.isna(raw_val):
                        continue
                    sval = str(raw_val)
                    if sval not in allowed_vals:
                        rule_failed[r_idx] += 1
                        _add_issue(
                            r_idx,
                            spec,
                            row_offset + pos,
                            sval,
                            f"Value '{sval}' not in allowed set for '{col}'",
                        )

            elif rt == "data_type":
                expected_type = str(spec.parameters.get("expected_type", "string")).lower()
                bad_pos_list: list[int] = []
                if expected_type in ("integer", "int"):
                    num = pd.to_numeric(series, errors="coerce")
                    bad_mask = series.notna() & (num.isna() | (num % 1 != 0))
                    bad_pos_list = [int(p) for p in np.flatnonzero(bad_mask.to_numpy())]
                elif expected_type in ("float", "number", "numeric"):
                    num = pd.to_numeric(series, errors="coerce")
                    bad_mask = series.notna() & num.isna()
                    bad_pos_list = [int(p) for p in np.flatnonzero(bad_mask.to_numpy())]
                elif expected_type in ("boolean", "bool"):
                    allowed_b = {"true", "false", "1", "0", "yes", "no"}
                    bad_pos_list = [
                        p
                        for p, v in enumerate(series)
                        if not pd.isna(v) and str(v).strip().lower() not in allowed_b
                    ]
                rule_failed[r_idx] += len(bad_pos_list)
                for pos in bad_pos_list[:MAX_ISSUES_PER_RULE]:
                    _add_issue(
                        r_idx,
                        spec,
                        row_offset + pos,
                        series.iloc[pos],
                        f"Value in '{col}' does not match expected type '{expected_type}'",
                    )

            elif rt == "referential_integrity":
                ref_key = str(spec.parameters.get("reference_key", col))
                allowed_refs = ref_map.get(ref_key) or {
                    str(v) for v in spec.parameters.get("reference_values", [])
                }
                for pos, raw_val in enumerate(series):
                    if pd.isna(raw_val):
                        continue
                    sval = str(raw_val)
                    if sval not in allowed_refs:
                        rule_failed[r_idx] += 1
                        _add_issue(
                            r_idx,
                            spec,
                            row_offset + pos,
                            sval,
                            f"Orphan key '{sval}' not found in reference '{ref_key}'",
                        )

    results: list[RuleOutcome] = []
    warning_count = 0
    error_count = 0
    for i, spec in enumerate(rules):
        failed = rule_failed[i]
        passed = failed == 0
        if not passed:
            if spec.severity == "warning":
                warning_count += failed
            else:
                error_count += failed
        msg = rule_notes.get(i) or (
            "Passed" if passed else f"{failed} violation(s) out of {rule_checked[i]} check(s)."
        )
        results.append(
            RuleOutcome(
                rule_name=spec.name,
                rule_type=spec.rule_type,
                column_name=spec.column_name,
                severity=spec.severity,
                passed=passed,
                failed_count=failed,
                checked_count=rule_checked[i],
                message=msg,
            )
        )

    col_stats: dict[str, dict[str, Any]] = {}
    for cname, cnt in col_counts.items():
        nulls = col_nulls.get(cname, 0)
        col_stats[cname] = {
            "count": cnt,
            "null_count": nulls,
            "null_pct": round((nulls / cnt) * 100.0, 2) if cnt else 0.0,
            "unique_estimate": len(col_uniques.get(cname, set())),
        }

    invalid_rows = min(total_rows, len(invalid_row_indices))
    valid_rows = max(0, total_rows - invalid_rows)
    return ValidationReport(
        total_rows_checked=total_rows,
        valid_rows=valid_rows,
        invalid_rows=invalid_rows,
        warning_count=warning_count,
        error_count=error_count,
        results=results,
        issues=issues,
        column_stats=col_stats,
    )
