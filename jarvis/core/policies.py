"""Extensible completion/verification policy registry.

Policies answer one question: after Jarvis changed a particular type of project,
which *real command evidence* must exist after the most recent relevant change
before completion may be accepted?
"""
from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from jarvis.core.project import ProjectProfile, nearest_marker_root, node_scripts, package_manager, relative_cwd


@dataclass(frozen=True)
class EvidenceView:
    command: str
    exit_code: int | None
    success: bool
    sequence: int
    cwd: str = "."


@dataclass(frozen=True)
class CheckRequirement:
    policy: str
    name: str
    command_hint: str
    matcher: Callable[[EvidenceView], bool]
    freshness: Callable[[str], bool] | None = None


class PolicyState(Protocol):
    changed_files: set[str]

    def latest_change_sequence(self, predicate: Callable[[str], bool]) -> int: ...


class CompletionPolicy(Protocol):
    name: str

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]: ...


def _tokens(command: str) -> list[str]:
    if any(token in command for token in ("&&", "||", ";", "|", "`", "$(", "\n")):
        return []
    try:
        return shlex.split(command.strip(), comments=True)
    except ValueError:
        return []


def _direct_program(command: str, program: str) -> tuple[list[str], int] | None:
    tokens = _tokens(command)
    if not tokens:
        return None
    i = 0
    if tokens[0] == "sudo":
        i += 1
    if i < len(tokens) and tokens[i] == "env":
        i += 1
        while i < len(tokens) and "=" in tokens[i] and not tokens[i].startswith("-"):
            i += 1
    if i >= len(tokens) or Path(tokens[i]).name != program:
        return None
    return tokens, i


def terraform_subcommand(command: str) -> str | None:
    parsed = _direct_program(command, "terraform")
    if not parsed:
        return None
    tokens, i = parsed
    i += 1
    while i < len(tokens) and tokens[i].startswith("-"):
        i += 1
    return tokens[i].lower() if i < len(tokens) else None


def _command_contains(command: str, sequences: tuple[tuple[str, ...], ...]) -> bool:
    tokens = _tokens(command)
    lowered = [Path(t).name.lower() if idx == 0 else t.lower() for idx, t in enumerate(tokens)]
    for seq in sequences:
        seq_l = [s.lower() for s in seq]
        for i in range(0, len(lowered) - len(seq_l) + 1):
            if lowered[i:i + len(seq_l)] == seq_l:
                return True
    return False


class TerraformPolicy:
    name = "terraform"

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        tf_files = [Path(p) for p in state.changed_files if Path(p).suffix == ".tf"]
        if not tf_files:
            return []
        directories = sorted({str(p.parent) if str(p.parent) not in {"", "."} else "." for p in tf_files})
        reqs: list[CheckRequirement] = []
        for directory in directories:
            label = "" if directory == "." else f" [{directory}]"
            reqs.extend([
                CheckRequirement(self.name, f"terraform fmt{label}", f"terraform_check path={directory} (fmt)", lambda e, d=directory: terraform_subcommand(e.command) == "fmt" and _terraform_dir_matches(e, d) and e.success, lambda p, d=directory: _tf_file_in_dir(p, d)) ,
                CheckRequirement(self.name, f"terraform init{label}", f"terraform_check path={directory} (init)", lambda e, d=directory: terraform_subcommand(e.command) == "init" and _terraform_dir_matches(e, d) and e.success, lambda p, d=directory: _tf_file_in_dir(p, d)) ,
                CheckRequirement(self.name, f"terraform validate{label}", f"terraform_check path={directory} (validate)", lambda e, d=directory: terraform_subcommand(e.command) == "validate" and _terraform_dir_matches(e, d) and e.success, lambda p, d=directory: _tf_file_in_dir(p, d)) ,
                CheckRequirement(self.name, f"terraform plan{label}", f"terraform_check path={directory} (plan)", lambda e, d=directory: terraform_subcommand(e.command) == "plan" and _terraform_dir_matches(e, d) and e.success, lambda p, d=directory: _tf_file_in_dir(p, d)) ,
            ])
        return reqs


