"""Tracks recent question/answer turns per session so follow-up questions
like "now only for 2025" or "which one grew the most" have something to
resolve against. Deliberately small and BI-specific, not a general-purpose
chat memory system - see CODE_GUIDE.md -> "Conversation Memory" for an
example of how a follow-up question uses this.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass


_MAX_TURNS = 6


@dataclass
class Turn:
    question: str
    explanation: str
    columns_used: list[str]
    result_preview: str


class ConversationStore:

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, list[Turn]] = {}

    def add_turn(self, session_id: str, turn: Turn):

        with self._lock:
            turns = self._sessions.setdefault(session_id, [])
            turns.append(turn)
            if len(turns) > _MAX_TURNS:
                del turns[0]

    def get_turns(self, session_id: str) -> list[Turn]:
        return self._sessions.get(session_id, [])

    def clear(self, session_id: str):
        self._sessions.pop(session_id, None)

    def context_text(self, session_id: str) -> str:

        turns = self.get_turns(session_id)
        if not turns:
            return ""

        lines = []
        for t in turns[-3:]:
            lines.append(f"Q: {t.question}")
            lines.append(f"A: {t.explanation} (used columns: {', '.join(t.columns_used)})")

        return "\n".join(lines)
