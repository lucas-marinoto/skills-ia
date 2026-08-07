"""Specialized Terraform actions with structured mutation/evidence reporting."""
from __future__ import annotations

import hashlib
import shlex
import subprocess
from pathlib import Path
from typing import Optional

from jarvis.toolbox.actions.filesystem import _safe_resolve
from jarvis.toolbox.actions.process import bounded_timeout, sanitized_env, truncate_output
from jarvis.toolbox.result import ActionResult


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _terraform_files(root: Path, recursive: bool) -> list[Path]:
    iterator = root.rglob("*.tf") if recursive else root.glob("*.tf")
    return sorted(p for p in iterator if p.is_file())


def _relative_to_workspace(path: Path, workspace: Optional[str]) -> str:
    root = Path(workspace or ".").resolve()
    try:
        rel = path.resolve().relative_to(root)
    except ValueError:
        return str(path)
    text = str(rel)
    return text if text not in {"", "."} else "."


def terraform_format(
    path: str = ".",
    workspace: Optional[str] = None,
    recursive: bool = False,
    timeout: int = 120,
    **_,
) -> ActionResult:
    """Format Terraform source through a bounded, journal-friendly action.

    The action can only execute ``terraform fmt`` inside the workspace. It
    reports the exact ``.tf`` files whose content hash changed so freshness and
    rollback can reason about the mutation structurally.
    """
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return ActionResult("terraform_format", False, err, error_code="invalid_path")
    if not resolved.exists() or not resolved.is_dir():
        return ActionResult("terraform_format", False, f"Terraform path not found: {path}", error_code="invalid_path")

    if isinstance(recursive, str):
        recursive = recursive.strip().lower() in {"1", "true", "yes", "on"}

    candidates = _terraform_files(resolved, recursive)
    before = {p: _sha256_file(p) for p in candidates}
    argv = ["terraform", "fmt"]
    if recursive:
        argv.append("-recursive")
    safe_timeout = bounded_timeout(timeout, default=120)

    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=safe_timeout,
            cwd=str(resolved),
            env=sanitized_env(),
        )
    except FileNotFoundError:
        return ActionResult(
            "terraform_format", False, "terraform executable was not found in PATH",
            error_code="missing_executable", metadata={"path": path, "changed_files": []},
        )
    except subprocess.TimeoutExpired:
        return ActionResult(
            "terraform_format", False, f"terraform fmt timed out after {safe_timeout}s",
            error_code="timeout", metadata={"path": path, "changed_files": []},
        )

    output = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    output, truncated = truncate_output(output or "(no files required formatting)")
    changed: list[str] = []
    for file_path in _terraform_files(resolved, recursive):
        previous = before.get(file_path)
        current = _sha256_file(file_path)
        if previous is None or previous != current:
            changed.append(_relative_to_workspace(file_path, workspace))

    return ActionResult(
        "terraform_format",
        proc.returncode == 0,
        output=output,
        exit_code=proc.returncode,
        metadata={
            "command": shlex.join(argv),
            "path": path,
            "cwd": _relative_to_workspace(resolved, workspace),
            "recursive": recursive,
            "changed_files": changed,
            "output_truncated": truncated,
        },
    )


def terraform_check(
    path: str = ".",
    workspace: Optional[str] = None,
    include_plan: bool = True,
    timeout: int = 300,
    **_,
) -> ActionResult:
    """Run fmt-check/init/validate/plan as deterministic Terraform evidence."""
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return ActionResult("terraform_check", False, err, error_code="invalid_path")
    if not resolved.exists() or not resolved.is_dir():
        return ActionResult("terraform_check", False, f"Terraform path not found: {path}", error_code="invalid_path")

    commands: list[list[str]] = [
        ["terraform", "fmt", "-check"],
        ["terraform", "init", "-backend=false", "-input=false"],
        ["terraform", "validate"],
    ]
    if isinstance(include_plan, str):
        include_plan = include_plan.strip().lower() in {"1", "true", "yes", "on"}
    if include_plan:
        commands.append(["terraform", "plan", "-detailed-exitcode", "-input=false", "-lock=false"])

    lockfile = resolved / ".terraform.lock.hcl"
    lock_before = _sha256_file(lockfile) if lockfile.exists() and lockfile.is_file() else None
    checks: list[dict] = []
    overall = True
    safe_timeout = bounded_timeout(timeout, default=300)
    for argv in commands:
        command_text = shlex.join(argv)
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=safe_timeout,
                cwd=str(resolved),
                env=sanitized_env(),
            )
            combined = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
            combined, truncated = truncate_output(combined or "(no output)")
            acceptable = proc.returncode == 0 or (argv[1] == "plan" and proc.returncode == 2)
            checks.append({
                "command": command_text,
                "subcommand": argv[1],
                "exit_code": proc.returncode,
                "success": acceptable,
                "output": combined,
                "output_truncated": truncated,
            })
            if not acceptable:
                overall = False
                break
        except FileNotFoundError:
            return ActionResult(
                "terraform_check", False, "terraform executable was not found in PATH",
                error_code="missing_executable", metadata={"path": path, "checks": checks, "changed_files": []},
            )
        except subprocess.TimeoutExpired:
            checks.append({
                "command": command_text,
                "subcommand": argv[1],
                "exit_code": None,
                "success": False,
                "output": f"timed out after {safe_timeout}s",
            })
            overall = False
            break

    changed_files: list[str] = []
    if lockfile.exists() and lockfile.is_file():
        lock_after = _sha256_file(lockfile)
        if lock_before != lock_after:
            changed_files.append(_relative_to_workspace(lockfile, workspace))

    summary = "Terraform validation passed." if overall else "Terraform validation failed. Inspect the failed check in metadata/output."
    return ActionResult(
        "terraform_check",
        overall,
        output=summary,
        metadata={"path": path, "checks": checks, "changed_files": changed_files},
    )
