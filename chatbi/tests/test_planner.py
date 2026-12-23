"""Tests for core/planner.py - prompt building and response parsing."""
import unittest

from core.planner import PlanParseError, build_prompt, parse_response


class TestPlanner(unittest.TestCase):

    def test_build_prompt_contains_question_and_schema(self):
        prompt = build_prompt("Top products?", "Column Type\nRevenue float")
        self.assertIn("Top products?", prompt)
        self.assertIn("Revenue float", prompt)

    def test_parse_valid_response(self):
        raw = (
            "<analysis>\n"
            "columns_used: Region, Revenue\n"
            "chart: bar\n"
            "explanation: Sums revenue per region.\n"
            "code:\n"
            "result = df.groupby('Region')['Revenue'].sum()\n"
            "</analysis>"
        )
        plan = parse_response(raw)
        self.assertEqual(plan.columns_used, ["Region", "Revenue"])
        self.assertEqual(plan.chart, "bar")
        self.assertIn("groupby", plan.code)

    def test_parse_response_strips_markdown_fences(self):
        raw = (
            "<analysis>\n"
            "columns_used: Revenue\n"
            "chart: none\n"
            "explanation: test\n"
            "code:\n"
            "```python\n"
            "result = df['Revenue'].sum()\n"
            "```\n"
            "</analysis>"
        )
        plan = parse_response(raw)
        self.assertEqual(plan.code, "result = df['Revenue'].sum()")

    def test_parse_invalid_chart_defaults_to_none(self):
        raw = (
            "<analysis>\ncolumns_used: Revenue\nchart: donut\nexplanation: test\n"
            "code:\nresult = df['Revenue'].sum()\n</analysis>"
        )
        plan = parse_response(raw)
        self.assertEqual(plan.chart, "none")

    def test_parse_garbage_raises(self):
        with self.assertRaises(PlanParseError):
            parse_response("not a valid analysis block at all")


if __name__ == "__main__":
    unittest.main()
