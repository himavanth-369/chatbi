"""Tests for core/config.py - settings persistence.

Includes a regression test for a deadlock that occurred the first time
config.yaml was missing: load_config() acquired a non-reentrant Lock and
then called save_config(), which tried to acquire the same lock again.
Fixed by switching to RLock - see core/config.py.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import config as config_module


class TestConfig(unittest.TestCase):

    def test_load_config_does_not_deadlock_when_file_missing(self):
        # This is the exact scenario that used to hang forever: config.yaml
        # doesn't exist yet, so load_config() has to create it by calling
        # save_config() while still holding its own lock. If this test
        # doesn't finish (rather than failing an assertion), the bug is back.
        with tempfile.TemporaryDirectory() as d:
            fresh_path = Path(d) / "config.yaml"
            self.assertFalse(fresh_path.exists())

            with mock.patch.object(config_module, "_CONFIG_PATH", fresh_path):
                cfg = config_module.load_config()

            self.assertIn("models", cfg)
            self.assertTrue(fresh_path.exists())

    def test_default_config_has_expected_sections(self):
        cfg = config_module._default_config()
        for section in ("models", "data", "analysis", "appearance", "server"):
            self.assertIn(section, cfg)

    def test_load_config_fills_missing_keys_from_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            partial_path = Path(d) / "config.yaml"
            partial_path.write_text("models: {}\n")

            with mock.patch.object(config_module, "_CONFIG_PATH", partial_path):
                cfg = config_module.load_config()

            self.assertIn("context_length", cfg["models"])
            self.assertIn("data", cfg)

    def test_save_then_load_round_trips(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.yaml"

            with mock.patch.object(config_module, "_CONFIG_PATH", path):
                cfg = config_module.load_config()
                cfg["models"]["temperature"] = 0.9
                config_module.save_config(cfg)

                reloaded = config_module.load_config()
                self.assertEqual(reloaded["models"]["temperature"], 0.9)


if __name__ == "__main__":
    unittest.main()
