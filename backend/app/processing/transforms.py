"""Safe parameterized ETL transformation operations and DAG step validator.

Never executes arbitrary Python code or unrestricted SQL strings.
"""

from collections import deque
from typing import Any

import pandas as pd

from app.core.exceptions import BadRequestError


def validate_dag_order(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Topologically sort pipeline steps and reject cyclic dependencies."""
    by_name: dict[str, dict[str, Any]] = {}
    for s in steps:
        name = str(s["name"])
        if name in by_name:
            raise BadRequestError(f"Duplicate pipeline step name: '{name}'.")
        by_name[name] = s

    in_degree: dict[str, int] = dict.fromkeys(by_name, 0)
    adj: dict[str, list[str]] = {n: [] for n in by_name}
    for name, step in by_name.items():
        for dep in step.get("depends_on") or []:
            dep_name = str(dep)
            if dep_name not in by_name:
                raise BadRequestError(f"Step '{name}' depends on unknown step '{dep_name}'.")
            adj[dep_name].append(name)
            in_degree[name] += 1

    queue = deque(
        sorted(
            [n for n, deg in in_degree.items() if deg == 0],
            key=lambda n: int(by_name[n].get("step_order", 0)),
        )
    )
    ordered: list[dict[str, Any]] = []
    while queue:
        curr = queue.popleft()
        ordered.append(by_name[curr])
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(ordered) != len(by_name):
        raise BadRequestError("Pipeline step dependencies contain a cycle.")
    return ordered


def apply_transformation(
    df: pd.DataFrame,
    operation: str,
    config: dict[str, Any],
    *,
    join_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Apply one allow-listed, parameterized transformation to a DataFrame."""
    op = operation.lower()
    out = df.copy()

    if op == "select_columns":
        cols = [str(c) for c in config.get("columns", [])]
        missing = [c for c in cols if c not in out.columns]
        if missing:
            raise BadRequestError(f"Cannot select missing column(s): {missing}")
        return out[cols]

    if op == "rename_columns":
        mapping = {str(k): str(v) for k, v in (config.get("mapping") or {}).items()}
        return out.rename(columns=mapping)

    if op == "cast_type":
        col = str(config.get("column", ""))
        target = str(config.get("dtype", "string")).lower()
        if col not in out.columns:
            raise BadRequestError(f"Column '{col}' not found for cast_type.")
        if target in ("int", "integer"):
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
        elif target in ("float", "numeric", "number"):
            out[col] = pd.to_numeric(out[col], errors="coerce")
        elif target in ("datetime", "date"):
            out[col] = pd.to_datetime(out[col], errors="coerce", format="mixed")
        elif target in ("string", "str"):
            out[col] = out[col].astype("string")
        elif target in ("bool", "boolean"):
            out[col] = out[col].astype("boolean")
        else:
            raise BadRequestError(f"Unsupported cast dtype '{target}'.")
        return out

    if op == "filter":
        col = str(config.get("column", ""))
        cmp_op = str(config.get("operator", "eq")).lower()
        val = config.get("value")
        if col not in out.columns:
            raise BadRequestError(f"Column '{col}' not found for filter.")
        s = out[col]
        if cmp_op == "eq":
            mask = s == val
        elif cmp_op == "ne":
            mask = s != val
        elif cmp_op == "gt":
            mask = pd.to_numeric(s, errors="coerce") > float(val)  # type: ignore[arg-type]
        elif cmp_op == "gte":
            mask = pd.to_numeric(s, errors="coerce") >= float(val)  # type: ignore[arg-type]
        elif cmp_op == "lt":
            mask = pd.to_numeric(s, errors="coerce") < float(val)  # type: ignore[arg-type]
        elif cmp_op == "lte":
            mask = pd.to_numeric(s, errors="coerce") <= float(val)  # type: ignore[arg-type]
        elif cmp_op == "contains":
            mask = s.astype(str).str.contains(str(val), case=False, na=False, regex=False)
        elif cmp_op == "not_null":
            mask = s.notna()
        else:
            raise BadRequestError(f"Unsupported filter operator '{cmp_op}'.")
        return out.loc[mask].reset_index(drop=True)

    if op == "sort":
        cols = [str(c) for c in config.get("columns", [])]
        ascending = bool(config.get("ascending", True))
        return out.sort_values(by=cols, ascending=ascending).reset_index(drop=True)

    if op == "deduplicate":
        subset = [str(c) for c in config.get("subset", [])] or None
        keep = str(config.get("keep", "first"))
        if keep not in ("first", "last"):
            raise BadRequestError("deduplicate 'keep' must be 'first' or 'last'.")
        return out.drop_duplicates(subset=subset, keep=keep).reset_index(drop=True)  # type: ignore[call-overload]

    if op == "null_handling":
        strategy = str(config.get("strategy", "drop")).lower()
        cols = [str(c) for c in config.get("columns", [])] or list(out.columns)
        if strategy == "drop":
            return out.dropna(subset=cols).reset_index(drop=True)
        if strategy == "fill_constant":
            fill_val = config.get("value", "")
            for c in cols:
                if c in out.columns:
                    out[c] = out[c].fillna(fill_val)
            return out
        if strategy in ("fill_mean", "fill_median"):
            for c in cols:
                if c in out.columns and pd.api.types.is_numeric_dtype(out[c]):
                    stat = out[c].mean() if strategy == "fill_mean" else out[c].median()
                    out[c] = out[c].fillna(stat)
            return out
        raise BadRequestError(f"Unsupported null_handling strategy '{strategy}'.")

    if op in ("group_aggregate", "aggregate"):
        group_by = [str(c) for c in config.get("group_by", [])]
        aggs = dict(config.get("aggregations") or {})
        allowed_funcs = {"sum", "mean", "min", "max", "count", "median", "nunique"}
        for col, fn in aggs.items():
            if str(col) not in out.columns or str(fn).lower() not in allowed_funcs:
                raise BadRequestError(f"Invalid aggregation '{fn}' on column '{col}'.")
        if group_by:
            return out.groupby(group_by, dropna=False).agg(aggs).reset_index()
        return out.agg(aggs).to_frame().T

    if op == "date_extract":
        col = str(config.get("column", ""))
        part = str(config.get("part", "year")).lower()
        target_col = str(config.get("target_column", f"{col}_{part}"))
        dt = pd.to_datetime(out[col], errors="coerce", format="mixed")
        if part == "year":
            out[target_col] = dt.dt.year
        elif part == "month":
            out[target_col] = dt.dt.month
        elif part == "day":
            out[target_col] = dt.dt.day
        elif part == "weekday":
            out[target_col] = dt.dt.day_name()
        else:
            raise BadRequestError(f"Unsupported date part '{part}'.")
        return out

    if op == "normalize":
        col = str(config.get("column", ""))
        method = str(config.get("method", "minmax")).lower()
        s = pd.to_numeric(out[col], errors="coerce")
        if method == "minmax":
            rng = float(s.max() - s.min())
            out[col] = (s - s.min()) / rng if rng > 0 else 0.0
        elif method == "zscore":
            std = float(s.std(ddof=0))
            out[col] = (s - s.mean()) / std if std > 0 else 0.0
        elif method == "strip_lower":
            out[col] = out[col].astype(str).str.strip().str.lower()
        else:
            raise BadRequestError(f"Unsupported normalize method '{method}'.")
        return out

    if op == "join":
        if join_df is None:
            raise BadRequestError("Join operation requires a secondary dataset.")
        on = str(config.get("on", ""))
        how = str(config.get("how", "inner")).lower()
        if how not in ("inner", "left", "right", "outer"):
            raise BadRequestError("Unsupported join type.")
        return pd.merge(out, join_df, on=on, how=how)  # type: ignore[arg-type]

    raise BadRequestError(f"Unsupported pipeline operation '{operation}'.")
