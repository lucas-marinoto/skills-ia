"""Structured action results exchanged inside the Jarvis runtime.

Tool implementations may still return strings for backwards compatibility, but
``ActionCatalog`` normalizes every execution to :class:`ActionResult` before it
reaches the engine.  Completion policies must consume structured fields rather
than parse presentation text.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ActionResult:
    """Canonical result of a local action."""

    action: str
    success: bool
    output: str = ""
    exit_code: int | None = None
    error_code: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_model_dict(self, *, output_limit: int | None = None) -> dict[str, Any]:
        output = self.output
        truncated = False
        if output_limit is not None and len(output) > output_limit:
            output = output[:output_limit] + "\n[output truncated by Jarvis]"
            truncated = True
        payload: dict[str, Any] = {
            "name": self.action,
            "success": self.success,
            "output": output,
        }
        if self.exit_code is not None:
            payload["exit_code"] = self.exit_code
        if self.error_code:
            payload["error_code"] = self.error_code
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        if truncated:
            payload.setdefault("metadata", {})["output_truncated"] = True
        return payload

    def display_text(self) -> str:
        """Human-readable representation used by the terminal UI."""
        if self.action == "run_command" and self.exit_code is not None:
            command = str(self.metadata.get("command", "")).strip()
            status = "✓" if self.success else "✗"
            suffix = f"  $ {command}" if command else ""
            return f"{status} Exit {self.exit_code}{suffix}\n{self.output}".rstrip()
        prefix = "" if self.success else "Error: "
        if not self.output:
            return f"{prefix}{self.error_code or 'action failed'}".rstrip()
        if not self.success and not self.output.lstrip().lower().startswith("error"):
            return prefix + self.output
        return self.output

    # Small compatibility helpers for direct callers/tests while the codebase
    # migrates all individual actions to native structured returns.
    def __str__(self) -> str:
        return self.display_text()

    def startswith(self, prefix: str, *args) -> bool:  # type: ignore[no-untyped-def]
        return self.display_text().startswith(prefix, *args)

    def __contains__(self, item: str) -> bool:
        return item in self.display_text()


def normalize_result(action: str, value: object) -> ActionResult:
    """Convert a legacy tool return value into an ``ActionResult``."""
    if isinstance(value, ActionResult):
        if not value.action:
            value.action = action
        return value
    text = str(value)
    failed = text.lstrip().lower().startswith("error") or text.lstrip().startswith("✗")
    return ActionResult(action=action, success=not failed, output=text)
