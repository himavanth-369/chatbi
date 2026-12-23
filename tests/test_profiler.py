"""Tests for data/profiler.py."""
import unittest

import pandas as pd

from data.profiler import profile_dataframe, profile_to_prompt_text


def make_df():
    return pd.DataFrame({
        "Order Date": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"]),
        "Region": ["North", "South", "North"],
        "Revenue": [100.0, 200.0, 150.0],
    })


class TestProfiler(unittest.TestCase):

    def test_profile_shape(self):
        profile = profile_dataframe(make_df(), preview_rows=2)
        self.assertEqual(profile["row_count"], 3)
        self.assertEqual(profile["column_count"], 3)
        self.assertEqual(len(profile["preview"]), 2)

    def test_column_kinds_detected(self):
        profile = profile_dataframe(make_df())
        kinds = {c["name"]: c["type"] for c in profile["columns"]}
        self.assertEqual(kinds["Order Date"], "datetime")
        self.assertEqual(kinds["Region"], "categorical")
        self.assertEqual(kinds["Revenue"], "float")

    def test_prompt_text_contains_columns(self):
        profile = profile_dataframe(make_df())
        text = profile_to_prompt_text(profile)
        self.assertIn("Region", text)
        self.assertIn("Revenue", text)

    def test_multiword_column_name_not_truncated(self):
        # models/runtime.py's demo provider depends on this exact 24-char
        # fixed-width layout to recover full column names like "Order Date"
        profile = profile_dataframe(make_df())
        text = profile_to_prompt_text(profile)
        for line in text.splitlines():
            if line.startswith("Order Date"):
                self.assertTrue(line[:24].strip() == "Order Date")
                return
        self.fail("Order Date column line not found in prompt text")


if __name__ == "__main__":
    unittest.main()
