"""Minimal JSONL audit trail for Jarvis security/reliability events.

The audit intentionally does not store file contents, model prompts/responses or
full command output.  It records metadata useful for debugging and governance.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jarvis.security.redaction import redact_text
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


def _default_root() -> Path:
    override = os.getenv("JARVIS_STATE_DIR")
    return Path(override).expanduser() if override else Path.home() / ".jarvis"


def _workspace_key(workspace: str | Path) -> str:
    return hashlib.sha256(str(Path(workspace).resolve()).encode("utf-8")).hexdigest()[:16]


def _safe_params(action: Action) -> dict[str, Any]:
    hidden = {"content", "old_str", "new_str"}
    params: dict[str, Any] = {}
    for key, value in action.params.items():
        if key in hidden:
            params[key] = f"<omitted:{len(str(value))} chars>"
        elif isinstance(value, str):
            params[key] = redact_text(value)
        else:
            params[key] = value
    return params


class AuditLog:
    def __init__(self, workspace: str | Path, enabled: bool = True, root: str | Path | None = None) -> None:
        self.enabled = enabled
        base = Path(root).expanduser() if root else _default_root() / "audit"
        self.path = base / f"{_workspace_key(workspace)}.jsonl"
        self._workspace = str(Path(workspace).resolve())

    def event(self, event_type: str, **data: Any) -> None:
        if not self.enabled:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event_type,
            "workspace": self._workspace,
            **data,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    def action_requested(self, action: Action) -> None:
        self.event("action_requested", action=action.name, params=_safe_params(action))

    def action_result(self, action: Action, result: ActionResult, elapsed: float) -> None:
        self.event(
            "action_result",
            action=action.name,
            success=result.success,
            exit_code=result.exit_code,
            error_code=result.error_code,
            elapsed_seconds=round(elapsed, 4),
            output_chars=len(result.output),
        )
