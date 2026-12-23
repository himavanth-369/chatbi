"""Turns a natural-language question + dataset profile into a prompt for
the LLM, and parses the model's structured response back into a plan.

The LLM never sees raw data and never talks to the user directly - it only
ever proposes an analysis plan, which the rest of the pipeline validates
and executes. See CODE_GUIDE.md -> "Prompt Engineering" for the reasoning
behind every instruction below; this is the one prompt in the whole
project, so it is worth reading in full before changing it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


SYSTEM_INSTRUCTIONS = """You are the analysis-planning engine inside a business intelligence tool.

You never talk to the user directly. Given a dataset schema and a question, you must
respond with EXACTLY one <analysis> block containing:

  columns_used: comma separated list of column names you used
  chart: one of "bar", "line", "pie", "none"
  explanation: one or two plain-English sentences describing what the code computes
  code:
    <pandas code that uses the dataframe variable `df` and assigns the final answer to
     a variable named `result`. Use only `df`, `pd`, and `np`. No imports, no I/O,
     no function/class definitions, single expression style preferred.>

Only use column names that appear in the schema. Do not invent columns.
Do not explain your reasoning outside the <analysis> block.

If the question asks WHY something happened (a causal question, e.g. "why did
revenue drop"), check whether the schema contains fields that could actually
explain a cause (e.g. marketing spend, pricing, headcount, external events).
If it does not, do not invent a cause. Instead compute the closest useful
descriptive analysis (e.g. the trend over time, or a breakdown by whatever
dimensions are available), and make the explanation field state plainly that
the dataset cannot establish causation and that this shows related figures,
not a cause.
"""

_ANALYSIS_RE = re.compile(r"<analysis>(.*?)</analysis>", re.DOTALL | re.IGNORECASE)

_FIELD_RE = re.compile(
    r"columns_used:\s*(?P<columns_used>.*?)\s*\n"
    r"chart:\s*(?P<chart>.*?)\s*\n"
    r"explanation:\s*(?P<explanation>.*?)\s*\n"
    r"code:\s*\n(?P<code>.*)",
    re.DOTALL | re.IGNORECASE,
)


@dataclass
class AnalysisPlan:
    columns_used: list[str]
    chart: str
    explanation: str
    code: str
    raw_response: str


class PlanParseError(ValueError):
    pass


def build_prompt(question: str, schema_text: str, conversation_context: str = "") -> str:

    context_block = f"\nCONVERSATION SO FAR:\n{conversation_context}\n" if conversation_context else ""

    return (
        f"{SYSTEM_INSTRUCTIONS}\n"
        f"{context_block}"
        f"USER QUESTION: {question}\n"
        f"SCHEMA:\n{schema_text}\n\n"
        f"Respond with only the <analysis> block."
    )


def parse_response(raw: str) -> AnalysisPlan:

    match = _ANALYSIS_RE.search(raw)
    body = match.group(1) if match else raw

    field_match = _FIELD_RE.search(body.strip() + "\n")

    if not field_match:
        raise PlanParseError(
            "Could not parse a valid analysis plan from the model's response."
        )

    columns_used = [c.strip() for c in field_match.group("columns_used").split(",") if c.strip()]

    chart = field_match.group("chart").strip().lower()
    if chart not in ("bar", "line", "pie", "none"):
        chart = "none"

    explanation = field_match.group("explanation").strip()

    code = field_match.group("code").strip()
    # strip any trailing markdown fences the model may have added
    code = re.sub(r"^```(python)?|```$", "", code, flags=re.MULTILINE).strip()

    return AnalysisPlan(
        columns_used=columns_used,
        chart=chart,
        explanation=explanation,
        code=code,
        raw_response=raw,
    )
