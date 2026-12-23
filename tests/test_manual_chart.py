"""Tests for core/manual_chart.py - backs the Graph tab."""
import unittest

import pandas as pd

from core.manual_chart import GraphBuildError, build_manual_series


def make_df():
    return pd.DataFrame({
        "Region": ["North", "South", "North", "West"],
        "Customer": ["A", "B", "C", "D"],
        "Revenue": [100, 200, 150, 50],
    })


class TestBuildManualSeries(unittest.TestCase):

    def test_sum_aggregation(self):
        result = build_manual_series(make_df(), "Region", "Revenue", agg="sum")
        self.assertEqual(result["North"], 250)

    def test_mean_aggregation(self):
        result = build_manual_series(make_df(), "Region", "Revenue", agg="mean")
        self.assertEqual(result["North"], 125)

    def test_count_aggregation_works_on_non_numeric(self):
        result = build_manual_series(make_df(), "Region", "Customer", agg="count")
        self.assertEqual(result["North"], 2)

    def test_unknown_group_column_raises_friendly_error(self):
        with self.assertRaises(GraphBuildError):
            build_manual_series(make_df(), "NotAColumn", "Revenue", agg="sum")

    def test_unknown_metric_column_raises_friendly_error(self):
        with self.assertRaises(GraphBuildError):
            build_manual_series(make_df(), "Region", "NotAColumn", agg="sum")

    def test_non_numeric_metric_rejected_for_sum(self):
        with self.assertRaises(GraphBuildError):
            build_manual_series(make_df(), "Region", "Customer", agg="sum")

    def test_unknown_aggregation_rejected(self):
        with self.assertRaises(GraphBuildError):
            build_manual_series(make_df(), "Region", "Revenue", agg="median")

    def test_result_is_sorted_descending(self):
        result = build_manual_series(make_df(), "Region", "Revenue", agg="sum")
        self.assertTrue(all(result.iloc[i] >= result.iloc[i + 1] for i in range(len(result) - 1)))


if __name__ == "__main__":
    unittest.main()
