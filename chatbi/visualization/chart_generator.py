"""Renders a chart from an actual computed result (never from the LLM's
imagination). Returns a base64-encoded PNG data URI, or None if no
sensible chart can be made.

Styling is scoped to this function only (via rc_context) rather than set
globally on matplotlib, and is deliberately restrained: one accent color,
a dark background matching the chat panel it's embedded in, muted
gridlines. See CODE_GUIDE.md -> "Visualization" for the full reasoning.
"""
from __future__ import annotations

import base64
import io

import matplotlib
matplotlib.use("Agg")  # headless, no display needed
import matplotlib.pyplot as plt
import pandas as pd


_MAX_CATEGORIES = 15

# Matches the app's CSS variables (ui/static/css/style.css) so a chart
# embedded in the chat log doesn't look like a foreign white rectangle
# dropped into a dark interface.
_BG_COLOR = "#1c1e22"
_TEXT_COLOR = "#c7cad1"
_MUTED_COLOR = "#5c5f66"
_GRID_COLOR = "#2a2d33"
_ACCENT_COLOR = "#5b8bb0"

_PIE_PALETTE = ["#5b8bb0", "#7aa5c6", "#8a8d95", "#5fb08a", "#c0938a", "#6f93b8"]

_RC_OVERRIDES = {
    "figure.facecolor": _BG_COLOR,
    "axes.facecolor": _BG_COLOR,
    "savefig.facecolor": _BG_COLOR,
    "text.color": _TEXT_COLOR,
    "axes.labelcolor": _TEXT_COLOR,
    "axes.edgecolor": _GRID_COLOR,
    "xtick.color": _MUTED_COLOR,
    "ytick.color": _MUTED_COLOR,
    "grid.color": _GRID_COLOR,
    "font.size": 10,
}


def generate_chart(result, chart_type: str) -> str | None:

    if chart_type == "none" or result is None:
        return None

    series = _coerce_to_series(result)

    if series is None or series.empty:
        return None

    if len(series) > _MAX_CATEGORIES:
        series = series.iloc[:_MAX_CATEGORIES]

    labels = [str(i) for i in series.index]

    with plt.rc_context(_RC_OVERRIDES):
        fig, ax = plt.subplots(figsize=(7, 4.2), dpi=130)

        try:
            if chart_type == "line":
                ax.plot(labels, series.values, marker="o", linewidth=2, color=_ACCENT_COLOR)
                ax.fill_between(labels, series.values, alpha=0.10, color=_ACCENT_COLOR)

            elif chart_type == "pie":
                ax.pie(
                    series.values,
                    labels=labels,
                    autopct="%1.1f%%",
                    startangle=90,
                    colors=_PIE_PALETTE,
                    textprops={"color": _TEXT_COLOR},
                )
                ax.axis("equal")

            else:  # bar (default)
                ax.bar(labels, series.values, color=_ACCENT_COLOR)

            if chart_type != "pie":
                ax.set_ylabel(series.name or "value")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
                ax.grid(axis="y", alpha=0.5, linewidth=0.6)
                ax.set_axisbelow(True)
                plt.xticks(rotation=30, ha="right")

            fig.tight_layout()

            buf = io.BytesIO()
            fig.savefig(buf, format="png")
            plt.close(fig)
            buf.seek(0)

            encoded = base64.b64encode(buf.read()).decode("ascii")
            return f"data:image/png;base64,{encoded}"

        except Exception:
            plt.close(fig)
            return None


def _coerce_to_series(result):

    if isinstance(result, pd.Series):
        return result

    if isinstance(result, pd.DataFrame):
        if result.shape[1] == 1:
            return result.iloc[:, 0]
        numeric_cols = result.select_dtypes(include="number").columns
        if len(numeric_cols) >= 1 and result.shape[0] <= 50:
            return result.set_index(result.columns[0])[numeric_cols[0]] \
                if result.columns[0] not in numeric_cols else None
        return None

    return None
