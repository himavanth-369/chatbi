"""Tests for models/runtime.py - the demo provider, including the
causal-question honesty behavior (see CODE_GUIDE.md -> "Prompt
Engineering" and the final acceptance test in the project instructions)."""
import unittest

from core.planner import build_prompt, parse_response
from models.runtime import CAUSATION_CAVEAT, RuleBasedDemoProvider


SCHEMA = (
    "Column                  Type          Notes\n"
    "Order Date              datetime      2025-01-01 to 2025-06-28\n"
    "Region                  categorical   values: North, South\n"
    "Revenue                 float         range 10..100"
)


class TestRuleBasedDemoProvider(unittest.TestCase):

    def test_produces_parseable_plan_for_top_n_question(self):
        prompt = build_prompt("What were our top 3 regions by revenue?", SCHEMA)
        raw = RuleBasedDemoProvider().generate(prompt)
        plan = parse_response(raw)
        self.assertIn(plan.chart, ("bar", "line", "none"))
        self.assertIn("result", plan.code)

    def test_trend_question_uses_date_column_not_truncated(self):
        prompt = build_prompt("Show monthly revenue trend", SCHEMA)
        raw = RuleBasedDemoProvider().generate(prompt)
        plan = parse_response(raw)
        self.assertIn("Order Date", plan.code)
        self.assertEqual(plan.chart, "line")

    def test_causal_question_does_not_invent_a_cause(self):
        prompt = build_prompt("Why did revenue decrease?", SCHEMA)
        raw = RuleBasedDemoProvider().generate(prompt)
        plan = parse_response(raw)
        self.assertIn(CAUSATION_CAVEAT, plan.explanation)

    def test_causal_explanation_is_forwarded_verbatim_in_explain_mode(self):
        explain_prompt = (
            "TASK: explain_result\n"
            'The user asked: "Why did revenue decrease?"\n'
            f"Analysis performed: 'Revenue' {CAUSATION_CAVEAT} from this dataset alone.\n"
            "The computed result (already verified real data) is:\n2025-01: 100\n"
            "In one or two sentences, state the answer..."
        )
        answer = RuleBasedDemoProvider().generate(explain_prompt)
        self.assertIn(CAUSATION_CAVEAT, answer)

    def test_explain_mode_normal_question(self):
        text = RuleBasedDemoProvider().generate(
            'TASK: explain_result\nThe user asked: "What was our best month?"\n'
            "Analysis performed: Grouped revenue by month.\n"
            "The computed result (already verified real data) is:\nMarch: 680000\n"
            "In one or two sentences, state the answer..."
        )
        self.assertTrue("March" in text or "680000" in text)


if __name__ == "__main__":
    unittest.main()
