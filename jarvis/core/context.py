"""Deterministic model-context compaction.

This module deliberately does *not* call an LLM to summarize context.  It keeps
full sanitized tool output local, sends bounded deterministic excerpts to the
model, and exposes ``result_id`` so missing detail can be fetched on demand.
That makes token usage predictable and avoids summary hallucinations.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jarvis.toolbox.result import ActionResult


@dataclass(frozen=True)
class ContextBudget:
    mode: str
    per_result_chars: int
    batch_chars: int
    metadata_chars: int
    preloaded_skill_chars: int
    skill_index_chars: int

    @classmethod
    def for_mode(cls, mode: str) -> "ContextBudget":
        normalized = str(mode or "balanced").strip().lower()
        if normalized == "lean":
            return cls("lean", 1_800, 7_000, 1_500, 8_000, 2_500)
        if normalized == "full":
            return cls("full", 14_000, 60_000, 8_000, 30_000, 12_000)
        return cls("balanced", 4_000, 12_000, 2_500, 12_000, 4_000)


@dataclass
class ContextStats:
    messages_sent: int = 0
    chars_sent: int = 0
    original_result_chars: int = 0
    model_result_chars: int = 0
    compacted_results: int = 0

    @property
    def chars_saved(self) -> int:
        return max(0, self.original_result_chars - self.model_result_chars)

    def as_dict(self) -> dict[str, int]:
        return {
            "messages_sent": self.messages_sent,
            "chars_sent": self.chars_sent,
            "original_result_chars": self.original_result_chars,
            "model_result_chars": self.model_result_chars,
            "compacted_results": self.compacted_results,
            "chars_saved": self.chars_saved,
        }


class ContextManager:
    """Apply one small, generic context policy to every tool/result type."""

    def __init__(self, mode: str = "balanced") -> None:
        self.budget = ContextBudget.for_mode(mode)
        self.stats = ContextStats()

    def record_outgoing(self, text: str) -> None:
        self.stats.messages_sent += 1
        self.stats.chars_sent += len(text)

    def result_payload(self, result: ActionResult, *, output_limit: int | None = None) -> dict[str, Any]:
        limit = output_limit or self.budget.per_result_chars
        original = result.output
        # read_result is an explicit request for omitted detail. Honor that bounded
        # request instead of immediately compacting the fetched chunk again.
        if result.action == "read_result":
            limit = max(limit, min(len(original), 12_000))
        compacted, was_compacted = compact_text(original, limit=limit, success=result.success)
        self.stats.original_result_chars += len(original)
        self.stats.model_result_chars += len(compacted)
        if was_compacted:
            self.stats.compacted_results += 1

        metadata = _compact_metadata(result.metadata, self.budget.metadata_chars)
        if not was_compacted:
            # Keep run-local result IDs out of ordinary small messages; they only
            # matter when the model needs a way to recover omitted detail.
            metadata.pop("result_id", None)
        if was_compacted:
            metadata["output_compacted"] = True
            metadata["original_output_chars"] = len(original)
            metadata["original_output_lines"] = _line_count(original)
            metadata["model_output_chars"] = len(compacted)
            if result.metadata.get("result_id"):
                metadata["detail_hint"] = (
                    f"Use read_result(result_id='{result.metadata['result_id']}') only if omitted detail is needed."
                )

        payload: dict[str, Any] = {
            "name": result.action,
            "success": result.success,
            "output": compacted,
        }
        if result.exit_code is not None:
            payload["exit_code"] = result.exit_code
        if result.error_code:
            payload["error_code"] = result.error_code
        if metadata:
            payload["metadata"] = metadata
        return payload

    def compact_preloaded(self, result: ActionResult) -> str:
        text, compacted = compact_text(
            result.output,
            limit=self.budget.preloaded_skill_chars,
            success=result.success,
        )
        self.stats.original_result_chars += len(result.output)
        self.stats.model_result_chars += len(text)
        if compacted:
            self.stats.compacted_results += 1
        if compacted and result.metadata.get("result_id"):
            text += (
                "\n\n[Jarvis compacted this preloaded skill/profile for context efficiency. "
                f"If a missing section is required, call read_result with result_id="
                f"'{result.metadata['result_id']}'.]"
            )
        return text


def compact_text(text: str, *, limit: int, success: bool = True) -> tuple[str, bool]:
    """Return a deterministic head/tail excerpt when ``text`` exceeds ``limit``.

    Successful outputs favor the beginning (useful for listings/searches). Failed
    outputs favor the tail (where compilers/test runners commonly put diagnostics).
    No semantic rewriting is performed.
    """
    if limit <= 0 or len(text) <= limit:
        return text, False

    min_marker_room = 180
    usable = max(200, limit - min_marker_room)
    head_ratio = 0.65 if success else 0.30
    head_chars = max(100, int(usable * head_ratio))
    tail_chars = max(100, usable - head_chars)

    head = _trim_to_line_boundary(text[:head_chars], from_start=True)
    tail = _trim_to_line_boundary(text[-tail_chars:], from_start=False)
    omitted = max(0, len(text) - len(head) - len(tail))
    omitted_lines = max(0, _line_count(text) - _line_count(head) - _line_count(tail))
    marker = (
        f"\n...[Jarvis compacted {omitted:,} chars / ~{omitted_lines:,} lines; "
        "full sanitized output is available by result_id]...\n"
    )
    return (head.rstrip() + marker + tail.lstrip())[:limit], True


def _trim_to_line_boundary(text: str, *, from_start: bool) -> str:
    if "\n" not in text:
        return text
    if from_start:
        idx = text.rfind("\n")
        return text[: idx + 1] if idx >= max(0, len(text) // 2) else text
    idx = text.find("\n")
    return text[idx + 1 :] if 0 <= idx <= len(text) // 2 else text


def _line_count(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def _compact_metadata(value: Any, char_budget: int) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    result = _bounded_value(value, depth=0)
    if not isinstance(result, dict):
        return {}
    # Deterministic last-resort bound. Metadata is supporting context; exact long
    # output remains in ResultStore and can be fetched through read_result.
    rendered = repr(result)
    if len(rendered) <= char_budget:
        return result

    priority = (
        "result_id", "path", "command", "cwd", "sha256", "previous_sha256",
        "changed_files", "checks", "recommended_action", "next_offset",
        "total_chars", "source_result_id", "source_action",
    )
    compact: dict[str, Any] = {}
    for key in priority:
        if key in result:
            compact[key] = result[key]
            if len(repr(compact)) >= char_budget:
                break
    compact["metadata_compacted"] = True
    return compact


def _bounded_value(value: Any, *, depth: int) -> Any:
    if depth >= 4:
        return "<nested metadata omitted>"
    if isinstance(value, str):
        if len(value) <= 500:
            return value
        return value[:350] + f"...[{len(value) - 500} chars omitted]..." + value[-150:]
    if isinstance(value, list):
        items = [_bounded_value(v, depth=depth + 1) for v in value[:20]]
        if len(value) > 20:
            items.append(f"<{len(value) - 20} additional items omitted>")
        return items
    if isinstance(value, dict):
        items = list(value.items())
        result = {str(k): _bounded_value(v, depth=depth + 1) for k, v in items[:40]}
        if len(items) > 40:
            result["_omitted_keys"] = len(items) - 40
        return result
    return value
