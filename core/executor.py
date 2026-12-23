"""Executes validated pandas code against the real dataset.

Two layers of protection beyond validation (see core/validator.py):

  1. A restricted namespace: only `df`, `pd`, and `np` are available. No
     builtins that touch the filesystem/network/process are exposed.
  2. A hard wall-clock timeout enforced via a separate process, so a
     pathological (e.g. accidental infinite-loop) piece of generated code
     can actually be killed rather than just "given up on" from a thread.

Honesty note (see CODE_GUIDE.md -> "Security"): this is defense in depth
against obviously unsafe generated code, not a hardened security sandbox.
It should not be treated as a boundary against a deliberately hostile actor
with the ability to influence the LLM's output directly.
"""
from __future__ import annotations

import logging
import multiprocessing as mp
import traceback

import numpy as np
import pandas as pd


log = logging.getLogger("chatbi.executor")


class ExecutionError(RuntimeError):
    """Raised with a message that is already safe to show to a user.

    The full Python traceback (useful for debugging, not for a chat
    message) is logged server-side via `log.warning` at the point this is
    raised, and is never included in the exception message itself.
    """


# A tight allow-list of builtins. No open/eval/exec/import/getattr/etc.
_SAFE_BUILTINS = {
    "len": len, "range": range, "min": min, "max": max, "sum": sum,
    "sorted": sorted, "list": list, "dict": dict, "set": set, "tuple": tuple,
    "str": str, "int": int, "float": float, "bool": bool, "round": round,
    "abs": abs, "enumerate": enumerate, "zip": zip, "reversed": reversed,
    "True": True, "False": False, "None": None,
}


def _worker(code: str, df: pd.DataFrame, queue: mp.Queue):

    namespace = {"df": df, "pd": pd, "np": np, "__builtins__": _SAFE_BUILTINS}

    try:
        exec(code, namespace)  # nosec - code has already passed validate_code()

    except Exception as e:
        queue.put(("error", {
            "message": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(limit=4),
        }))
        return

    result = namespace.get("result")

    if result is None:
        queue.put(("error", {
            "message": "The generated analysis did not produce a result.",
            "traceback": None,
        }))
        return

    queue.put(("ok", result))


def run_analysis_code(code: str, df: pd.DataFrame, timeout_seconds: int = 8):
    """Runs `code` against `df` in a subprocess, enforcing timeout_seconds.

    Returns the value assigned to `result` inside the generated code
    (typically a pandas Series, DataFrame, or scalar). Raises
    ExecutionError with a plain-language message on any failure; the
    technical detail (Python exception type/message, truncated traceback)
    is logged server-side rather than surfaced to the caller.
    """

    ctx = mp.get_context("spawn")
    queue: mp.Queue = ctx.Queue()
    proc = ctx.Process(target=_worker, args=(code, df, queue))
    proc.start()
    proc.join(timeout=timeout_seconds)

    if proc.is_alive():
        proc.terminate()
        proc.join(1)
        log.warning("Analysis exceeded %ss timeout and was terminated.", timeout_seconds)
        raise ExecutionError(
            f"The analysis took longer than {timeout_seconds}s to run and was stopped."
        )

    if queue.empty():
        log.warning("Analysis subprocess exited without producing a result (exit code %s).", proc.exitcode)
        raise ExecutionError("The analysis process exited unexpectedly before producing a result.")

    status, payload = queue.get()

    if status == "error":
        if payload.get("traceback"):
            log.warning("Generated code raised an exception:\n%s", payload["traceback"])
        raise ExecutionError(
            "The generated analysis failed to run. This usually means the question "
            "needed a column, value, or operation that doesn't fit this dataset."
        )

    return payload
