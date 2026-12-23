"""ModelManager: the single object the rest of the app talks to for
everything model-related (discovery, selection, loading, status).

See CODE_GUIDE.md -> "Model Runtime" for the full explanation of how this
fits together with models/runtime.py and models/scanner.py.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from core.config import load_config, resolve_path, save_config

from .metadata import guess_param_count, guess_quantization, read_gguf_metadata
from .runtime import LLMProvider, LocalGGUFProvider, ModelErrorCode, RuleBasedDemoProvider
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

    Accepts paths the user may have pasted with surrounding quotes (common
    on Windows, e.g. when copied from Explorer's address bar) - those are
    stripped before anything else is checked.
    """

    if not raw_path or not raw_path.strip():
        raise ModelValidationError("Enter a path to a .gguf model file.")

    cleaned = raw_path.strip().strip('"').strip("'").strip()

    if not cleaned:
        raise ModelValidationError("Enter a path to a .gguf model file.")

    path = resolve_path(cleaned)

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
        self._error_code: ModelErrorCode = ModelErrorCode.NONE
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
        identical validation and error handling.

        Important: this never silently downgrades to the demo engine. If
        the user explicitly asked to load a model and it fails, the
        failure is returned as-is (status != "loaded"), the error is kept
        on the manager for status() to report, and the app.py route
        returns ok: False so the UI shows a visible failure - it does not
        pretend the attempt succeeded just because ChatBI still works via
        the demo fallback underneath.
        """

        try:
            validated_path = validate_model_path(model_path)
        except ModelValidationError as e:
            log.warning("Model validation failed for '%s': %s", model_path, e)
            self._error_code = ModelErrorCode.FILE_INVALID
            return {"status": "error", "message": str(e), "error_code": ModelErrorCode.FILE_INVALID.value}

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
        self._error_code = ModelErrorCode.NONE
        self._load_attempted = True

        log.info("Model unloaded.")
        return {"status": "none_selected"}

    def _load_selected(self, cfg: dict) -> dict:
        path = cfg["models"].get("selected") or ""

        if not path:
            self._provider = None
            self._active_model_path = None
            self._error_code = ModelErrorCode.NONE
            return {"status": "none_selected"}

        try:
            validate_model_path(path)
        except ModelValidationError as e:
            # The configured model has become invalid since it was last
            # selected (e.g. the file was moved or deleted).
            log.warning("Previously selected model is no longer valid: %s", e)
            self._provider = None
            self._load_error = str(e)
            self._error_code = ModelErrorCode.FILE_INVALID
            return {"status": "error", "message": str(e), "error_code": ModelErrorCode.FILE_INVALID.value}

        try:
            self._provider = LocalGGUFProvider(
                model_path=path,
                n_ctx=cfg["models"]["context_length"],
                n_threads=cfg["models"]["n_threads"],
                n_gpu_layers=cfg["models"]["n_gpu_layers"],
            )
        except Exception as e:  # pragma: no cover - depends on local binary model
            self._provider = None
            self._load_error = f"The model could not be loaded: {e}"
            self._error_code = ModelErrorCode.LOAD_FAILED
            log.error("Model load raised an exception: %s", e)
            return {"status": "error", "message": self._load_error, "error_code": ModelErrorCode.LOAD_FAILED.value}

        if self._provider.is_ready():
            self._active_model_path = path
            self._error_code = ModelErrorCode.NONE
            log.info("Model loaded successfully: %s", path)
            return {"status": "loaded", "model": path}

        # Not ready: either llama-cpp-python is missing, or the runtime
        # rejected the file. Either way this is reported as a failure, not
        # quietly treated as "fine, we'll just use the demo engine" - see
        # the docstring above.
        self._load_error = getattr(self._provider, "_load_error", "The model failed to load.")
        self._error_code = self._provider.error_code() if hasattr(self._provider, "error_code") \
            else ModelErrorCode.LOAD_FAILED
        log.warning("Model load did not become ready: %s", self._load_error)
        self._provider = None
        return {
            "status": "error",
            "message": self._load_error,
            "error_code": self._error_code.value,
        }

    # -- status / metadata ------------------------------------------------

    def status(self) -> dict:
        """Returns one of four states, matched exactly to what the sidebar
        displays (see ui/static/js/app.js):

          not_loaded          - nothing has ever been selected
          ready               - a real model is loaded and answering questions
          runtime_unavailable - llama-cpp-python isn't installed
          load_failed         - a model was selected but failed to load
                                 for any other reason (bad file, incompatible
                                 format, etc.)

        `using_demo_fallback` is reported alongside every state (chat still
        works via the rule-based engine in every state except "ready") so
        the UI can show that plainly rather than implying a real model
        answered when it didn't.
        """

        cfg = load_config()
        selected = cfg["models"].get("selected", "")

        if not selected:
            return {"state": "not_loaded", "using_demo_fallback": True}

        if not self._load_attempted:
            self.ensure_loaded_from_config()

        if self._provider is not None and self._provider.is_ready():
            return {
                "state": "ready",
                "model": self._active_model_path,
                "using_demo_fallback": False,
            }

        state = "runtime_unavailable" if self._error_code == ModelErrorCode.RUNTIME_MISSING else "load_failed"

        return {
            "state": state,
            "reason": self._load_error or "The model is not loaded.",
            "error_code": self._error_code.value,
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

    # -- diagnostics -------------------------------------------------------

    def run_self_check(self) -> dict:
        """Backs the "Check local runtime" diagnostic (Model panel /
        Settings). Verifies, in order: the Python environment, whether
        llama-cpp-python imports, its version, whether a model path is
        configured and still valid, and whether that model can actually
        be initialized - each step stops at the first failure so the
        report tells you exactly which layer is the problem, rather than
        one opaque pass/fail.
        """

        report = {
            "python_version": sys.version.split()[0],
            "python_executable": sys.executable,
            "llama_cpp_installed": False,
            "llama_cpp_version": None,
            "model_path_configured": False,
            "model_path_valid": False,
            "model_initializes": False,
            "summary": "",
        }

        try:
            import llama_cpp
            report["llama_cpp_installed"] = True
            report["llama_cpp_version"] = getattr(llama_cpp, "__version__", "unknown")
        except ImportError:
            report["summary"] = "llama-cpp-python is not installed - only the demo engine is available."
            return report

        cfg = load_config()
        selected = cfg["models"].get("selected", "")

        if not selected:
            report["summary"] = "llama-cpp-python is installed, but no model path is configured yet."
            return report

        report["model_path_configured"] = True

        try:
            validate_model_path(selected)
            report["model_path_valid"] = True
        except ModelValidationError as e:
            report["summary"] = f"The configured model path is not valid: {e}"
            return report

        try:
            probe = LocalGGUFProvider(
                model_path=selected,
                n_ctx=cfg["models"]["context_length"],
                n_threads=cfg["models"]["n_threads"],
                n_gpu_layers=cfg["models"]["n_gpu_layers"],
            )
            report["model_initializes"] = probe.is_ready()
            if not report["model_initializes"]:
                report["summary"] = probe._load_error or "The model did not initialize."
                return report
        except Exception as e:  # pragma: no cover - depends on local binary model
            report["summary"] = f"The model failed to initialize: {e}"
            return report

        report["summary"] = "Everything checks out - local inference is ready."
        return report
