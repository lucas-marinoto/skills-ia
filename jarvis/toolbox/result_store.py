"""Bounded in-memory storage for full sanitized action results.

Jarvis sends compact action results to the remote model by default.  The full
sanitized output stays local and can be fetched on demand through the generic
``read_result`` action.  This keeps normal turns small without losing the
ability to inspect a long test/build/search output when it is actually needed.
"""
from __future__ import annotations

import secrets
from collections import OrderedDict
from dataclasses import dataclass

from jarvis.toolbox.result import ActionResult

DEFAULT_READ_CHARS = 8_000
MAX_READ_CHARS = 20_000


@dataclass(frozen=True)
class StoredResult:
    result_id: str
    action: str
    success: bool
    output: str
    exit_code: int | None
    error_code: str | None
    metadata: dict


class ResultStore:
    """Small per-run LRU-ish store of sanitized tool outputs."""

    def __init__(
        self, max_items: int = 200, *, run_id: str | None = None, max_total_chars: int = 4_000_000
    ) -> None:
        self._max_items = max(20, int(max_items))
        self._max_total_chars = max(100_000, int(max_total_chars))
        self._total_chars = 0
        self._counter = 0
        self._run_id = (run_id or secrets.token_hex(2)).lower()
        self._items: OrderedDict[str, StoredResult] = OrderedDict()

    def add(self, result: ActionResult) -> str:
        existing = str(result.metadata.get("result_id") or "").strip()
        if existing and existing in self._items:
            return existing

        self._counter += 1
        result_id = f"r-{self._run_id}-{self._counter:04d}"
        stored = StoredResult(
            result_id=result_id,
            action=result.action,
            success=result.success,
            output=result.output,
            exit_code=result.exit_code,
            error_code=result.error_code,
            metadata=dict(result.metadata),
        )
        self._items[result_id] = stored
        self._total_chars += len(stored.output)
        result.metadata["result_id"] = result_id
        self._items.move_to_end(result_id)
        while len(self._items) > self._max_items or self._total_chars > self._max_total_chars:
            _old_id, old = self._items.popitem(last=False)
            self._total_chars = max(0, self._total_chars - len(old.output))
        return result_id

    def read(self, result_id: str, *, offset: int = 0, max_chars: int = DEFAULT_READ_CHARS) -> ActionResult:
        item = self._items.get(str(result_id).strip())
        if item is None:
            return ActionResult(
                "read_result",
                False,
                f"unknown or expired result_id '{result_id}'",
                error_code="result_not_found",
            )

        try:
            start = max(0, int(offset))
        except (TypeError, ValueError):
            start = 0
        try:
            limit = min(MAX_READ_CHARS, max(500, int(max_chars)))
        except (TypeError, ValueError):
            limit = DEFAULT_READ_CHARS

        total = len(item.output)
        start = min(start, total)
        end = min(total, start + limit)
        chunk = item.output[start:end]
        next_offset = end if end < total else None
        header = f"[{item.result_id} · {item.action} · chars {start}-{end} of {total}]"
        return ActionResult(
            "read_result",
            True,
            f"{header}\n{chunk}",
            metadata={
                "source_result_id": item.result_id,
                "source_action": item.action,
                "source_success": item.success,
                "offset": start,
                "end_offset": end,
                "total_chars": total,
                "next_offset": next_offset,
            },
        )

    def __len__(self) -> int:
        return len(self._items)
