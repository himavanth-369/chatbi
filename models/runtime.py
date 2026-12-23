"""LLMProvider abstraction.

The rest of ChatBI only ever calls `provider.generate(prompt, **kwargs)`.
It never imports llama_cpp directly. This is what lets us swap in another
runtime (e.g. Ollama) later without touching the BI engine - see
CODE_GUIDE.md -> "How to Replace the Model" for the full walkthrough.

Two providers ship here:

- LocalGGUFProvider: real local inference via llama-cpp-python, used when
  a GGUF model is selected and the package is installed.
- RuleBasedDemoProvider: a deterministic, dependency-free fallback that
  turns common BI question patterns into pandas code without needing any
  model at all. It exists so the full pipeline (plan -> validate -> execute
  -> explain) can be demoed and tested on a machine with no GPU, no
  internet connection, and no downloaded model file.

ModelManager (models/manager.py) decides which one to hand to the agent.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum


class ModelErrorCode(Enum):
    """Structured categories for why a model failed to load, so callers
    (the API, the UI) don't have to guess by pattern-matching an
    arbitrary exception string. Best-effort: RUNTIME_MISSING and
    LOAD_FAILED are always accurate (they come from which exception was
    raised, and where); INCOMPATIBLE is a heuristic on top of llama.cpp's
    own error text, since llama-cpp-python doesn't expose a distinct
    exception type for "wrong architecture" vs. "generic load failure"."""

    RUNTIME_MISSING = "runtime_missing"    # llama-cpp-python isn't installed
    FILE_INVALID = "file_invalid"          # path failed validation (see models/manager.py)
    INCOMPATIBLE = "incompatible"          # llama.cpp loaded the file but rejected its format/architecture
    LOAD_FAILED = "load_failed"            # any other failure while initializing the model
    NONE = "none"                          # no error - either not attempted, or loaded fine


_INCOMPATIBLE_HINTS = ("architecture", "unknown model", "invalid model", "magic", "unsupported")


# Shared across both this module's demo provider and the real prompt in
# core/planner.py: when a question can't be answered from the data (most
# often a "why" question the dataset has no causal fields for), the
# explanation is expected to contain this phrase. core/agent.py forwards
# plan.explanation into the follow-up "explain" prompt, and the demo
# provider below looks for this exact phrase there to phrase an honest
# answer instead of inventing a cause.
CAUSATION_CAVEAT = "cannot establish causation"


class LLMProvider(ABC):

    name: str = "base"

    @abstractmethod
    def generate(self, prompt: str, max_tokens: int = 512, temperature: float = 0.2) -> str:
        ...

    def is_ready(self) -> bool:
        return True


class LocalGGUFProvider(LLMProvider):
    """Runs a local GGUF model through llama-cpp-python."""

    name = "local_gguf"

    def __init__(self, model_path: str, n_ctx: int = 4096, n_threads: int = 4,
                 n_gpu_layers: int = 0):

        self.model_path = model_path
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self.n_gpu_layers = n_gpu_layers

        self._llm = None
        self._load_error: str | None = None
        self._error_code: ModelErrorCode = ModelErrorCode.NONE

        self._load()

    def _load(self):

        try:
            from llama_cpp import Llama  # imported lazily: optional dependency
        except ImportError:
            self._load_error = (
                "Local inference is unavailable because llama-cpp-python is not installed."
            )
            self._error_code = ModelErrorCode.RUNTIME_MISSING
            return

        try:
            self._llm = Llama(
                model_path=self.model_path,
                n_ctx=self.n_ctx,
                n_threads=self.n_threads,
                n_gpu_layers=self.n_gpu_layers,
                verbose=False,
            )
        except Exception as e:  # pragma: no cover - depends on local binary model
            message = str(e)
            if any(hint in message.lower() for hint in _INCOMPATIBLE_HINTS):
                self._load_error = f"This model file doesn't look compatible with this runtime: {e}"
                self._error_code = ModelErrorCode.INCOMPATIBLE
            else:
                self._load_error = f"The model could not be loaded: {e}"
                self._error_code = ModelErrorCode.LOAD_FAILED

    def is_ready(self) -> bool:
        return self._llm is not None

    def error_code(self) -> ModelErrorCode:
        return self._error_code

    def generate(self, prompt: str, max_tokens: int = 512, temperature: float = 0.2) -> str:

        if self._llm is None:
            raise RuntimeError(self._load_error or "Model not loaded")

        out = self._llm(
            prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=["</analysis>", "\n\n\n"],
        )

        return out["choices"][0]["text"]


class RuleBasedDemoProvider(LLMProvider):
    """Dependency-free fallback provider.

    Not a real language model. It pattern-matches a small set of common BI
    question shapes (top-N, group totals, trends over time, averages,
    causal "why" questions) and emits the same structured <analysis> block
    format the real LLM is prompted to produce, so the downstream
    planner/validator/executor pipeline is exercised identically either way.
    """

    name = "demo_rule_based"

    def is_ready(self) -> bool:
        return True

    def generate(self, prompt: str, max_tokens: int = 512, temperature: float = 0.2) -> str:

        if "TASK: explain_result" in prompt:
            return _rule_based_explain(prompt)

        # The planner embeds the schema and question in a predictable spot;
        # we pull them back out so this "fake model" can react to them.
        question = _extract_between(prompt, "USER QUESTION:", "SCHEMA")
        schema_block = _extract_between(prompt, "SCHEMA:", "Respond")
        columns = _parse_columns(schema_block)

        return _rule_based_plan(question.strip(), columns)


def _extract_between(text: str, start: str, end: str) -> str:

    try:
        s = text.index(start) + len(start)
        e = text.index(end, s)
        return text[s:e]
    except ValueError:
        return ""


def _parse_columns(schema_block: str) -> list[str]:
    """Extracts column names from the fixed-width table produced by
    data.profiler.profile_to_prompt_text (name is left-justified in a
    24-char field). A naive whitespace split would truncate multi-word
    names like 'Order Date' down to just 'Order', so we slice by the
    known column width instead."""

    cols = []

    for line in schema_block.splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith(("column", "---", "rows", "columns:")):
            continue
        name = line[:24].strip()
        if name:
            cols.append(name)

    return cols


def _guess_column(columns: list[str], keywords: list[str]) -> str | None:

    for kw in keywords:
        for c in columns:
            if kw in c.lower():
                return c

    return None


def _rule_based_explain(prompt: str) -> str:

    analysis_performed = _extract_between(prompt, "Analysis performed:", "\nThe computed result")

    # If the plan flagged this as a causal question the dataset can't
    # actually answer, surface that caveat directly instead of pretending
    # a top-of-the-list number is "the answer" to a why-question.
    if CAUSATION_CAVEAT in analysis_performed:
        return analysis_performed.strip()

    result_text = _extract_between(prompt, "is:\n", "\nIn one or two")
    lines = [l for l in result_text.strip().splitlines() if l.strip()]

    if not lines:
        return "Here is the result of that analysis."

    if len(lines) == 1:
        return f"Based on your data: {lines[0].strip()}."

    top = lines[0].strip()
    return f"The top result is {top}, based on the computed values from your dataset."


_CAUSAL_KEYWORDS = ["why", "cause", "caused", "reason", "reasons"]

_NUMERIC_KEYWORDS = ["revenue", "sales", "amount", "total", "profit", "price", "value", "quantity"]
_TIME_KEYWORDS = ["date", "month", "year", "time", "period"]
_CATEGORY_KEYWORDS = {
    "region": ["region", "area", "territory"],
    "product": ["product", "item", "sku"],
    "category": ["category", "segment"],
    "customer": ["customer", "client"],
}


def _rule_based_plan(question: str, columns: list[str]) -> str:

    q = question.lower()

    metric = _guess_column(columns, _NUMERIC_KEYWORDS) or (columns[-1] if columns else "value")
    time_col = _guess_column(columns, _TIME_KEYWORDS)

    group_col = None
    for label, kws in _CATEGORY_KEYWORDS.items():
        if label in q or any(kw in q for kw in kws):
            group_col = _guess_column(columns, kws)
            if group_col:
                break

    if group_col is None:
        group_col = _guess_column(columns, ["region", "product", "category", "customer"])

    # Causal ("why") questions are checked first and take priority over
    # every other branch below: even if the question also mentions a region
    # or product, ChatBI should not imply it knows *why* something changed
    # when the dataset has no fields describing external causes.
    if any(kw in q for kw in _CAUSAL_KEYWORDS):
        return _causal_fallback_plan(metric, time_col)

    if ("trend" in q or "over time" in q or "by month" in q or "monthly" in q) and time_col:
        code = _monthly_trend_code(metric, time_col)
        chart = "line"
        explanation = f"Grouped '{metric}' by month using '{time_col}' and summed each month."

    elif "top" in q and group_col:
        n = 5
        for tok in q.split():
            if tok.isdigit():
                n = int(tok)
                break
        code = (
            f"result = df.groupby('{group_col}')['{metric}'].sum()"
            f".sort_values(ascending=False).head({n})"
        )
        chart = "bar"
        explanation = f"Grouped '{metric}' by '{group_col}', summed, sorted descending, kept top {n}."

    elif ("average" in q or "avg" in q or "mean" in q) and group_col:
        code = f"result = df.groupby('{group_col}')['{metric}'].mean().sort_values(ascending=False)"
        chart = "bar"
        explanation = f"Computed the mean of '{metric}' for each '{group_col}'."

    elif group_col:
        code = f"result = df.groupby('{group_col}')['{metric}'].sum().sort_values(ascending=False)"
        chart = "bar"
        explanation = f"Grouped '{metric}' by '{group_col}' and summed within each group."

    elif time_col:
        code = _monthly_trend_code(metric, time_col)
        chart = "line"
        explanation = f"Grouped '{metric}' by month using '{time_col}'."

    else:
        code = f"result = df['{metric}'].describe()"
        chart = "none"
        explanation = f"No clear grouping column found, so returning summary statistics for '{metric}'."

    return _format_analysis_block(metric, group_col or time_col or "", chart, explanation, code)


def _monthly_trend_code(metric: str, time_col: str) -> str:

    return (
        f"result = df.groupby(df['{time_col}'].dt.to_period('M'))['{metric}']"
        f".sum().sort_index()\n"
        f"result.index = result.index.astype(str)"
    )


def _causal_fallback_plan(metric: str, time_col: str | None) -> str:
    """Produces an honest response for "why did X happen" style questions.

    The dataset ChatBI has access to almost never contains the fields that
    would actually explain a cause (marketing spend, pricing changes,
    competitor activity, and so on). Rather than let the model invent a
    plausible-sounding but fabricated cause, this always computes the
    closest available *descriptive* view of the metric and states plainly,
    via CAUSATION_CAVEAT, that it is not a causal explanation.
    """

    if time_col:
        code = _monthly_trend_code(metric, time_col)
        chart = "line"
        explanation = (
            f"'{metric}' {CAUSATION_CAVEAT} from this dataset alone - it contains no fields "
            f"describing external factors (marketing spend, pricing changes, headcount, "
            f"competitor activity, etc.). Showing the trend of '{metric}' by month using "
            f"'{time_col}' as the closest available context; use it as a starting point for "
            f"further investigation, not as an answer to 'why'."
        )
    else:
        code = f"result = df['{metric}'].describe()"
        chart = "none"
        explanation = (
            f"'{metric}' {CAUSATION_CAVEAT} from this dataset alone - it contains no fields "
            f"describing external factors. Showing summary statistics for '{metric}' instead."
        )

    return _format_analysis_block(metric, time_col or "", chart, explanation, code)


def _format_analysis_block(metric: str, secondary_column: str, chart: str,
                            explanation: str, code: str) -> str:

    return (
        "<analysis>\n"
        f"columns_used: {metric}, {secondary_column}\n"
        f"chart: {chart}\n"
        f"explanation: {explanation}\n"
        "code:\n"
        f"{code}\n"
        "</analysis>"
    )
