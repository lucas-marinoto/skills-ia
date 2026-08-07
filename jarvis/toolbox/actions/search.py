"""
toolbox/actions/search.py — Code and file-system search.

    search_files  — grep-like content search by text or regex pattern
    find_files    — locate files by name glob
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Optional

from jarvis.toolbox.actions.filesystem import _safe_resolve, _sensitive_path_reason

MATCH_LIMIT = 200
OUTPUT_CHAR_LIMIT = 15_000

# Directories skipped during recursive walks.
IGNORED_DIRS = {
    ".git", ".hg", ".svn",
    "__pycache__", ".pytest_cache", ".mypy_cache",
    "node_modules", ".venv", "venv", "env",
    "dist", "build", ".next", ".nuxt", ".tox",
}


# ── search_files ──────────────────────────────────────────────────────────────

def search_files(
    pattern: str = "",
    path: str = ".",
    workspace: Optional[str] = None,
    case_sensitive: bool = False,
    include: str = "*",
    **_,
) -> str:
    """
    Search file contents for a text or regex pattern and return matching lines.

    Output format matches `grep -rn`: each line is prefixed with the relative
    file path and line number.

    Args:
        pattern: Text or regular expression to search for.
        path: Directory (or single file) to search.
        workspace: Project root used for relative path display.
        case_sensitive: Whether matching is case-sensitive (default: no).
        include: Glob filter applied to file names (e.g. '*.py').
    """
    if not pattern:
        return "Error: search pattern is required."

    root, err = _safe_resolve(path, workspace)
    if err:
        return f"Error: {err}"
    if not root.exists():
        return f"Error: path not found — {path}"

    if isinstance(case_sensitive, str):
        case_sensitive = case_sensitive.strip().lower() in {"1", "true", "yes", "on"}
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        regex = re.compile(pattern, flags)
    except re.error as exc:
        return f"Error: invalid regex '{pattern}': {exc}"

    hits: list[str] = []
    files_checked = 0
    file_iter = [root] if root.is_file() else _walk(root, include)

    for fp in file_iter:
        files_checked += 1
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if regex.search(line):
                hits.append(f"{_display_path(fp, workspace)}:{lineno}: {line.rstrip()}")
                if len(hits) >= MATCH_LIMIT:
                    break
        if len(hits) >= MATCH_LIMIT:
            break

    if not hits:
        return f"No matches for '{pattern}' in {path}  ({files_checked} file(s) checked)."

    body = "\n".join(hits)
    if len(body) > OUTPUT_CHAR_LIMIT:
        body = body[:OUTPUT_CHAR_LIMIT] + "\n[output truncated]"

    note = (
        f"\n{len(hits)}+ matches (limit reached)."
        if len(hits) >= MATCH_LIMIT
        else f"\n{len(hits)} match(es) in {files_checked} file(s)."
    )
    return body + note


# ── find_files ────────────────────────────────────────────────────────────────

def find_files(
    pattern: str = "",
    path: str = ".",
    workspace: Optional[str] = None,
    **_,
) -> str:
    """
    Find files whose name matches a glob pattern.

    Args:
        pattern: Filename glob (e.g. '*.py', 'test_*.py', 'config.*').
        path: Directory to search within.
        workspace: Project root used for relative path display.
    """
    if not pattern:
        return "Error: filename pattern is required."

    root, err = _safe_resolve(path, workspace)
    if err:
        return f"Error: {err}"
    if not root.exists():
        return f"Error: path not found — {path}"
    if not root.is_dir():
        return f"Error: {path} is not a directory."

    found: list[str] = []
    for fp in _walk(root, pattern):
        found.append(_display_path(fp, workspace))
        if len(found) >= MATCH_LIMIT:
            break

    if not found:
        return f"No files matching '{pattern}' under {path}."

    overflow = "\n(result limit reached)" if len(found) >= MATCH_LIMIT else ""
    return "\n".join(found) + overflow + f"\n\n{len(found)} file(s) found."


# ── Helpers ───────────────────────────────────────────────────────────────────

def _resolve(path: str, workspace: Optional[str]) -> Path:
    p = Path(path)
    if not p.is_absolute() and workspace:
        p = Path(workspace) / p
    return p.resolve()


def _display_path(fp: Path, workspace: Optional[str]) -> str:
    """Return a path relative to workspace for readable output."""
    try:
        base = Path(workspace).resolve() if workspace else Path.cwd()
        return str(fp.relative_to(base))
    except ValueError:
        return str(fp)


def _walk(root: Path, glob: str = "*"):
    """Yield files under root matching glob, skipping IGNORED_DIRS."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d not in IGNORED_DIRS
            and _sensitive_path_reason(Path(dirpath) / d) is None
        ]
        for fname in filenames:
            fp = Path(dirpath) / fname
            if _sensitive_path_reason(fp) is not None:
                continue
            if fnmatch.fnmatch(fname, glob):
                yield fp
