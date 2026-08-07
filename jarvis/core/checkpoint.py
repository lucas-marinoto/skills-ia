"""Safe per-run change journal for optional rollback.

This deliberately avoids ``git reset --hard``. Jarvis snapshots only files that
known local actions may mutate and restores only files that the action actually
changed. Restores are guarded by content hashes so concurrent manual edits are
not silently overwritten.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class FileSnapshot:
    path: Path
    existed: bool
    original: bytes = b""
    last_jarvis_hash: str | None = None


@dataclass
class RollbackReport:
    restored: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


class ChangeJournal:
    """Capture local source mutations before execution and optionally restore them.

    The Engine remains technology-agnostic. Mutation knowledge lives here at the
    local action boundary: normal file actions snapshot one path, Terraform
    formatting snapshots candidate ``.tf`` files, and ``terraform_check`` tracks
    only the source-adjacent lockfile that ``terraform init`` may create/update.
    Transient ``.terraform/`` cache directories are intentionally not journaled.
    """

    def __init__(self, workspace: str | Path) -> None:
        self.root = Path(workspace).resolve()
        self._snapshots: dict[str, FileSnapshot] = {}
        self._pending_new: dict[int, set[str]] = {}

    def before(self, action: Action) -> None:
        candidates = self._candidate_paths(action)
        if not candidates:
            return
        newly_captured: set[str] = set()
        for path in candidates:
            rel = self._relative(path)
            if rel is None or rel in self._snapshots:
                continue
            self._capture(rel, path)
            newly_captured.add(rel)
        if newly_captured:
            self._pending_new[id(action)] = newly_captured

    def after(self, action: Action, result: ActionResult) -> None:
        pending_new = self._pending_new.pop(id(action), set())
        if not result.success:
            # A failed action may still have mutated files (for example a
            # formatter that partially wrote before failing). Respect explicit
            # structured changed_files when provided; otherwise discard unused
            # speculative snapshots.
            changed = self._reported_changed_files(action, result)
            self._discard_unmodified_pending(pending_new, changed)
            self._mark_changed(changed)
            return

        changed = self._reported_changed_files(action, result)
        self._discard_unmodified_pending(pending_new, changed)
        self._mark_changed(changed)

    def _candidate_paths(self, action: Action) -> list[Path]:
        if action.name in {"write_file", "edit_file"}:
            raw = str(action.params.get("path", "")).strip()
            path = self._resolve(raw) if raw else None
            return [path] if path is not None else []

        if action.name == "terraform_format":
            root = self._resolve(str(action.params.get("path", ".")))
            if root is None or not root.exists() or not root.is_dir():
                return []
            recursive = action.params.get("recursive", False)
            if isinstance(recursive, str):
                recursive = recursive.strip().lower() in {"1", "true", "yes", "on"}
            iterator = root.rglob("*.tf") if recursive else root.glob("*.tf")
            return sorted(p.resolve() for p in iterator if p.is_file() and self._relative(p.resolve()) is not None)

        if action.name == "terraform_check":
            root = self._resolve(str(action.params.get("path", ".")))
            if root is None:
                return []
            return [root / ".terraform.lock.hcl"]

        return []

    def _reported_changed_files(self, action: Action, result: ActionResult) -> set[str]:
        changed: set[str] = set()
        raw_changed = result.metadata.get("changed_files", [])
        if isinstance(raw_changed, list):
            for item in raw_changed:
                path = self._resolve(str(item))
                rel = self._relative(path) if path is not None else None
                if rel is not None:
                    changed.add(rel)

        if action.name in {"write_file", "edit_file"} and result.success:
            raw = str(action.params.get("path", "")).strip()
            path = self._resolve(raw) if raw else None
            rel = self._relative(path) if path is not None else None
            if rel is not None:
                changed.add(rel)
        return changed

    def _mark_changed(self, changed: set[str]) -> None:
        for rel in changed:
            snap = self._snapshots.get(rel)
            if snap is None:
                path = self._resolve(rel)
                if path is None:
                    continue
                # This can occur if a specialized tool created a known source
                # file that did not exist in the pre-scan. It is still safe to
                # track as newly created for rollback.
                snap = FileSnapshot(path=path, existed=False)
                self._snapshots[rel] = snap
            if snap.path.exists() and snap.path.is_file():
                snap.last_jarvis_hash = _digest(snap.path.read_bytes())
            else:
                snap.last_jarvis_hash = None

    def _discard_unmodified_pending(self, pending: set[str], changed: set[str]) -> None:
        for rel in pending - changed:
            self._snapshots.pop(rel, None)

    def _capture(self, rel: str, path: Path) -> None:
        if path.exists() and path.is_file():
            self._snapshots[rel] = FileSnapshot(path=path, existed=True, original=path.read_bytes())
        else:
            self._snapshots[rel] = FileSnapshot(path=path, existed=False)

    def _resolve(self, raw: str) -> Path | None:
        if not raw:
            return None
        candidate = Path(raw)
        path = candidate.resolve() if candidate.is_absolute() else (self.root / candidate).resolve()
        return path if self._relative(path) is not None else None

    def _relative(self, path: Path | None) -> str | None:
        if path is None:
            return None
        try:
            rel = path.resolve().relative_to(self.root)
        except ValueError:
            return None
        text = str(rel)
        return text if text not in {"", "."} else "."

    @property
    def touched_files(self) -> list[str]:
        return sorted(self._snapshots)

    def rollback(self) -> RollbackReport:
        report = RollbackReport()
        for rel, snap in self._snapshots.items():
            current_hash: str | None = None
            if snap.path.exists() and snap.path.is_file():
                current_hash = _digest(snap.path.read_bytes())
            if snap.last_jarvis_hash is not None and current_hash != snap.last_jarvis_hash:
                report.skipped.append(f"{rel} (changed outside Jarvis after its last write)")
                continue
            if snap.existed:
                snap.path.parent.mkdir(parents=True, exist_ok=True)
                snap.path.write_bytes(snap.original)
                report.restored.append(rel)
            elif snap.path.exists():
                snap.path.unlink()
                report.removed.append(rel)
        return report
