"""Tests for core/executor.py - sandboxed execution with timeout."""
import unittest

import pandas as pd

from core.executor import ExecutionError, run_analysis_code


def make_df():
    return pd.DataFrame({
        "Region": ["North", "South", "North", "West"],
        "Revenue": [100, 200, 150, 50],
    })


class TestRunAnalysisCode(unittest.TestCase):

    def test_basic_execution(self):
        result = run_analysis_code("result = df['Revenue'].sum()", make_df(), timeout_seconds=5)
        self.assertEqual(result, 500)

    def test_groupby_execution(self):
        result = run_analysis_code(
            "result = df.groupby('Region')['Revenue'].sum().sort_values(ascending=False)",
            make_df(),
            timeout_seconds=5,
        )
        self.assertEqual(result.iloc[0], 250)  # North: 100 + 150

    def test_missing_result_variable_raises(self):
        with self.assertRaises(ExecutionError):
            run_analysis_code("x = df['Revenue'].sum()", make_df(), timeout_seconds=5)

    def test_runtime_error_is_captured_not_raised_raw(self):
        with self.assertRaises(ExecutionError) as ctx:
            run_analysis_code("result = df['DoesNotExist'].sum()", make_df(), timeout_seconds=5)
        # the user-facing message must be plain language, never a raw traceback
        message = str(ctx.exception)
        self.assertNotIn("Traceback", message)
        self.assertNotIn("KeyError", message)

    def test_timeout_is_enforced(self):
        code = "i = 0\nwhile True:\n    i += 1\nresult = i"
        with self.assertRaises(ExecutionError):
            run_analysis_code(code, make_df(), timeout_seconds=1)


if __name__ == "__main__":
    unittest.main()
