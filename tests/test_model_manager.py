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

    def test_quoted_path_is_stripped(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")
            resolved = validate_model_path(f'"{path}"')
            self.assertEqual(resolved, path.resolve())

    def test_path_with_surrounding_whitespace_is_stripped(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")
            resolved = validate_model_path(f"   {path}   ")
            self.assertEqual(resolved, path.resolve())


class TestModelManager(unittest.TestCase):

    def test_select_invalid_path_returns_error_status(self):
        manager = ModelManager()
        result = manager.select_model("/nope.gguf")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_code"], "file_invalid")

    def test_select_valid_extension_but_no_runtime_is_reported_as_error_not_success(self):
        # This is the "never silently downgrade" behavior: a .gguf file
        # exists and passes validation, but llama-cpp-python isn't
        # installed in this test environment, so loading it must be
        # reported as a failure - never as quiet success via the demo
        # fallback underneath.
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")

            manager = ModelManager()
            result = manager.select_model(str(path))

            self.assertEqual(result["status"], "error")
            self.assertIn("error_code", result)
            self.assertNotEqual(result["status"], "loaded")

    def test_status_reflects_failed_load_not_generic_demo_message(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")

            manager = ModelManager()
            manager.select_model(str(path))
            status = manager.status()

            self.assertIn(status["state"], ("runtime_unavailable", "load_failed"))
            self.assertTrue(status["using_demo_fallback"])
            self.assertIn("reason", status)

    def test_get_provider_falls_back_to_demo_when_nothing_selected(self):
        manager = ModelManager()
        provider = manager.get_provider()
        self.assertIsInstance(provider, RuleBasedDemoProvider)

    def test_get_provider_falls_back_to_demo_after_failed_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "model.gguf"
            path.write_bytes(b"fake gguf bytes")

            manager = ModelManager()
            manager.select_model(str(path))
            provider = manager.get_provider()

            self.assertIsInstance(provider, RuleBasedDemoProvider)

    def test_unload_model_clears_selection(self):
        manager = ModelManager()
        result = manager.unload_model()
        self.assertEqual(result["status"], "none_selected")
        self.assertIsNone(manager.current_model_details())

    def test_status_not_loaded_when_nothing_ever_selected(self):
        manager = ModelManager()
        manager.unload_model()
        status = manager.status()
        self.assertEqual(status["state"], "not_loaded")


class TestSelfCheck(unittest.TestCase):

    def test_self_check_reports_missing_runtime(self):
        manager = ModelManager()
        manager.unload_model()
        report = manager.run_self_check()
        self.assertFalse(report["llama_cpp_installed"])
        self.assertIn("not installed", report["summary"].lower())

    def test_self_check_includes_python_version(self):
        manager = ModelManager()
        report = manager.run_self_check()
        self.assertTrue(report["python_version"])
        self.assertTrue(report["python_executable"])


if __name__ == "__main__":
    unittest.main()
