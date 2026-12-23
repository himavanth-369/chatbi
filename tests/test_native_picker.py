"""Tests for core/native_picker.py.

This environment has no tkinter and no display, which is exactly one of
the two failure modes the module is designed to degrade gracefully from -
so these tests exercise the real fallback path, not a mocked stand-in.
"""
import unittest
from unittest import mock

from core.native_picker import PickerUnavailableError, pick_gguf_file


class TestNativePicker(unittest.TestCase):

    def test_unavailable_picker_raises_plain_message_not_traceback(self):
        with self.assertRaises(PickerUnavailableError) as ctx:
            pick_gguf_file()
        message = str(ctx.exception)
        self.assertNotIn("Traceback", message)

    def test_generic_failure_during_dialog_is_wrapped(self):
        fake_tkinter = mock.MagicMock()
        fake_tkinter.Tk.side_effect = RuntimeError("no display")
        fake_filedialog = mock.MagicMock()
        fake_tkinter.filedialog = fake_filedialog

        with mock.patch.dict(
            "sys.modules", {"tkinter": fake_tkinter, "tkinter.filedialog": fake_filedialog}
        ):
            with self.assertRaises(PickerUnavailableError):
                pick_gguf_file()

    def test_cancelled_dialog_returns_none_not_error(self):
        fake_tkinter = mock.MagicMock()
        fake_root = mock.MagicMock()
        fake_tkinter.Tk.return_value = fake_root
        fake_filedialog = mock.MagicMock()
        fake_filedialog.askopenfilename.return_value = ""
        fake_tkinter.filedialog = fake_filedialog

        with mock.patch.dict(
            "sys.modules", {"tkinter": fake_tkinter, "tkinter.filedialog": fake_filedialog}
        ):
            result = pick_gguf_file()
            self.assertIsNone(result)

    def test_chosen_path_is_returned(self):
        fake_tkinter = mock.MagicMock()
        fake_root = mock.MagicMock()
        fake_tkinter.Tk.return_value = fake_root
        fake_filedialog = mock.MagicMock()
        fake_filedialog.askopenfilename.return_value = "/models/model.gguf"
        fake_tkinter.filedialog = fake_filedialog

        with mock.patch.dict(
            "sys.modules", {"tkinter": fake_tkinter, "tkinter.filedialog": fake_filedialog}
        ):
            result = pick_gguf_file()
            self.assertEqual(result, "/models/model.gguf")


if __name__ == "__main__":
    unittest.main()
