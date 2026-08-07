"""Generic shell execution and command approval policy for Jarvis.

``run_command`` is the escape hatch for normal developer commands.  Mutating or
unknown commands require approval at the catalog/engine boundary.  Structured
results carry exit codes and metadata so completion logic never parses UI text.
"""
from __future__ import annotations

import logging
import re
import shlex
import subprocess
from pathlib import Path
from typing import Optional

from jarvis.toolbox.actions.filesystem import _safe_resolve
from jarvis.toolbox.actions.process import DEFAULT_TIMEOUT_S, bounded_timeout, sanitized_env, truncate_output
from jarvis.toolbox.result import ActionResult

logger = logging.getLogger(__name__)
DEFAULT_DENY_PATTERNS: list[str] = [
    "rm -rf /", "rm -rf ~", "rm -rf $HOME", "> /dev/sda", "mkfs", "dd if=",
    ":(){:|:&};:", "shutdown", "reboot", "halt", "poweroff", "fdisk", "wipefs",
    "shred /dev",
]

APPROVAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bterraform(?:\s+-\S+)*\s+(apply|destroy|import)\b", re.I), "Terraform command may change real infrastructure."),
    (re.compile(r"\bterraform(?:\s+-\S+)*\s+state\s+(rm|mv|push)\b", re.I), "Terraform state mutation can be destructive."),
    (re.compile(r"\bkubectl\s+(apply|delete|patch|replace|scale|rollout\s+undo)\b", re.I), "Kubernetes command changes cluster state."),
    (re.compile(r"\bhelm\s+(install|upgrade|uninstall|rollback)\b", re.I), "Helm command changes cluster state."),
    (re.compile(r"\baws\s+[^\n]*(create|delete|put|update|terminate|stop|start|modify|register|deregister)[-a-z]*\b", re.I), "AWS command appears to mutate cloud resources."),
    (re.compile(r"\bgit\s+(push|reset\s+--hard|clean\s+-[a-z]*[fdx]|rebase)\b", re.I), "Git command may publish or discard work."),
]

AUTO_APPROVE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^terraform(?:\s+-\S+)*\s+(init|validate|plan|show|providers|version)\b", re.I),
    re.compile(r"^terraform(?:\s+-\S+)*\s+fmt\b.*(?:^|\s)-check(?:\s|$)", re.I),
    re.compile(r"^git\s+(status|diff|log|show|rev-parse|branch\s+--show-current)\b", re.I),
    re.compile(r"^python3?\s+-m\s+(compileall|pytest|unittest)\b", re.I),
    re.compile(r"^pytest\b", re.I),
    re.compile(r"^(ruff|mypy|pyright|black\s+--check)\b", re.I),
    re.compile(r"^go\s+(test|vet|fmt)\b", re.I),
    re.compile(r"^golangci-lint\b", re.I),
    re.compile(r"^(npm|pnpm|yarn)\s+(test|run\s+(test|lint|build|check|typecheck))\b", re.I),
    re.compile(r"^(\./)?gradlew?\s+(test|check|build|compileJava)\b", re.I),
    re.compile(r"^(\./)?mvnw?\s+(test|verify|package)\b", re.I),
]


def approval_requirement(command: str) -> str | None:
    """Return why a shell command needs explicit user approval, if it does."""
    cmd = command.strip()
    for pattern, reason in APPROVAL_PATTERNS:
        if pattern.search(cmd):
            return reason
    # Compound expressions can smuggle a dangerous second command behind a
    # harmless validator. Keep them interactive rather than trying to parse a shell.
    if any(token in cmd for token in ("&&", "||", ";", "|", "`", "$(", "\n", ">", "<")):
        return "Compound shell expressions require explicit approval."
    for pattern in AUTO_APPROVE_PATTERNS:
        if pattern.search(cmd):
            return None
    return "Shell command is outside Jarvis's auto-approved validation/read-only command set."


