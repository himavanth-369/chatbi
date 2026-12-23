"""Native OS file-selection dialog for picking a GGUF model file.

Why this exists: a browser's native <input type="file"> does not expose a
selected file's full filesystem path to JavaScript (by design, for
unrelated web-security reasons), and ChatBI's backend needs that real path
to hand to llama.cpp - it does not upload the (potentially multi-gigabyte)
model file over HTTP. Because ChatBI's Flask server runs on the same local
machine as the browser viewing it, we can pop a real native OS dialog
directly from the server process instead of building a custom in-browser
file explorer that only ever imitates one.

This is best-effort: it requires tkinter (bundled with most desktop Python
installations, though not guaranteed - some minimal Linux installs omit
it) and a display to draw on. Both failure modes are caught here and
turned into a plain message. The manual path text field remains the
primary, always-available way to select a model either way - see
CODE_GUIDE.md -> "Model Path UX".
"""
from __future__ import annotations


class PickerUnavailableError(RuntimeError):
    """Raised with a message that is already safe to show to a user."""


def pick_gguf_file() -> str | None:
    """Opens a native "open file" dialog filtered to .gguf files.

    Returns the chosen path, or None if the user cancelled - that is not
    an error, just an empty result. Raises PickerUnavailableError if no
    native dialog can be shown on this machine at all.
    """

    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as e:
        raise PickerUnavailableError(
            "A native file picker isn't available in this Python installation. "
            "Use the path field instead."
        ) from e

    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)

        chosen = filedialog.askopenfilename(
            title="Select a GGUF model file",
            filetypes=[("GGUF model files", "*.gguf"), ("All files", "*.*")],
        )

        root.destroy()

    except Exception as e:
        # Covers a missing display (headless/remote sessions), a broken
        # Tk installation, or anything else - all treated the same way:
        # the picker just isn't usable here, fall back to manual entry.
        raise PickerUnavailableError(
            f"Could not open the file picker on this machine: {e}"
        ) from e

    return chosen or None
