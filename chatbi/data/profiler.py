"""Builds a compact schema + statistics profile of a DataFrame.

The profile is what gets sent to the LLM instead of raw rows: cheaper,
faster, and keeps the model focused on structure rather than trying to
"read" a spreadsheet's worth of tokens. See CODE_GUIDE.md -> "Data
Profiling" for the full reasoning.
"""
from __future__ import annotations

import pandas as pd


def _column_kind(series: pd.Series) -> str:

    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    if pd.api.types.is_bool_dtype(series):
        return "boolean"

    if pd.api.types.is_numeric_dtype(series):
        return "float" if pd.api.types.is_float_dtype(series) else "integer"

    nunique = series.nunique(dropna=True)
    if nunique <= max(20, int(len(series) * 0.05)):
        return "categorical"

    return "string"


def profile_dataframe(df: pd.DataFrame, preview_rows: int = 20) -> dict:

    columns = []

    for col in df.columns:
        series = df[col]
        kind = _column_kind(series)
        missing_pct = round(series.isna().mean() * 100, 2)
        col_info = {"name": col, "type": kind, "missing_pct": missing_pct}

        if kind in ("integer", "float"):
            desc = series.describe()
            col_info.update({
                "min": _safe_num(desc.get("min")),
                "max": _safe_num(desc.get("max")),
                "mean": _safe_num(desc.get("mean")),
                "negative_values": int((series < 0).sum()),
            })

        elif kind == "categorical":
            top = series.value_counts(dropna=True).head(8)
            col_info["top_values"] = [str(v) for v in top.index.tolist()]
            col_info["unique_count"] = int(series.nunique(dropna=True))

        elif kind == "datetime":
            col_info["min"] = str(series.min())
            col_info["max"] = str(series.max())

        else:  # string
            col_info["unique_count"] = int(series.nunique(dropna=True))

        columns.append(col_info)

    return {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": columns,
        "preview": df.head(preview_rows).to_dict(orient="records"),
    }


def _safe_num(v):

    if v is None or pd.isna(v):
        return None

    return round(float(v), 4)


def profile_to_prompt_text(profile: dict) -> str:
    """Renders the profile as compact plain text for embedding in a prompt.

    The 24-char fixed-width column name field is load-bearing: models/
    runtime.py's demo provider parses this exact layout back into a column
    list, since it has no real language understanding of its own. If you
    change the width here, update the parser there too.
    """

    lines = [f"Rows: {profile['row_count']}", f"Columns: {profile['column_count']}", ""]
    lines.append(f"{'Column':<24}{'Type':<14}Notes")
    lines.append("-" * 70)

    for c in profile["columns"]:
        notes = []

        if c.get("missing_pct"):
            notes.append(f"missing {c['missing_pct']}%")

        if c["type"] in ("integer", "float"):
            if c.get("min") is not None:
                notes.append(f"range {c['min']}..{c['max']}")
            if c.get("negative_values"):
                notes.append(f"{c['negative_values']} negative")

        elif c["type"] == "categorical":
            notes.append("values: " + ", ".join(c.get("top_values", [])[:5]))

        elif c["type"] == "datetime":
            notes.append(f"{c.get('min')} to {c.get('max')}")

        lines.append(f"{c['name']:<24}{c['type']:<14}{'; '.join(notes)}")

    return "\n".join(lines)
