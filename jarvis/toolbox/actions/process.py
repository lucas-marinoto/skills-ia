"""Shared subprocess guardrails for local Jarvis actions.

This module contains execution primitives only. It does not decide permissions
or task completion; those remain at the catalog/engine and completion-policy
boundaries.
"""
from __future__ import annotations

import os

OUTPUT_CHAR_LIMIT = 20_000
DEFAULT_TIMEOUT_S = 60
MAX_TIMEOUT_S = 600


def truncate_output(text: str) -> tuple[str, bool]:
    if len(text) <= OUTPUT_CHAR_LIMIT:
        return text, False
    return text[:OUTPUT_CHAR_LIMIT] + "\n[output truncated]", True


def sanitized_env() -> dict[str, str]:
    """Return child-process environment without Jarvis/StackSpot credentials."""
    env = dict(os.environ)
    for key in (
        "CLIENT_KEY", "STACKSPOT_CLIENT_KEY", "STACKSPOT_CLIENT_SECRET",
        "STACKSPOT_AGENT_ID", "STACKSPOT_REALM",
    ):
        env.pop(key, None)
    return env


def bounded_timeout(value: int, *, default: int = DEFAULT_TIMEOUT_S) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return min(max(1, parsed), MAX_TIMEOUT_S)
