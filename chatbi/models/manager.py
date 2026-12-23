"""ModelManager: the single object the rest of the app talks to for
everything model-related (discovery, selection, loading, status).

See CODE_GUIDE.md -> "Model Runtime" for the full explanation of how this
fits together with models/runtime.py and models/scanner.py.
"""
from __future__ import annotations

import logging
from pathlib import Path

from core.config import load_config, resolve_path, save_config

from .metadata import guess_param_count, guess_quantization, read_gguf_metadata
from .runtime import LLMProvider, LocalGGUFProvider, RuleBasedDemoProvider
from .scanner import ModelInfo, scan_for_models

log = logging.getLogger("chatbi.models")


class ModelValidationError(ValueError):
    """Raised with a message that is already safe to show to a non-technical
    user - never a raw Python exception or traceback."""


def validate_model_path(raw_path: str) -> Path:
    """Checks a user-supplied model path before we ever attempt to load it.

    Every failure here raises ModelValidationError with a plain-language
    message, precisely because this is the function that stands between
    "user typed something into a text box" and "we open a file". Nothing
    below should ever let a raw FileNotFoundError/OSError reach the UI.
    """

    if not raw_path or not raw_path.strip():
        raise ModelValidationError("Enter a path to a .gguf model file.")

    path = resolve_path(raw_path.strip())

    if not path.exists():
        raise ModelValidationError(
            f"Model file was not found at the specified path: {path}"
        )

    if path.is_dir():
        raise ModelValidationError(
            "That path points to a folder, not a file. "
            "Enter the full path to a single .gguf file."
        )

    if path.suffix.lower() != ".gguf":
        raise ModelValidationError(
            f"'{path.suffix or '(no extension)'}' is not a supported model format. "
            "ChatBI loads models in GGUF format (file extension .gguf)."
        )

    try:
        with open(path, "rb") as f:
            f.read(4)
    except OSError as e:
        raise ModelValidationError(
            f"The model file exists but could not be read (permission denied?): {e}"
        ) from e

    return path


