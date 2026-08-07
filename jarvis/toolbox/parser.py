"""
toolbox/parser.py — Action block parser.

Extracts structured action requests from raw LLM text output.

Jarvis uses a simple JSON-inside-tag protocol for action requests:

    <action>
    {"name": "read_file", "path": "src/main.py"}
    </action>

The tag name <action> is intentionally short. JSON inside it gives
flexibility for any combination of parameters without positional parsing.

A secondary XML-attribute format is also supported as a fallback for cases
where the model produces a more compact one-liner:

    <action name="list_dir" path="src/"/>

If neither format is found in the text, the parser returns an empty list —
which signals to the engine that the model has finished the task.
"""

from __future__ import annotations

import json
import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class Action:
    """A single parsed action request from the model."""
    name: str
    params: dict = field(default_factory=dict)

    def get(self, key: str, default=None):
        return self.params.get(key, default)

    def __repr__(self) -> str:
        return f"Action(name={self.name!r}, params={self.params})"


# ── Primary format: <action>{JSON}</action> ───────────────────────────────────

_TAG_BODY_RE = re.compile(
    r"<action>\s*(.*?)\s*</action>",
    re.DOTALL | re.IGNORECASE,
)


def _parse_tagged_json(text: str) -> list[Action]:
    """Parse all <action>{...}</action> blocks from text."""
    results: list[Action] = []

    for m in _TAG_BODY_RE.finditer(text):
        raw = m.group(1).strip()
        data = _try_parse_json(raw)
        if data is None:
            logger.debug("Could not parse action JSON body: %.200s", raw)
            continue
        if not isinstance(data, dict):
            continue
        name = data.pop("name", None) or data.pop("tool", None) or data.pop("action", None)
        if not name:
            logger.debug("Action block missing 'name' field: %s", data)
            continue
        results.append(Action(name=str(name), params=data))

    return results


def _try_parse_json(raw: str) -> Optional[dict]:
    """Attempt to parse JSON, with a light-touch newline-escape fallback."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    try:
        return json.loads(raw.replace("\n", "\\n"))
    except json.JSONDecodeError:
        return None


# ── Secondary format: <action name="..." key="value" /> ───────────────────────

_INLINE_TAG_RE = re.compile(
    r"<action\s+([^>]+?)(?:/?>)",
    re.IGNORECASE,
)

_ATTR_PAIR_RE = re.compile(
    r"""(\w+)\s*=\s*(?:"([^"\\]*(?:\\.[^"\\]*)*)"|'([^'\\]*(?:\\.[^'\\]*)*)')""",
    re.DOTALL,
)

_HTML_ENTITIES = {
    "&quot;": '"', "&amp;": "&", "&lt;": "<",
    "&gt;": ">", "&apos;": "'", "&#10;": "\n", "&#9;": "\t",
}


def _parse_inline_tags(text: str) -> list[Action]:
    """Parse compact <action name="x" key="val"/> attribute-style blocks."""
    results: list[Action] = []

    for tag_m in _INLINE_TAG_RE.finditer(text):
        attrs: dict[str, str] = {}
        for attr_m in _ATTR_PAIR_RE.finditer(tag_m.group(1)):
            key = attr_m.group(1).lower()
            val = attr_m.group(2) if attr_m.group(2) is not None else attr_m.group(3)
            # Decode HTML entities that LLMs sometimes produce inside attributes
            for entity, char in _HTML_ENTITIES.items():
                val = val.replace(entity, char)
            attrs[key] = val

        name = attrs.pop("name", None)
        if not name:
            continue

        params = _parse_args_string(attrs.pop("args", ""))
        params.update(attrs)
        results.append(Action(name=name, params=params))

    return results


def _parse_args_string(args: str) -> dict:
    """
    Convert a shell-style '--flag value' string to a dict.

    Examples:
        "--path src/foo.py"         → {"path": "src/foo.py"}
        "--path src/ --depth 2"     → {"path": "src/", "depth": "2"}
    """
    if not args.strip():
        return {}

    result: dict = {}
    tokens: list[str] = []
    buf = ""
    in_quote: Optional[str] = None

    for ch in args:
        if in_quote:
            buf += ch if ch != in_quote else ""
            if ch == in_quote:
                in_quote = None
        elif ch in ('"', "'"):
            in_quote = ch
        elif ch == " " and buf:
            tokens.append(buf)
            buf = ""
        else:
            buf += ch
    if buf:
        tokens.append(buf)

    positional_keys = ["path", "pattern", "query", "command"]
    positional_i = 0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("--"):
            key = tok[2:]
            if i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                result[key] = tokens[i + 1]
                i += 2
            else:
                result[key] = "true"
                i += 1
        elif tok.startswith("-") and len(tok) > 1:
            key = tok[1:]
            if i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                result[key] = tokens[i + 1]
                i += 2
            else:
                result[key] = "true"
                i += 1
        else:
            if positional_i < len(positional_keys):
                result[positional_keys[positional_i]] = tok
                positional_i += 1
            i += 1

    return result


# ── Public API ────────────────────────────────────────────────────────────────

def extract_actions(text: str) -> list[Action]:
    """
    Parse all action requests embedded in LLM output text.

    Tries JSON-body format first; falls back to inline attribute format.
    Returns an empty list when the model produced no action blocks —
    the engine interprets this as task completion.
    """
    actions = _parse_tagged_json(text)
    if not actions:
        actions = _parse_inline_tags(text)
    if actions:
        logger.debug("Extracted %d action(s): %s", len(actions), [a.name for a in actions])
    return actions


def has_actions(text: str) -> bool:
    """Quick check — does the text contain at least one action request?"""
    return bool(extract_actions(text))


def remove_action_blocks(text: str) -> str:
    """Return text with all action blocks stripped out (keeps prose / reasoning)."""
    text = _TAG_BODY_RE.sub("", text)
    text = _INLINE_TAG_RE.sub("", text)
    return text.strip()
