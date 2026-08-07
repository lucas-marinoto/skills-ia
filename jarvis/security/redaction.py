"""Best-effort secret redaction before local output leaves the machine.

Redaction is intentionally conservative: known runtime credential values and
credential-shaped tokens are removed, while short placeholders used in source
code/config examples remain visible so the model can still reason about them.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterable

_REDACTED = "[REDACTED]"
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    re.S,
)
_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+\-/]{12,}=*")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(client_secret|client_key|api[_-]?key|access[_-]?token|refresh[_-]?token|password)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
_PLACEHOLDERS = {
    "placeholder", "example", "changeme", "change-me", "your_key_here",
    "your_secret_here", "xxx", "xxxx", "<secret>", "${secret}",
}


def configured_secret_values(extra: Iterable[str] = ()) -> list[str]:
    names = {
        "CLIENT_KEY", "STACKSPOT_CLIENT_KEY", "STACKSPOT_CLIENT_SECRET",
        "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "GITHUB_TOKEN", "GH_TOKEN",
    }
    values = [os.getenv(name, "") for name in names]
    values.extend(extra)
    return sorted({v for v in values if len(v) >= 6}, key=len, reverse=True)


def _assignment_replacement(match: re.Match[str]) -> str:
    raw = match.group(3).strip("\"'")
    if len(raw) < 10 or raw.lower() in _PLACEHOLDERS or raw.startswith("${"):
        return match.group(0)
    return f"{match.group(1)}{match.group(2)}{_REDACTED}"


def redact_text(text: str, extra_secrets: Iterable[str] = ()) -> str:
    redacted = text
    for value in configured_secret_values(extra_secrets):
        redacted = redacted.replace(value, _REDACTED)
    redacted = _PRIVATE_KEY_RE.sub(_REDACTED, redacted)
    redacted = _AWS_KEY_RE.sub(_REDACTED, redacted)
    redacted = _BEARER_RE.sub("Bearer " + _REDACTED, redacted)
    redacted = _ASSIGNMENT_RE.sub(_assignment_replacement, redacted)
    return redacted