def _tf_file_in_dir(path: str, directory: str) -> bool:
    p = Path(path)
    parent = str(p.parent) if str(p.parent) not in {"", "."} else "."
    return p.suffix == ".tf" and parent == directory


def _terraform_dir_matches(evidence: EvidenceView, expected: str) -> bool:
    expected_norm = str(Path(expected)) if expected != "." else "."
    cwd_norm = str(Path(evidence.cwd or "."))
    if cwd_norm == expected_norm:
        return True
    # Also recognize Terraform's global -chdir=DIR option when users choose
    # run_command instead of the dedicated terraform_check tool.
    try:
        tokens = shlex.split(evidence.command)
    except ValueError:
        return False
    for token in tokens:
        if token.startswith("-chdir="):
            return str(Path(token.split("=", 1)[1])) == expected_norm
    return expected_norm == "." and not any(t.startswith("-chdir=") for t in tokens)


class PythonPolicy:
    name = "python"

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        py_files = [p for p in state.changed_files if Path(p).suffix == ".py"]
        if not py_files:
            return []
        roots: set[Path] = set()
        markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")
        for changed in py_files:
            roots.add(nearest_marker_root(profile.root, changed, markers) or profile.root)

        reqs: list[CheckRequirement] = []
        for root in sorted(roots):
            cwd = relative_cwd(profile.root, root)
            label = "" if cwd == "." else f" [{cwd}]"
            fresh = lambda p, r=root: _file_belongs_to_project(profile.root, p, r, markers, ".py")
            reqs.append(CheckRequirement(
                self.name, f"python compile{label}", "python -m compileall -q .",
                lambda e, d=cwd: _cwd_matches(e, d) and _command_contains(e.command, (("python", "-m", "compileall"), ("python3", "-m", "compileall"))) and e.success,
                fresh,
            ))
            has_tests = (root / "tests").exists() or (root / "pytest.ini").exists()
            if has_tests:
                reqs.append(CheckRequirement(
                    self.name, f"python tests{label}", "python -m unittest discover -s tests -v  (or pytest)",
                    lambda e, d=cwd: _cwd_matches(e, d) and _command_contains(e.command, (
                        ("pytest",), ("python", "-m", "pytest"), ("python3", "-m", "pytest"),
                        ("python", "-m", "unittest"), ("python3", "-m", "unittest"),
                    )) and e.success,
                    fresh,
                ))
        return reqs


class GoPolicy:
    name = "go"

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        go_files = [p for p in state.changed_files if Path(p).suffix == ".go"]
        roots = {r for p in go_files if (r := nearest_marker_root(profile.root, p, ("go.mod",))) is not None}
        reqs: list[CheckRequirement] = []
        for root in sorted(roots):
            cwd = relative_cwd(profile.root, root)
            label = "" if cwd == "." else f" [{cwd}]"
            fresh = lambda p, r=root: _file_belongs_to_project(profile.root, p, r, ("go.mod",), ".go")
            reqs.extend([
                CheckRequirement(self.name, f"go vet{label}", "go vet ./...", lambda e, d=cwd: _cwd_matches(e, d) and _command_contains(e.command, (("go", "vet"),)) and e.success, fresh),
                CheckRequirement(self.name, f"go test{label}", "go test ./...", lambda e, d=cwd: _cwd_matches(e, d) and _command_contains(e.command, (("go", "test"),)) and e.success, fresh),
            ])
        return reqs


class NodePolicy:
    name = "node"
    _suffixes = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        files = [p for p in state.changed_files if Path(p).suffix.lower() in self._suffixes]
        roots = {r for p in files if (r := nearest_marker_root(profile.root, p, ("package.json",))) is not None}
        reqs: list[CheckRequirement] = []
        for root in sorted(roots):
            cwd = relative_cwd(profile.root, root)
            label = "" if cwd == "." else f" [{cwd}]"
            pm = package_manager(root)
            scripts = node_scripts(root)
            fresh = lambda p, r=root: _file_belongs_to_project(profile.root, p, r, ("package.json",), self._suffixes)
            for script in ("lint", "test", "build"):
                if script not in scripts:
                    continue
                hint = f"{pm} run {script}" if not (pm == "npm" and script == "test") else "npm test"
                reqs.append(CheckRequirement(
                    self.name, f"node {script}{label}", hint,
                    lambda e, s=script, p=pm, d=cwd: _cwd_matches(e, d) and _matches_node_script(e.command, p, s) and e.success,
                    fresh,
                ))
        return reqs


