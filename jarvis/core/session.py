"""
core/session.py — Turn-by-turn session record.

Tracks what happened during the current run for display purposes and for
deciding when to emit the next task pin reminder.

StackSpot manages the authoritative conversational context server-side via
conversation_id, so this local record is lightweight — it is not replicated
into every API call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Speaker(str, Enum):
    USER = "user"
    MODEL = "model"
    RESULT = "result"   # action output injected back as the next user turn


@dataclass
class Turn:
    """One exchange in the session."""
    speaker: Speaker
    text: str
    action_name: Optional[str] = None  # set when speaker == RESULT


@dataclass
class TurnLog:
    """
    Lightweight local record of the session.

    Used to:
    - Track statistics (turns taken, actions executed).
    - Decide when to include the task pin in the next message.
    - Display a session summary at the end.
    """
    turns: list[Turn] = field(default_factory=list)
    model_turns: int = 0
    actions_taken: int = 0

    def record_user(self, text: str) -> None:
        self.turns.append(Turn(speaker=Speaker.USER, text=text))

    def record_model(self, text: str) -> None:
        self.turns.append(Turn(speaker=Speaker.MODEL, text=text))
        self.model_turns += 1

    def record_result(self, action_name: str, output: str) -> None:
        self.turns.append(Turn(speaker=Speaker.RESULT, text=output, action_name=action_name))
        self.actions_taken += 1

    def time_for_pin(self, interval: int) -> bool:
        """Return True when it is time to prepend a task pin to the next message."""
        return self.model_turns > 0 and self.model_turns % interval == 0

    def stats(self) -> dict:
        return {
            "model_turns": self.model_turns,
            "actions_taken": self.actions_taken,
            "total_turns": len(self.turns),
        }
