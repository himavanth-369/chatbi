"""Tests for models/manager.py - manual path validation and load/unload."""
import tempfile
import unittest
from pathlib import Path

from models.manager import ModelManager, ModelValidationError, validate_model_path
from models.runtime import RuleBasedDemoProvider


class TestValidateModelPath(unittest.TestCase):

    def test_empty_path_rejected(self):
        with self.assertRaises(ModelValidationError):
            validate_model_path("")

    def test_missing_file_rejected_with_plain_message(self):
        with self.assertRaises(ModelValidationError) as ctx:
            validate_model_path("/definitely/not/a/real/path.gguf")
        message = str(ctx.exception)
        self.assertNotIn("Traceback", message)
        self.assertIn("not found", message.lower())

    def test_wrong_extension_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.bin"
            path.write_bytes(b"not gguf")
            with self.assertRaises(ModelValidationError):
                validate_model_path(str(path))

    def test_directory_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ModelValidationError):
                validate_model_path(d)

    def test_valid_gguf_path_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")
            resolved = validate_model_path(str(path))
            self.assertEqual(resolved.suffix, ".gguf")


class TestModelManager(unittest.TestCase):

    def test_select_invalid_path_returns_error_status(self):
        manager = ModelManager()
        result = manager.select_model("/nope.gguf")
        self.assertEqual(result["status"], "error")

    def test_get_provider_falls_back_to_demo_when_nothing_selected(self):
        manager = ModelManager()
        provider = manager.get_provider()
        self.assertIsInstance(provider, RuleBasedDemoProvider)

    def test_unload_model_clears_selection(self):
        manager = ModelManager()
        result = manager.unload_model()
        self.assertEqual(result["status"], "none_selected")
        self.assertIsNone(manager.current_model_details())


if __name__ == "__main__":
    unittest.main()
