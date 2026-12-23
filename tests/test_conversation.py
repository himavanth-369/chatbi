"""Tests for core/conversation.py."""
import unittest

from core.conversation import ConversationStore, Turn


class TestConversationStore(unittest.TestCase):

    def test_empty_context_for_new_session(self):
        store = ConversationStore()
        self.assertEqual(store.context_text("session-1"), "")

    def test_turn_appears_in_context(self):
        store = ConversationStore()
        store.add_turn("session-1", Turn(
            question="Show revenue by region.",
            explanation="Grouped revenue by region.",
            columns_used=["Region", "Revenue"],
            result_preview="North: 100",
        ))
        context = store.context_text("session-1")
        self.assertIn("Show revenue by region.", context)
        self.assertIn("Region", context)

    def test_clear_removes_history(self):
        store = ConversationStore()
        store.add_turn("session-1", Turn("Q", "E", ["Revenue"], "R"))
        store.clear("session-1")
        self.assertEqual(store.context_text("session-1"), "")

    def test_only_keeps_last_n_turns(self):
        store = ConversationStore()
        for i in range(10):
            store.add_turn("session-1", Turn(f"Q{i}", f"E{i}", ["Revenue"], "R"))
        self.assertLessEqual(len(store.get_turns("session-1")), 6)

    def test_sessions_are_isolated(self):
        store = ConversationStore()
        store.add_turn("session-1", Turn("Q1", "E1", ["Revenue"], "R"))
        self.assertEqual(store.context_text("session-2"), "")


if __name__ == "__main__":
    unittest.main()
