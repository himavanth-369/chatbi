"""Backs the Graph tab: a direct, deterministic chart builder that never
goes through the LLM pipeline at all. The user picks a group-by column, a
numeric metric, an aggregation, and a chart type; this just runs the
matching pandas groupby and hands the result to
visualization/chart_generator.py - the same renderer the chat pipeline
uses, so both surfaces produce visually consistent charts.

This has no validator/executor step because there is no generated code
here to validate - every operation is one of a fixed, safe set chosen
directly from a dropdown, not text a model produced.
"""
from __future__ import annotations

import pandas as pd


class GraphBuildError(ValueError):
    pass


_AGGREGATIONS = {
    "sum": lambda g: g.sum(),
    "mean": lambda g: g.mean(),
    "count": lambda g: g.count(),
    "max": lambda g: g.max(),
    "min": lambda g: g.min(),
}


def build_manual_series(df: pd.DataFrame, group_col: str, metric_col: str,
                         agg: str = "sum", top_n: int = 15) -> pd.Series:

    if group_col not in df.columns:
        raise GraphBuildError(f"Column '{group_col}' does not exist in this dataset.")

    if metric_col not in df.columns:
        raise GraphBuildError(f"Column '{metric_col}' does not exist in this dataset.")

    if agg not in _AGGREGATIONS:
        raise GraphBuildError(f"'{agg}' is not a supported aggregation.")

    if agg != "count" and not pd.api.types.is_numeric_dtype(df[metric_col]):
        raise GraphBuildError(
            f"'{metric_col}' is not a numeric column, so it can't be {agg}-aggregated."
        )

    grouped = df.groupby(group_col)[metric_col]

    try:
        result = _AGGREGATIONS[agg](grouped)
    except Exception as e:
        raise GraphBuildError(f"Could not compute that combination: {e}") from e

    result = result.sort_values(ascending=False)

    if len(result) > top_n:
        result = result.iloc[:top_n]

    return result
