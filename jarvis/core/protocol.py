"""Model-response protocol for Jarvis.

Jarvis uses an explicit JSON envelope instead of inferring intent from prose.
The protocol has three states:

- ``continue``: execute one or more local actions.
- ``needs_input``: pause the autonomous loop and ask the user a focused question.
- ``done``: request completion; the local CompletionGate still decides whether
  the task has enough fresh evidence to actually finish.

Legacy ``<action>{JSON}</action>`` blocks are still accepted for compatibility.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal

from jarvis.toolbox.parser import Action, extract_actions

DecisionStatus = Literal["continue", "needs_input", "done"]


class ProtocolError(ValueError):
    """Raised when a model response does not follow the Jarvis protocol."""


@dataclass
class ModelDecision:
    status: DecisionStatus
    message: str = ""
    actions: list[Action] = field(default_factory=list)
    question: str = ""
    choices: list[str] = field(default_factory=list)


_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def parse_model_response(text: str) -> ModelDecision:
    """Parse a model response into an explicit decision.

    Preferred continue format::

        {"status":"continue","message":"...","actions":[
          {"name":"read_file","args":{"path":"README.md"}}
        ]}

    When a material ambiguity cannot be resolved safely from local evidence, the
    model may ask the user::

        {"status":"needs_input","message":"...","question":"Which file?",
         "choices":["task-dev.json","task-prod.json"],"actions":[]}

    Completion must be explicit with ``status=done``. Plain prose is never
    interpreted as proof of completion.
    """
    raw = text.strip()
    if not raw:
        raise ProtocolError("empty model response")

    fence = _CODE_FENCE_RE.match(raw)
    if fence:
        raw = fence.group(1).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        legacy = extract_actions(text)
        if legacy:
            return ModelDecision(status="continue", actions=legacy)
        raise ProtocolError(
            "response is not valid Jarvis JSON and contains no valid <action> block"
        )

    if not isinstance(data, dict):
        raise ProtocolError("top-level response must be a JSON object")

    if any(key in data for key in ("name", "tool", "action")) and "status" not in data:
        return ModelDecision(status="continue", actions=[_action_from_dict(data)])

    status_raw = str(data.get("status", "")).strip().lower()
    aliases = {
        "finish": "done",
        "finished": "done",
        "complete": "done",
        "completed": "done",
        "ask": "needs_input",
        "question": "needs_input",
        "input_required": "needs_input",
    }
    status_raw = aliases.get(status_raw, status_raw)
    if status_raw not in {"continue", "needs_input", "done"}:
        raise ProtocolError("'status' must be 'continue', 'needs_input', or 'done'")

    message = str(data.get("message") or data.get("summary") or "").strip()
    actions_raw = data.get("actions", [])
    if actions_raw is None:
        actions_raw = []
    if not isinstance(actions_raw, list):
        raise ProtocolError("'actions' must be an array")
    actions = [_action_from_dict(item) for item in actions_raw]

    question = str(data.get("question") or "").strip()
    choices_raw = data.get("choices", [])
    if choices_raw is None:
        choices_raw = []
    if not isinstance(choices_raw, list) or not all(isinstance(item, str) for item in choices_raw):
        raise ProtocolError("'choices' must be an array of strings")
    choices = [item.strip() for item in choices_raw if item.strip()]

    if status_raw == "continue":
        if not actions:
            raise ProtocolError("status 'continue' requires at least one action")
        if question or choices:
            raise ProtocolError("status 'continue' must not include question/choices")
    elif status_raw == "needs_input":
        if actions:
            raise ProtocolError("status 'needs_input' must not include actions")
        if not question:
            raise ProtocolError("status 'needs_input' requires a non-empty 'question'")
    elif status_raw == "done":
        if actions:
            raise ProtocolError("status 'done' must not include actions")
        if question or choices:
            raise ProtocolError("status 'done' must not include question/choices")

    return ModelDecision(
        status=status_raw,  # type: ignore[arg-type]
        message=message,
        actions=actions,
        question=question,
        choices=choices,
    )


def _action_from_dict(data: object) -> Action:
    if not isinstance(data, dict):
        raise ProtocolError("every action must be a JSON object")

    item = dict(data)
    name = item.pop("name", None) or item.pop("tool", None) or item.pop("action", None)
    if not name:
        raise ProtocolError("action is missing 'name'")

    args = item.pop("args", None)
    if args is None:
        params = item
    else:
        if not isinstance(args, dict):
            raise ProtocolError(f"action '{name}' has non-object 'args'")
        params = dict(args)
        params.update(item)

    return Action(name=str(name), params=params)


def protocol_repair_message(error: str) -> str:
    """Instruction injected when the model emits malformed output."""
    return json.dumps(
        {
            "type": "protocol_error",
            "error": error,
            "instruction": (
                "Return exactly one JSON object. Use status='continue' with one or more actions; "
                "status='needs_input' with question, optional choices and no actions; or "
                "status='done' with no actions. Do not use markdown fences or prose outside JSON."
            ),
        },
        ensure_ascii=False,
    )