def _matches_node_script(command: str, pm: str, script: str) -> bool:
    tokens = _tokens(command)
    if not tokens or Path(tokens[0]).name != pm:
        return False
    lower = [t.lower() for t in tokens[1:]]
    return lower[:2] == ["run", script] or (script == "test" and lower[:1] == ["test"])


class JavaPolicy:
    name = "java"

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        java_files = [p for p in state.changed_files if Path(p).suffix == ".java"]
        reqs: list[CheckRequirement] = []
        markers = ("gradlew", "build.gradle", "build.gradle.kts", "pom.xml", "mvnw")
        roots = {r for p in java_files if (r := nearest_marker_root(profile.root, p, markers)) is not None}
        for root in sorted(roots):
            cwd = relative_cwd(profile.root, root)
            label = "" if cwd == "." else f" [{cwd}]"
            fresh = lambda p, r=root: _file_belongs_to_project(profile.root, p, r, markers, ".java")
            if any((root / marker).exists() for marker in ("gradlew", "build.gradle", "build.gradle.kts")):
                reqs.append(CheckRequirement(
                    self.name, f"gradle tests/check{label}", "./gradlew check  (or test/build)",
                    lambda e, d=cwd: _cwd_matches(e, d) and _matches_gradle(e.command) and e.success, fresh,
                ))
            elif any((root / marker).exists() for marker in ("mvnw", "pom.xml")):
                reqs.append(CheckRequirement(
                    self.name, f"maven tests/verify{label}", "./mvnw verify  (or mvn verify)",
                    lambda e, d=cwd: _cwd_matches(e, d) and _matches_maven(e.command) and e.success, fresh,
                ))
        return reqs


def _matches_gradle(command: str) -> bool:
    tokens = _tokens(command)
    if not tokens:
        return False
    exe = Path(tokens[0]).name.lower()
    return exe in {"gradle", "gradlew"} and any(t.lower() in {"test", "check", "build"} for t in tokens[1:])


def _matches_maven(command: str) -> bool:
    tokens = _tokens(command)
    if not tokens:
        return False
    exe = Path(tokens[0]).name.lower()
    return exe in {"mvn", "mvnw"} and any(t.lower() in {"test", "verify", "package"} for t in tokens[1:])


def _cwd_matches(evidence: EvidenceView, expected: str) -> bool:
    return str(Path(evidence.cwd or ".")) == str(Path(expected or "."))


def _file_belongs_to_project(workspace: Path, changed_path: str, project_root: Path, markers, suffixes) -> bool:  # type: ignore[no-untyped-def]
    p = Path(changed_path)
    allowed = {suffixes} if isinstance(suffixes, str) else set(suffixes)
    if p.suffix.lower() not in {str(s).lower() for s in allowed}:
        return False
    nearest = nearest_marker_root(workspace, changed_path, markers)
    if nearest is None:
        return project_root.resolve() == workspace.resolve()
    return nearest.resolve() == project_root.resolve()


class PolicyRegistry:
    def __init__(self, policies: list[CompletionPolicy] | None = None) -> None:
        self._policies = policies or [TerraformPolicy(), PythonPolicy(), GoPolicy(), NodePolicy(), JavaPolicy()]

    def requirements(self, state: PolicyState, profile: ProjectProfile) -> list[CheckRequirement]:
        reqs: list[CheckRequirement] = []
        for policy in self._policies:
            reqs.extend(policy.requirements(state, profile))
        return reqs

    def names(self) -> list[str]:
        return [p.name for p in self._policies]
