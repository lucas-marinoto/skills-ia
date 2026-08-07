"""Detect repeated action batches that indicate an agent is stuck."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from jarvis.toolbox.parser import Action


@dataclass
class StagnationTracker:
    threshold: int = 3
    _last: str | None = None
    _count: int = 0

    def observe(self, actions: list[Action]) -> bool:
        normalized = [
            {"name": a.name, "params": a.params}
            for a in actions
        ]
        raw = json.dumps(normalized, sort_keys=True, ensure_ascii=False, default=str)
        fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if fingerprint == self._last:
            self._count += 1
        else:
            self._last = fingerprint
            self._count = 1
        return self._count >= self.threshold

    def reset(self) -> None:
        self._last = None
        self._count = 0
