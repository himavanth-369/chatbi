"""Tests for core/native_picker.py.

tkinter is always faked or blocked here, so the tests never open a real
dialog and behave the same on every OS.
"""
import unittest
from unittest import mock

from core.native_picker import PickerUnavailableError, pick_gguf_file


class TestNativePicker(unittest.TestCase):

    def test_unavailable_picker_raises_plain_message_not_traceback(self):
        # A None entry in sys.modules makes the import fail, so no real
        # dialog can open (and block) on machines that do have a display.
        with mock.patch.dict("sys.modules", {"tkinter": None}):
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