class ModelManager:

    def __init__(self):
        self._provider: LLMProvider | None = None
        self._active_model_path: str | None = None
        self._load_error: str | None = None
        self._load_attempted = False

    # -- discovery -----------------------------------------------------

    def list_models(self) -> list[dict]:
        cfg = load_config()
        infos = scan_for_models(cfg["models"]["search_paths"], resolve_path)
        selected = cfg["models"].get("selected", "")

        out = []
        for info in infos:
            d = info.to_dict()
            d["selected"] = info.path == selected or info.filename == selected
            out.append(d)
        return out

    def add_search_path(self, path: str) -> None:
        cfg = load_config()
        paths = cfg["models"]["search_paths"]
        if path not in paths:
            paths.append(path)
        save_config(cfg)

    # -- selection / loading --------------------------------------------

    def select_model(self, model_path: str) -> dict:
        """Validates and loads a model given a path the user typed in, or
        clicked from the scanned list. This is the single entry point both
        UI paths funnel through, so manual entry and scan-and-click get
        identical validation and error handling."""

        try:
            validated_path = validate_model_path(model_path)
        except ModelValidationError as e:
            log.warning("Model validation failed for '%s': %s", model_path, e)
            return {"status": "error", "message": str(e)}

        cfg = load_config()
        cfg["models"]["selected"] = str(validated_path)
        save_config(cfg)
        self._load_attempted = True

        log.info("Loading model: %s", validated_path)
        return self._load_selected(cfg)

    def unload_model(self) -> dict:
        cfg = load_config()
        cfg["models"]["selected"] = ""
        save_config(cfg)

        self._provider = None
        self._active_model_path = None
        self._load_error = None
        self._load_attempted = True

        log.info("Model unloaded; falling back to demo engine.")
        return {"status": "none_selected"}

    def _load_selected(self, cfg: dict) -> dict:
        path = cfg["models"].get("selected") or ""

        if not path:
            self._provider = None
            self._active_model_path = None
            return {"status": "none_selected"}

        try:
            validate_model_path(path)
        except ModelValidationError as e:
            # The configured model has become invalid since it was last
            # selected (e.g. the file was moved or deleted). Fall back to
            # the demo engine rather than crashing on startup.
            log.warning("Previously selected model is no longer valid: %s", e)
            self._provider = None
            self._load_error = str(e)
            return {"status": "error", "message": str(e)}

        try:
            self._provider = LocalGGUFProvider(
                model_path=path,
                n_ctx=cfg["models"]["context_length"],
                n_threads=cfg["models"]["n_threads"],
                n_gpu_layers=cfg["models"]["n_gpu_layers"],
            )
        except Exception as e:  # pragma: no cover - depends on local binary model
            self._provider = None
            self._load_error = f"Model could not be loaded: {e}"
            log.error("Model load raised an exception: %s", e)
            return {"status": "error", "message": self._load_error}

        if self._provider.is_ready():
            self._active_model_path = path
            log.info("Model loaded successfully: %s", path)
            return {"status": "loaded", "model": path}

        # llama-cpp-python missing, or the runtime rejected the file
        self._load_error = getattr(self._provider, "_load_error", "Model failed to load.")
        log.warning("Model load did not become ready: %s", self._load_error)
        self._provider = None
        return {"status": "fallback_demo", "message": self._load_error}

    # -- status / metadata ------------------------------------------------

    def status(self) -> dict:
        cfg = load_config()
        selected = cfg["models"].get("selected", "")

        if not selected:
            return {"state": "no_model_selected", "using_demo_fallback": True}

        if not self._load_attempted:
            self.ensure_loaded_from_config()

        if self._provider is not None and self._provider.is_ready():
            return {
                "state": "loaded",
                "model": self._active_model_path,
                "using_demo_fallback": False,
            }

        return {
            "state": "unavailable",
            "reason": self._load_error or "not loaded yet",
            "using_demo_fallback": True,
        }

    def current_model_details(self) -> dict | None:
        """Returns display metadata for whatever model is currently
        configured (selected), regardless of whether it came from the
        scanned list or was typed in manually. Used to populate the
        "current model" card in the sidebar."""

        cfg = load_config()
        selected = cfg["models"].get("selected", "")
        if not selected:
            return None

        path = Path(selected)
        details = {
            "path": str(path),
            "filename": path.name,
            "format": "GGUF",
            "size_gb": None,
            "quantization": guess_quantization(path.name),
            "parameter_count": guess_param_count(path.name),
            "context_length": None,
        }

        try:
            details["size_gb"] = round(path.stat().st_size / (1024 ** 3), 2)
        except OSError:
            pass

        meta = read_gguf_metadata(path)
        if meta.get("context_length"):
            details["context_length"] = meta["context_length"]

        return details

    def get_provider(self) -> LLMProvider:
        """Always returns something usable: the real model if loaded,
        otherwise the rule-based demo provider so the app keeps working.

        Loading is intentionally lazy (triggered here, on first real use)
        rather than eager at import time. This matters because the executor
        runs generated code in a `multiprocessing` subprocess using the
        'spawn' method (required for Windows support): spawn re-imports this
        module's parent script in the child process to reconstruct globals.
        If model loading happened at import time, every single analysis
        call would silently reload the entire multi-GB GGUF model in the
        throwaway child process. Lazy loading avoids that entirely, since
        the child process never calls get_provider().
        """

        if not self._load_attempted:
            self.ensure_loaded_from_config()

        if self._provider is not None and self._provider.is_ready():
            return self._provider

        return RuleBasedDemoProvider()

    def ensure_loaded_from_config(self):
        self._load_attempted = True
        cfg = load_config()
        if cfg["models"].get("selected"):
            self._load_selected(cfg)
