"""Tests for models/scanner.py."""
import tempfile
import unittest
from pathlib import Path

from models.scanner import scan_for_models


class TestScanForModels(unittest.TestCase):

    def test_ignores_missing_directories(self):
        models = scan_for_models(["nonexistent_dir_xyz"], lambda p: Path(p))
        self.assertEqual(models, [])

    def test_finds_gguf_and_reads_filename_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            gguf_file = Path(d) / "tinyllama-1.1b-chat.Q4_K_M.gguf"
            gguf_file.write_bytes(b"not a real gguf file, just bytes for the test")
            models = scan_for_models([d], lambda p: Path(p))
            self.assertEqual(len(models), 1)
            self.assertTrue(models[0].filename.endswith(".gguf"))
            self.assertEqual(models[0].quantization, "Q4_K_M")
            self.assertEqual(models[0].parameter_count, "1.1B")

    def test_ignores_non_gguf_files(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "notes.txt").write_text("hello")
            models = scan_for_models([d], lambda p: Path(p))
            self.assertEqual(models, [])


if __name__ == "__main__":
    unittest.main()
