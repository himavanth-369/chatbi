"""Tests for visualization/chart_generator.py."""
import unittest

import pandas as pd

from visualization.chart_generator import generate_chart


class TestGenerateChart(unittest.TestCase):

    def test_bar_chart_returns_data_uri(self):
        s = pd.Series([100, 200, 150], index=["North", "South", "West"], name="Revenue")
        uri = generate_chart(s, "bar")
        self.assertIsNotNone(uri)
        self.assertTrue(uri.startswith("data:image/png;base64,"))

    def test_line_chart_returns_data_uri(self):
        s = pd.Series([10, 20, 30], index=["Jan", "Feb", "Mar"], name="Revenue")
        uri = generate_chart(s, "line")
        self.assertIsNotNone(uri)

    def test_pie_chart_returns_data_uri(self):
        s = pd.Series([10, 20, 30], index=["A", "B", "C"], name="Revenue")
        uri = generate_chart(s, "pie")
        self.assertIsNotNone(uri)

    def test_chart_type_none_returns_none(self):
        s = pd.Series([10, 20], index=["a", "b"])
        self.assertIsNone(generate_chart(s, "none"))

    def test_none_result_returns_none(self):
        self.assertIsNone(generate_chart(None, "bar"))


if __name__ == "__main__":
    unittest.main()
