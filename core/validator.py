"""Validates LLM-generated pandas code before it is ever executed.

This is a defense-in-depth layer, not the only one: core/executor.py also
runs code in a restricted namespace with no builtins access to I/O and
enforces a hard timeout in a separate process. Catching obviously
dangerous code here, with a clear error message, is both safer and gives
much better user-facing feedback than letting the sandbox silently raise
a NameError.

Honesty note (see CODE_GUIDE.md -> "Security"): this reduces obviously
unsafe generated code. It is not a hardened security boundary against a
deliberately hostile actor who can influence the LLM's output directly.
"""
from __future__ import annotations

import ast


class ValidationError(ValueError):
    pass


# Anything that touches the filesystem, network, process, or interpreter
# internals is disallowed. This list is intentionally broad; the BI agent
# never needs any of these to answer a data question.
_BANNED_NAMES = {
    "os", "sys", "subprocess", "shutil", "socket", "requests", "urllib",
    "open", "eval", "exec", "compile", "__import__", "input", "globals",
    "locals", "vars", "getattr", "setattr", "delattr", "importlib",
    "ctypes", "pickle", "marshal", "pty", "signal", "multiprocessing",
    "threading",
}

_BANNED_ATTRS = {
    "to_csv", "to_excel", "to_pickle", "to_sql", "to_hdf", "to_feather",
    "to_parquet", "to_json", "to_clipboard", "__class__", "__globals__",
    "__subclasses__", "__bases__", "__mro__",
}

_MAX_CODE_CHARS = 4000


def validate_code(code: str, allowed_columns: list[str] | None = None,
                   max_chars: int = _MAX_CODE_CHARS) -> None:

    if not code or not code.strip():
        raise ValidationError("Generated code is empty.")

    if len(code) > max_chars:
        raise ValidationError(
            f"Generated code is {len(code)} characters, exceeding the limit of {max_chars}."
        )

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as e:
        raise ValidationError(f"Generated code is not valid Python: {e}") from e

    # Walk every node once, checking each against every rule. Order doesn't
    # matter here - the first violation found is reported and the function
    # returns immediately via the raised exception.
    for node in ast.walk(tree):

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValidationError("Generated code may not import modules.")

        if isinstance(node, ast.Name) and node.id in _BANNED_NAMES:
            raise ValidationError(f"Generated code references a disallowed name: '{node.id}'.")

        if isinstance(node, ast.Attribute) and node.attr in _BANNED_ATTRS:
            raise ValidationError(f"Generated code uses a disallowed operation: '.{node.attr}(...)'.")

        if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            raise ValidationError("Generated code may not access dunder attributes.")

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            raise ValidationError("Generated code may not define functions, lambdas, or classes.")

        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in _BANNED_NAMES:
                raise ValidationError(f"Generated code calls a disallowed function: '{fn.id}(...)'.")

    if allowed_columns is not None:
        _check_referenced_columns(tree, allowed_columns)


def _check_referenced_columns(tree: ast.AST, allowed_columns: list[str]) -> None:
    """Best-effort check: string literals used as df[...] / df['col'] keys
    should refer to real columns. This catches the most common LLM mistake
    (hallucinating a column name) with a friendly error instead of a raw
    KeyError from deep inside pandas."""

    allowed = set(allowed_columns)

    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript):
            key_node = node.slice
            # ast.Index wrapper was removed in 3.9+, slice is the value directly
            if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                col = key_node.value
                if col not in allowed:
                    raise ValidationError(
                        f"Generated code references column '{col}', which does not "
                        f"exist in the dataset. Available columns: {', '.join(sorted(allowed))}."
                    )
