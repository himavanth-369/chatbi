"""Loads CSV / XLSX files into pandas DataFrames with light cleanup.

See CODE_GUIDE.md -> "Data Profiling" for how the resulting DataFrame
flows onward into data/profiler.py.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


class UnsupportedFileError(ValueError):
    pass


class DatasetLoadError(ValueError):
    pass


SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".tsv"}


def load_dataset(path: str | Path, auto_detect_dates: bool = True,
                  max_file_size_mb: int = 200) -> pd.DataFrame:

    path = Path(path)

    if not path.exists():
        raise DatasetLoadError(f"File not found: {path}")

    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > max_file_size_mb:
        raise DatasetLoadError(
            f"File is {size_mb:.1f} MB, which exceeds the configured limit of "
            f"{max_file_size_mb} MB."
        )

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileError(
            f"Unsupported file type '{ext}'. ChatBI currently supports: "
            f"{', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    try:
        if ext == ".csv":
            df = pd.read_csv(path)
        elif ext == ".tsv":
            df = pd.read_csv(path, sep="\t")
        else:
            df = pd.read_excel(path)
    except Exception as e:
        raise DatasetLoadError(f"Failed to parse file: {e}") from e

    if df.empty:
        raise DatasetLoadError("The dataset has no rows.")

    # Clean up column names: strip whitespace, collapse blank headers.
    df.columns = [str(c).strip() for c in df.columns]

    if auto_detect_dates:
        df = _auto_detect_dates(df)

    return df


def _auto_detect_dates(df: pd.DataFrame) -> pd.DataFrame:

    for col in df.columns:

        # pandas 3.x defaults text columns to a dedicated "str" dtype
        # instead of the classic "object" dtype, so we check both to stay
        # compatible across pandas versions.
        if not (pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col])):
            continue

        name = col.lower()
        if not any(tok in name for tok in ("date", "time", "month", "year", "day")):
            continue

        try:
            converted = pd.to_datetime(df[col], errors="coerce")
        except Exception:
            continue

        # only adopt the conversion if it mostly succeeded - a column
        # merely named "update_notes" shouldn't get silently mangled just
        # because a few of its values happen to parse as dates
        if converted.notna().mean() > 0.8:
            df[col] = converted

    return df
