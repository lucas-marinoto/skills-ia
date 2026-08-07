"""Small local store for resumable StackSpot conversations."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


class SessionStore:
    """Persist only the StackSpot conversation ID outside the target repository."""

    def __init__(self, workspace: str, state_root: str | None = None) -> None:
        workspace_id = str(Path(workspace).resolve())
        digest = hashlib.sha256(workspace_id.encode("utf-8")).hexdigest()[:20]

        if state_root:
            root = Path(state_root)
        else:
            root = Path(
                os.getenv(
                    "JARVIS_STATE_DIR",
                    str(Path.home() / ".jarvis" / "state"),
                )
            )
        self._dir = root / "sessions"
        self._path = self._dir / f"{digest}.json"

    def load_conversation_id(self) -> str | None:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return None
        value = data.get("conversation_id") if isinstance(data, dict) else None
        return str(value) if value else None

    def save_conversation_id(self, conversation_id: str | None) -> None:
        if not conversation_id:
            return
        self._dir.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps({"conversation_id": conversation_id}, indent=2),
            encoding="utf-8",
        )

    def clear(self) -> None:
        try:
            self._path.unlink()
        except FileNotFoundError:
            pass
