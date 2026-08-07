"""Deterministic completion gate backed by structured execution evidence."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from jarvis.core.policies import EvidenceView, PolicyRegistry, terraform_subcommand
from jarvis.core.project import ProjectProfile
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult, normalize_result


@dataclass
class CommandEvidence:
    command: str
    exit_code: int | None
    success: bool
    output: str
    sequence: int
    cwd: str = "."

    def view(self) -> EvidenceView:
        return EvidenceView(
            command=self.command,
            exit_code=self.exit_code,
            success=self.success,
            sequence=self.sequence,
            cwd=self.cwd,
        )


@dataclass
class ExecutionState:
    """Mutable facts observed during one agent run.

    ``change_sequence`` is intentionally tracked per file.  A successful test
    from turn 2 cannot prove correctness if Jarvis edits the relevant code again
    on turn 5; policies only accept command evidence newer than the latest
    matching change.
    """

    changed_files: set[str] = field(default_factory=set)
    commands: list[CommandEvidence] = field(default_factory=list)
    change_sequence: dict[str, int] = field(default_factory=dict)
    sequence: int = 0

    def record(self, action: Action, result: ActionResult | str) -> None:
        result = normalize_result(action.name, result)
        self.sequence += 1
        changed_paths: set[str] = set()
        if action.name in {"write_file", "edit_file"} and result.success:
            path = str(action.params.get("path", "")).strip()
            if path:
                changed_paths.add(path)
        raw_changed = result.metadata.get("changed_files", [])
        if isinstance(raw_changed, list):
            changed_paths.update(str(path).strip() for path in raw_changed if str(path).strip())
        for path in changed_paths:
            self.changed_files.add(path)
            self.change_sequence[path] = self.sequence

        if action.name == "run_command":
            command = str(result.metadata.get("command") or action.params.get("command") or action.params.get("cmd") or "").strip()
            cwd = str(result.metadata.get("cwd") or action.params.get("cwd") or ".")
            success = result.success or (
                result.exit_code == 2
                and terraform_subcommand(command) == "plan"
                and "-detailed-exitcode" in command
            )
            self.commands.append(CommandEvidence(command, result.exit_code, success, result.output, self.sequence, cwd))

        if action.name == "terraform_check":
            path = str(result.metadata.get("path") or action.params.get("path") or ".")
            checks = result.metadata.get("checks", [])
            if isinstance(checks, list):
                for check in checks:
                    if not isinstance(check, dict):
                        continue
                    self.commands.append(CommandEvidence(
                        command=str(check.get("command", "")),
                        exit_code=check.get("exit_code") if isinstance(check.get("exit_code"), int) else None,
                        success=bool(check.get("success")),
                        output=str(check.get("output", "")),
                        sequence=self.sequence,
                        cwd=path,
                    ))

    def latest_change_sequence(self, predicate: Callable[[str], bool]) -> int:
        return max((self.change_sequence.get(path, 0) for path in self.changed_files if predicate(path)), default=0)


@dataclass
class GateResult:
    accepted: bool
    missing: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    required_commands: list[str] = field(default_factory=list)

    def feedback(self) -> str:
        lines = ["COMPLETION REJECTED: required evidence is missing or stale."]
        if self.missing:
            lines.append("Missing successful checks after the latest relevant change:")
            lines.extend(f"- {item}" for item in self.missing)
        if self.required_commands:
            lines.append("Suggested commands/tools:")
            lines.extend(f"- {item}" for item in self.required_commands)
        if self.failures:
            lines.append("Recent failed checks:")
            lines.extend(f"- {item}" for item in self.failures)
        lines.append("Continue working, correct/run the checks, then request status='done' again.")
        return "\n".join(lines)


class CompletionGate:
    """Evaluate reusable validation policies for the detected project."""

    def __init__(self, workspace: str | Path | None = None, registry: PolicyRegistry | None = None) -> None:
        self._workspace = Path(workspace or ".").resolve()
        self._registry = registry or PolicyRegistry()

    @property
    def project_profile(self) -> ProjectProfile:
        return ProjectProfile.detect(self._workspace)

    def evaluate(self, state: ExecutionState) -> GateResult:
        # Re-detect on every completion request because an agent may create the
        # project markers (package.json, go.mod, Terraform files) during the run.
        profile = self.project_profile
        requirements = self._registry.requirements(state, profile)
        missing: list[str] = []
        hints: list[str] = []

        for req in requirements:
            latest_change = (
                state.latest_change_sequence(req.freshness)
                if req.freshness is not None
                else _latest_change_for_policy(state, req.policy)
            )
            passed = any(e.sequence >= latest_change and req.matcher(e.view()) for e in state.commands)
            if not passed:
                missing.append(req.name)
                if req.command_hint not in hints:
                    hints.append(req.command_hint)

        failures: list[str] = []
        for evidence in reversed(state.commands):
            if evidence.success:
                continue
            failures.append(f"{evidence.command} (exit {evidence.exit_code})")
            if len(failures) >= 3:
                break

        return GateResult(
            accepted=not missing,
            missing=missing,
            failures=failures,
            required_commands=hints,
        )


def _latest_change_for_policy(state: ExecutionState, policy: str) -> int:
    if policy == "terraform":
        return state.latest_change_sequence(lambda p: Path(p).suffix == ".tf")
    if policy == "python":
        return state.latest_change_sequence(lambda p: Path(p).suffix == ".py")
    if policy == "go":
        return state.latest_change_sequence(lambda p: Path(p).suffix == ".go")
    if policy == "node":
        return state.latest_change_sequence(lambda p: Path(p).suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"})
    if policy == "java":
        return state.latest_change_sequence(lambda p: Path(p).suffix == ".java")
    return max(state.change_sequence.values(), default=0)
