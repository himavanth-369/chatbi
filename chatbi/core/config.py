"""Load/save the single YAML config file used across ChatBI.

See CODE_GUIDE.md -> "Settings Persistence" for where this file lives,
what it contains, and how a user resets it.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import yaml


_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "config.yaml"

# RLock, not Lock: load_config() calls save_config() while already holding
# the lock (to create the file on first run). A plain Lock would deadlock
# a single thread trying to acquire it twice; RLock allows that.
_lock = threading.RLock()


def _default_config() -> dict:

    return {
        "models": {
            "search_paths": ["./local_models"],
            "selected": "",
            "context_length": 4096,
            "temperature": 0.2,
            "max_tokens": 512,
            "n_threads": 4,
            "n_gpu_layers": 0,
        },
        "data": {
            "max_file_size_mb": 200,
            "preview_rows": 20,
            "auto_detect_dates": True,
        },
        "analysis": {
            "max_execution_seconds": 8,
            "max_generated_code_chars": 4000,
            "allow_charts": True,
        },
        "appearance": {"theme": "light"},
        "server": {"host": "127.0.0.1", "port": 5000, "debug": False},
    }


def load_config() -> dict:

    with _lock:
        if not _CONFIG_PATH.exists():
            cfg = _default_config()
            save_config(cfg)
            return cfg

        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}

        # Merge with defaults so a config.yaml from an older version (with
        # fewer keys) never crashes the app - missing keys are filled in,
        # existing values are left alone.
        defaults = _default_config()
        for section, values in defaults.items():
            cfg.setdefault(section, {})
            if isinstance(values, dict):
                for k, v in values.items():
                    cfg[section].setdefault(k, v)

        return cfg


def save_config(cfg: dict) -> None:

    with _lock:
        _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, sort_keys=False)


def resolve_path(p: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(p))).resolve()
