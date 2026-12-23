"""Static checks over the frontend source - no emoji, buttons look like
buttons (have the expected classes), the chat composer exists, and no
leftover references to the removed custom file browser remain.

These are deliberately static (string/regex checks over the source files)
rather than a live-browser test, so they run anywhere without a display
or Playwright installed. Visual verification (actual rendering, contrast,
layout) was done separately with Playwright screenshots during
development - see CODE_GUIDE.md.
"""
import re
import unittest
from pathlib import Path


UI_DIR = Path(__file__).resolve().parent.parent / "ui"
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]"
)


def _read_all_ui_text() -> dict[str, str]:
    files = {}
    for path in UI_DIR.rglob("*"):
        if path.is_file() and path.suffix in (".html", ".css", ".js"):
            files[str(path)] = path.read_text(encoding="utf-8")
    return files


class TestNoEmoji(unittest.TestCase):

    def test_no_emoji_anywhere_in_ui_source(self):
        for path, text in _read_all_ui_text().items():
            matches = EMOJI_PATTERN.findall(text)
            self.assertEqual(matches, [], f"Emoji found in {path}: {matches}")


class TestButtonsHaveAffordance(unittest.TestCase):

    def setUp(self):
        self.html = (UI_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        self.css = (UI_DIR / "static" / "css" / "style.css").read_text(encoding="utf-8")

    def test_every_button_element_has_a_btn_class(self):
        # every <button ...> in the template should carry one of the btn
        # classes, or be an icon-btn - never bare/unstyled
        buttons = re.findall(r"<button\b[^>]*>", self.html)
        self.assertTrue(len(buttons) > 0)
        for tag in buttons:
            self.assertRegex(tag, r'class="[^"]*(btn|icon-btn|tab-btn)[^"]*"', f"Unstyled button: {tag}")

    def test_ghost_buttons_have_visible_border_and_background_at_rest(self):
        # item 20: controls must not resemble plain text at rest, not
        # only on hover
        match = re.search(r"\.btn-ghost\{([^}]*)\}", self.css)
        self.assertIsNotNone(match)
        rule_body = match.group(1)
        self.assertIn("background", rule_body)
        self.assertIn("border-color", rule_body)

    def test_disabled_states_are_styled(self):
        self.assertIn(".btn-primary:disabled", self.css)
        self.assertIn(".btn-ghost:disabled", self.css)


class TestChatComposerVisibility(unittest.TestCase):

    def setUp(self):
        self.html = (UI_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        self.css = (UI_DIR / "static" / "css" / "style.css").read_text(encoding="utf-8")

    def test_composer_elements_exist(self):
        self.assertIn('id="chat-input"', self.html)
        self.assertIn('id="btn-send"', self.html)
        self.assertIn('id="chat-form"', self.html)

    def test_composer_has_visible_border_and_min_height(self):
        match = re.search(r"\.chat-input-bar textarea\{([^}]*)\}", self.css)
        self.assertIsNotNone(match)
        rule_body = match.group(1)
        self.assertIn("border", rule_body)
        self.assertIn("min-height", rule_body)

    def test_composer_has_focus_state(self):
        self.assertIn(".chat-input-bar textarea:focus", self.css)


class TestSidebarWidth(unittest.TestCase):

    def test_sidebar_width_in_target_range(self):
        css = (UI_DIR / "static" / "css" / "style.css").read_text(encoding="utf-8")
        match = re.search(r"grid-template-columns:\s*(\d+)px", css)
        self.assertIsNotNone(match)
        width = int(match.group(1))
        self.assertGreaterEqual(width, 300)
        self.assertLessEqual(width, 320)

    def test_no_horizontal_overflow_guard_present(self):
        css = (UI_DIR / "static" / "css" / "style.css").read_text(encoding="utf-8")
        self.assertIn("overflow-x:hidden", css)


class TestNoStaleBrowserReferences(unittest.TestCase):

    def test_no_custom_browse_modal_left_behind(self):
        html = (UI_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        js = (UI_DIR / "static" / "js" / "app.js").read_text(encoding="utf-8")
        for stale in ("browse-modal", "btn-browse-model", "browseParentPath", "loadBrowsePath"):
            self.assertNotIn(stale, html)
            self.assertNotIn(stale, js)

    def test_choose_file_and_native_picker_present(self):
        html = (UI_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        js = (UI_DIR / "static" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("btn-choose-file", html)
        self.assertIn("pick_file", js)

    def test_no_decorative_brand_symbol(self):
        html = (UI_DIR / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("&#9670;", html)  # the old diamond glyph


if __name__ == "__main__":
    unittest.main()