def _is_mutating_terraform_fmt(command: str) -> bool:
    """True when a direct shell command would run terraform fmt without -check."""
    if any(token in command for token in ("&&", "||", ";", "|", "`", "$(", "\n")):
        return False
    try:
        tokens = shlex.split(command.strip())
    except ValueError:
        return False
    if not tokens:
        return False
    i = 0
    if Path(tokens[0]).name != "terraform":
        return False
    i += 1
    while i < len(tokens) and tokens[i].startswith("-") and tokens[i].lower() != "fmt":
        i += 1
    if i >= len(tokens) or tokens[i].lower() != "fmt":
        return False
    return "-check" not in tokens[i + 1:]


def _working_dir(workspace: Optional[str], cwd: str | None) -> tuple[str | None, str | None]:
    if cwd:
        resolved, err = _safe_resolve(cwd, workspace)
        if err:
            return None, err
        if not resolved.exists() or not resolved.is_dir():
            return None, f"working directory does not exist or is not a directory: {cwd}"
        return str(resolved), None
    return workspace or None, None


def run_command(
    command: str = "",
    cmd: str = "",
    workspace: Optional[str] = None,
    cwd: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
    blocked_commands: Optional[list[str]] = None,
    **_,
) -> ActionResult:
    """Execute a shell command inside the workspace and return structured evidence."""
    cmd_str = (command or cmd).strip()
    if not cmd_str:
        return ActionResult("run_command", False, "no command provided", error_code="missing_command")

    if _is_mutating_terraform_fmt(cmd_str):
        return ActionResult(
            "run_command",
            False,
            "Use the dedicated terraform_format action for mutating Terraform formatting so Jarvis can track changed files and rollback safely.",
            error_code="use_specialized_tool",
            metadata={"command": cmd_str, "recommended_action": "terraform_format"},
        )

    deny = list(DEFAULT_DENY_PATTERNS)
    if blocked_commands:
        deny.extend(blocked_commands)
    for pattern in deny:
        if pattern.lower() in cmd_str.lower():
            return ActionResult(
                "run_command", False,
                f"command blocked — matches deny pattern '{pattern}'. Run it manually if truly required.",
                error_code="blocked_command",
                metadata={"command": cmd_str},
            )

    working_dir, cwd_error = _working_dir(workspace, cwd)
    if cwd_error:
        return ActionResult("run_command", False, cwd_error, error_code="invalid_cwd", metadata={"command": cmd_str, "cwd": cwd})

    safe_timeout = bounded_timeout(timeout)
    logger.debug("Executing (timeout=%ds, cwd=%s): %s", safe_timeout, working_dir, cmd_str)
    try:
        proc = subprocess.run(
            cmd_str,
            shell=True,
            capture_output=True,
            text=True,
            timeout=safe_timeout,
            cwd=working_dir,
            env=sanitized_env(),
        )
    except subprocess.TimeoutExpired as exc:
        partial = ((exc.stdout or "") + (exc.stderr or "")) if isinstance(exc.stdout, str) else ""
        return ActionResult(
            "run_command", False, partial or f"command timed out after {safe_timeout}s",
            error_code="timeout", metadata={"command": cmd_str, "cwd": cwd or ".", "timeout": safe_timeout},
        )
    except OSError as exc:
        return ActionResult("run_command", False, f"Error starting command: {exc}", error_code="os_error", metadata={"command": cmd_str, "cwd": cwd or "."})

    output_parts: list[str] = []
    if proc.stdout:
        output_parts.append(proc.stdout)
    if proc.stderr:
        if proc.stdout:
            output_parts.append("[stderr]\n")
        output_parts.append(proc.stderr)
    output, truncated = truncate_output("".join(output_parts) if output_parts else "(no output)")
    return ActionResult(
        "run_command",
        proc.returncode == 0,
        output=output,
        exit_code=proc.returncode,
        metadata={
            "command": cmd_str, "cwd": cwd or ".", "timeout": safe_timeout,
            "output_truncated": truncated, "output_chars": len(output),
            "output_lines": output.count("\n") + (0 if output.endswith("\n") else 1),
        },
    )

# Backwards-compatible imports; implementations live in the focused Terraform module.
from jarvis.toolbox.actions.terraform import terraform_check, terraform_format  # noqa: E402,F401
