"""The BI Agent ties every layer together for a single question:

  schema/profile -> prompt -> LLM plan -> validate -> execute -> chart -> explain

It never lets the LLM touch the dataframe directly, and never lets the
LLM's prose stand in for a real computed answer. See CODE_GUIDE.md ->
"Architecture" for the full data-flow diagram this function implements.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd

from data.profiler import profile_to_prompt_text
from visualization.chart_generator import generate_chart

from .conversation import ConversationStore, Turn
from .executor import ExecutionError, run_analysis_code
from .planner import PlanParseError, build_prompt, parse_response
from .validator import ValidationError, validate_code


log = logging.getLogger("chatbi.agent")


@dataclass
class AgentResponse:
    ok: bool
    answer: str
    chart: str | None = None
    explanation: str | None = None
    code: str | None = None
    error: str | None = None
    result_table: list | None = None


class BIAgent:

    def __init__(self, model_manager, conversation_store: ConversationStore, config: dict):
        self.model_manager = model_manager
        self.conversation_store = conversation_store
        self.config = config

    def answer_question(self, session_id: str, question: str, df: pd.DataFrame,
                         profile: dict) -> AgentResponse:

        provider = self.model_manager.get_provider()

        schema_text = profile_to_prompt_text(profile)
        context_text = self.conversation_store.context_text(session_id)
        prompt = build_prompt(question, schema_text, context_text)

        analysis_cfg = self.config.get("analysis", {})
        max_tokens = self.config.get("models", {}).get("max_tokens", 512)
        temperature = self.config.get("models", {}).get("temperature", 0.2)

        # ---- step 1: ask the model for an analysis plan -------------------

        try:
            raw = provider.generate(prompt, max_tokens=max_tokens, temperature=temperature)
        except Exception as e:
            log.warning("Model failed to respond: %s", e)
            return AgentResponse(ok=False, answer="", error=f"The model failed to respond: {e}")

        try:
            plan = parse_response(raw)
        except PlanParseError as e:
            log.warning("Could not parse model response into a plan: %s", e)
            return AgentResponse(ok=False, answer="", error=str(e))

        # ---- step 2: validate the generated code before running it --------

        try:
            validate_code(
                plan.code,
                allowed_columns=list(df.columns),
                max_chars=analysis_cfg.get("max_generated_code_chars", 4000),
            )
        except ValidationError as e:
            log.warning("Generated code rejected by validator: %s", e)
            return AgentResponse(
                ok=False,
                answer="",
                error=f"The generated analysis couldn't be run safely: {e}",
                code=plan.code,
            )

        # ---- step 3: execute against the real dataframe -------------------

        try:
            result = run_analysis_code(
                plan.code, df, timeout_seconds=analysis_cfg.get("max_execution_seconds", 8)
            )
        except ExecutionError as e:
            # e's message is already plain-language (see core/executor.py);
            # the technical traceback was logged there, not passed up here.
            return AgentResponse(ok=False, answer="", error=str(e), code=plan.code)

        result_text, result_table = _stringify_result(result)

        # ---- step 4: chart, generated from the real result only -----------

        chart_uri = None
        if analysis_cfg.get("allow_charts", True):
            chart_uri = generate_chart(result, plan.chart)

        # ---- step 5: ask the model to phrase the final answer -------------

        # plan.explanation is forwarded here so the demo provider (and any
        # real model) can recognize a causal-question caveat and repeat it
        # verbatim rather than confidently narrating a number as "the
        # answer" to a question about *why* something happened. See
        # models/runtime.py -> CAUSATION_CAVEAT.
        explain_prompt = (
            "TASK: explain_result\n"
            f'The user asked: "{question}"\n'
            f"Analysis performed: {plan.explanation}\n"
            f"The computed result (already verified real data) is:\n{result_text}\n"
            "In one or two sentences, state the answer to the user's question using "
            "these exact values. If the analysis performed indicates the dataset "
            "cannot establish causation, say so plainly instead of inventing a cause."
        )

        try:
            answer_text = provider.generate(explain_prompt, max_tokens=150, temperature=0.3).strip()
        except Exception as e:
            log.warning("Model failed to produce a final explanation, falling back to plan text: %s", e)
            answer_text = plan.explanation

        self.conversation_store.add_turn(
            session_id,
            Turn(
                question=question,
                explanation=plan.explanation,
                columns_used=plan.columns_used,
                result_preview=result_text[:300],
            ),
        )

        return AgentResponse(
            ok=True,
            answer=answer_text or plan.explanation,
            chart=chart_uri,
            explanation=plan.explanation,
            code=plan.code,
            result_table=result_table,
        )


def _stringify_result(result):
    """Returns (plain_text_for_prompt, json_safe_table_for_ui)."""

    if isinstance(result, pd.Series):
        text = "\n".join(f"{idx}: {val}" for idx, val in result.items())
        table = [{"label": str(idx), "value": _jsonify(val)} for idx, val in result.items()]
        return text, table

    if isinstance(result, pd.DataFrame):
        preview = result.head(20)
        text = preview.to_string()
        table = preview.to_dict(orient="records")
        return text, table

    return str(result), [{"value": _jsonify(result)}]


def _jsonify(v):

    if isinstance(v, (int, float, str, bool)) or v is None:
        return v

    return str(v)
