"""Lightweight GGUF header parser.

We only need a handful of metadata fields (context length, parameter count,
quantization) to show useful info in the Model Manager UI. Loading the whole
file with llama.cpp just to read metadata would be wasteful, so we parse the
GGUF binary header directly instead.

GGUF layout (little-endian):
    magic            : 4 bytes  ("GGUF")
    version          : uint32
    tensor_count     : uint64
    metadata_kv_count: uint64
    metadata kv pairs...

This parser is intentionally defensive: any failure just means we fall back
to filename-based heuristics, we never raise out of `read_gguf_metadata`.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

_GGUF_MAGIC = b"GGUF"

# GGUF metadata value type ids
_T_UINT8, _T_INT8, _T_UINT16, _T_INT16, _T_UINT32, _T_INT32 = 0, 1, 2, 3, 4, 5
_T_FLOAT32, _T_BOOL, _T_STRING, _T_ARRAY, _T_UINT64, _T_INT64, _T_FLOAT64 = 6, 7, 8, 9, 10, 11, 12

_SCALAR_FMT = {
    _T_UINT8: ("B", 1), _T_INT8: ("b", 1),
    _T_UINT16: ("H", 2), _T_INT16: ("h", 2),
    _T_UINT32: ("I", 4), _T_INT32: ("i", 4),
    _T_FLOAT32: ("f", 4), _T_UINT64: ("Q", 8),
    _T_INT64: ("q", 8), _T_FLOAT64: ("d", 8),
}


class _Reader:
    def __init__(self, f):
        self.f = f

    def u32(self):
        return struct.unpack("<I", self.f.read(4))[0]

    def u64(self):
        return struct.unpack("<Q", self.f.read(8))[0]

    def string(self):
        length = self.u64()
        return self.f.read(length).decode("utf-8", errors="replace")

    def value(self, vtype: int):
        if vtype == _T_BOOL:
            return struct.unpack("<B", self.f.read(1))[0] != 0
        if vtype == _T_STRING:
            return self.string()
        if vtype == _T_ARRAY:
            item_type = self.u32()
            count = self.u64()
            # We don't need array contents for our purposes; skip them but
            # still need to advance the cursor correctly.
            items = []
            for _ in range(min(count, 1024)):  # cap to avoid pathological files
                items.append(self.value(item_type))
            if count > 1024:
                # can't safely skip unknown-size remainder for variable types;
                # bail out by raising, caller will fall back to heuristics.
                raise ValueError("array too large to parse safely")
            return items
        if vtype in _SCALAR_FMT:
            fmt, size = _SCALAR_FMT[vtype]
            return struct.unpack("<" + fmt, self.f.read(size))[0]
        raise ValueError(f"unknown GGUF value type {vtype}")


def read_gguf_metadata(path: Path, max_keys: int = 200) -> dict:
    """Best-effort read of a GGUF file's metadata header.

    Returns a dict that may include: context_length, parameter_count,
    quantization, architecture, name. Missing fields are simply absent.
    """

    out: dict = {}

    try:
        with open(path, "rb") as fh:
            r = _Reader(fh)

            magic = fh.read(4)
            if magic != _GGUF_MAGIC:
                return out

            version = r.u32()
            out["gguf_version"] = version

            tensor_count = r.u64()
            kv_count = r.u64()

            for _ in range(min(kv_count, max_keys)):
                key = r.string()
                vtype = r.u32()
                val = r.value(vtype)

                if key.endswith("context_length"):
                    out["context_length"] = val
                elif key == "general.architecture":
                    out["architecture"] = val
                elif key == "general.name":
                    out["name"] = val
                elif key.endswith("quantization_version"):
                    out.setdefault("quantization_version", val)

            out["tensor_count"] = tensor_count

    except Exception:
        # Any parse error -> return whatever partial info we gathered.
        pass

    return out


def guess_param_count(filename: str) -> str | None:
    """Heuristic parameter-count guess from a model filename, e.g. '7b', '1.1b'."""

    m = re.search(r"(\d+(?:\.\d+)?)\s*[bB](?![a-zA-Z])", filename)
    if m:
        return f"{m.group(1)}B"

    return None


def guess_quantization(filename: str) -> str | None:

    m = re.search(r"(Q\d[_A-Z0-9]*)", filename, re.IGNORECASE)
    if m:
        return m.group(1).upper()

    return None
