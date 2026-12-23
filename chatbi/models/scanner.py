"""Scans configured directories for compatible (.gguf) local models.

See CODE_GUIDE.md -> "Model Runtime" for how this fits together with
models/manager.py (which decides what's selected) and models/metadata.py
(which this module uses to read each file's GGUF header).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .metadata import guess_param_count, guess_quantization, read_gguf_metadata


@dataclass
class ModelInfo:
    name: str
    filename: str
    path: str
    size_bytes: int
    quantization: str | None = None
    parameter_count: str | None = None
    context_length: int | None = None
    architecture: str | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "filename": self.filename,
            "path": self.path,
            "size_gb": round(self.size_bytes / (1024 ** 3), 2),
            "quantization": self.quantization,
            "parameter_count": self.parameter_count,
            "context_length": self.context_length,
            "architecture": self.architecture,
        }


def scan_for_models(search_paths: list[str], resolve_fn) -> list[ModelInfo]:
    """Recursively scan the given directories for *.gguf files.

    `resolve_fn` expands ~ / env vars / relative paths (injected so this
    module has no dependency on the config module, keeping it testable).
    """

    found: dict[str, ModelInfo] = {}

    for raw in search_paths:
        base = resolve_fn(raw)

        if not base.exists() or not base.is_dir():
            continue

        for gguf_path in base.rglob("*.gguf"):
            try:
                stat = gguf_path.stat()
            except OSError:
                continue

            meta = read_gguf_metadata(gguf_path)
            info = ModelInfo(
                name=meta.get("name") or gguf_path.stem,
                filename=gguf_path.name,
                path=str(gguf_path),
                size_bytes=stat.st_size,
                quantization=guess_quantization(gguf_path.name),
                parameter_count=guess_param_count(gguf_path.name),
                context_length=meta.get("context_length"),
                architecture=meta.get("architecture"),
            )
            found[info.path] = info

    return sorted(found.values(), key=lambda m: m.name.lower())
