"""Tests for data/loader.py."""
import tempfile
import unittest
from pathlib import Path

from data.loader import DatasetLoadError, UnsupportedFileError, load_dataset


class TestLoadDataset(unittest.TestCase):

    def test_missing_file_raises(self):
        with self.assertRaises(DatasetLoadError):
            load_dataset("does_not_exist.csv")

    def test_unsupported_extension_raises(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.json"
            path.write_text("{}")
            with self.assertRaises(UnsupportedFileError):
                load_dataset(path)

    def test_loads_valid_csv(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.csv"
            path.write_text("Region,Revenue\nNorth,100\nSouth,200\n")
            df = load_dataset(path)
            self.assertEqual(len(df), 2)
            self.assertIn("Region", df.columns)

    def test_empty_dataset_raises(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.csv"
            path.write_text("Region,Revenue\n")
            with self.assertRaises(DatasetLoadError):
                load_dataset(path)

    def test_date_column_auto_detected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.csv"
            path.write_text("Order Date,Revenue\n2025-01-01,100\n2025-01-02,200\n")
            df = load_dataset(path, auto_detect_dates=True)
            self.assertTrue(str(df["Order Date"].dtype).startswith("datetime"))

    def test_file_size_limit_enforced(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.csv"
            path.write_text("Region,Revenue\nNorth,100\n")
            with self.assertRaises(DatasetLoadError):
                load_dataset(path, max_file_size_mb=0)


if __name__ == "__main__":
    unittest.main()
