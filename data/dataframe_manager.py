"""Keeps loaded DataFrames + their profiles in memory, per session."""
from __future__ import annotations

import threading

import pandas as pd


class DataFrameManager:

    def __init__(self):
        self._lock = threading.Lock()
        self._datasets: dict[str, dict] = {}

    def set_dataset(self, session_id: str, df: pd.DataFrame, filename: str,
                     profile: dict, source_path: str | None = None):

        with self._lock:
            self._datasets[session_id] = {
                "df": df,
                "filename": filename,
                "profile": profile,
                "source_path": source_path,
            }

    def get(self, session_id: str) -> dict | None:
        return self._datasets.get(session_id)

    def get_df(self, session_id: str) -> pd.DataFrame | None:
        entry = self._datasets.get(session_id)
        return entry["df"] if entry else None

    def clear(self, session_id: str):
        with self._lock:
            self._datasets.pop(session_id, None)
