"""Workspace-contained filesystem actions with secret and stale-write guards."""
from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from jarvis.toolbox.result import ActionResult

READ_CHAR_LIMIT = 40_000
DIR_ENTRY_LIMIT = 300

SENSITIVE_BASENAMES = {
    ".env", ".npmrc", ".pypirc", ".netrc",
    "id_rsa", "id_ed25519", "credentials", "credentials.json",
}
SENSITIVE_DIR_NAMES = {".ssh", ".aws", ".gnupg"}
SAFE_ENV_SUFFIXES = {".example", ".sample", ".template", ".dist"}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sensitive_path_reason(resolved: Path) -> str | None:
    if any(part in SENSITIVE_DIR_NAMES for part in resolved.parts):
        return f"sensitive credential directory is blocked: {resolved}"
    name = resolved.name.lower()
    if name in SENSITIVE_BASENAMES:
        return f"sensitive credential file is blocked: {resolved.name}"
    if name.startswith(".env.") and not any(name.endswith(s) for s in SAFE_ENV_SUFFIXES):
        return f"environment secret file is blocked: {resolved.name}"
    return None


def _resolve(path: str, workspace: Optional[str]) -> Path:
    p = Path(path)
    if not p.is_absolute() and workspace:
        p = Path(workspace) / p
    return p.resolve()


def _check_containment(resolved: Path, workspace: Optional[str]) -> Optional[str]:
    if workspace is None:
        return None
    root = Path(workspace).resolve()
    try:
        resolved.relative_to(root)
        return None
    except ValueError:
        return (
            f"Access denied: '{resolved}' is outside the workspace root '{root}'.\n"
            "Use a relative path that stays within the project directory."
        )


def _safe_resolve(path: str, workspace: Optional[str]) -> tuple[Path, Optional[str]]:
    resolved = _resolve(path, workspace)
    error = _check_containment(resolved, workspace)
    if error is None:
        error = _sensitive_path_reason(resolved)
    return resolved, error


def _atomic_write(path: Path, data: bytes) -> None:
    """Replace a file atomically from a temporary file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.jarvis-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _stale_error(path: str, expected: str, actual: str) -> ActionResult:
    return ActionResult(
        "filesystem", False,
        f"{path} changed since it was read (expected sha256={expected}, actual={actual}). Re-read before editing.",
        error_code="stale_file",
        metadata={"path": path, "expected_sha256": expected, "actual_sha256": actual},
    )


def read_file(
    path: str,
    workspace: Optional[str] = None,
    start_line: int | None = None,
    end_line: int | None = None,
    **_,
) -> ActionResult:
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return ActionResult("read_file", False, err, error_code="access_denied")
    if not resolved.exists():
        return ActionResult("read_file", False, f"file not found — {path}", error_code="not_found")
    if not resolved.is_file():
        return ActionResult("read_file", False, f"{path} is a directory, not a file", error_code="not_file")

    try:
        raw = resolved.read_bytes()
        text = raw.decode("utf-8", errors="replace")
    except OSError as exc:
        return ActionResult("read_file", False, f"Error reading {path}: {exc}", error_code="io_error")

    all_lines = text.splitlines(keepends=True)
    total_lines = len(all_lines)
    digest = _sha256(raw)
    metadata = {"path": path, "sha256": digest, "total_lines": total_lines, "size_bytes": len(raw)}

    if start_line is not None or end_line is not None:
        start = max(1, int(start_line or 1))
        end = min(total_lines, int(end_line or total_lines))
        if start > end:
            return ActionResult("read_file", False, f"invalid line range {start}-{end} for {path}", error_code="invalid_range", metadata=metadata)
        selected = "".join(all_lines[start - 1:end])
        if len(selected) > READ_CHAR_LIMIT:
            selected = selected[:READ_CHAR_LIMIT] + "\n[range output truncated]"
            metadata["truncated"] = True
        metadata.update({"start_line": start, "end_line": end})
        return ActionResult("read_file", True, f"[{path} · lines {start}-{end} of {total_lines}]\n{selected}", metadata=metadata)

    header = f"[{path} · {total_lines} lines]\n"
    if len(text) > READ_CHAR_LIMIT:
        metadata["truncated"] = True
        output = header + text[:READ_CHAR_LIMIT] + f"\n\n[truncated — showing {READ_CHAR_LIMIT:,} of {len(text):,} chars; use start_line/end_line]"
    else:
        output = header + text
    return ActionResult("read_file", True, output, metadata=metadata)


def write_file(
    path: str,
    content: str = "",
    workspace: Optional[str] = None,
    expected_sha256: str | None = None,
    **_,
) -> ActionResult:
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return ActionResult("write_file", False, err, error_code="access_denied")

    if expected_sha256 and resolved.exists() and resolved.is_file():
        try:
            actual = _sha256(resolved.read_bytes())
        except OSError as exc:
            return ActionResult("write_file", False, f"Error reading {path} before write: {exc}", error_code="io_error")
        if actual != expected_sha256:
            result = _stale_error(path, expected_sha256, actual)
            result.action = "write_file"
            return result

    data = content.encode("utf-8")
    try:
        _atomic_write(resolved, data)
    except OSError as exc:
        return ActionResult("write_file", False, f"Error writing {path}: {exc}", error_code="io_error")

    lines = content.count("\n") + (1 if content else 0)
    return ActionResult("write_file", True, f"Wrote {lines} line(s) to {path}", metadata={"path": path, "sha256": _sha256(data), "size_bytes": len(data)})


def edit_file(
    path: str,
    old_str: str = "",
    new_str: str = "",
    workspace: Optional[str] = None,
    expected_sha256: str | None = None,
    **_,
) -> ActionResult:
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return ActionResult("edit_file", False, err, error_code="access_denied")
    if not resolved.exists():
        return ActionResult("edit_file", False, f"file not found — {path}", error_code="not_found")

    try:
        raw = resolved.read_bytes()
        original = raw.decode("utf-8", errors="replace")
    except OSError as exc:
        return ActionResult("edit_file", False, f"Error reading {path}: {exc}", error_code="io_error")

    actual_hash = _sha256(raw)
    if expected_sha256 and actual_hash != expected_sha256:
        result = _stale_error(path, expected_sha256, actual_hash)
        result.action = "edit_file"
        return result

    count = original.count(old_str)
    if count == 0:
        return ActionResult("edit_file", False, f"target string was not found in {path}; re-read and match whitespace exactly", error_code="target_not_found")
    if count > 1:
        return ActionResult("edit_file", False, f"target string appears {count} times in {path}; include more context so it is unique", error_code="ambiguous_target")

    updated = original.replace(old_str, new_str, 1)
    data = updated.encode("utf-8")
    try:
        _atomic_write(resolved, data)
    except OSError as exc:
        return ActionResult("edit_file", False, f"Error writing {path}: {exc}", error_code="io_error")

    removed = old_str.count("\n") + 1
    added = new_str.count("\n") + 1
    return ActionResult("edit_file", True, f"Updated {path}: replaced {removed} line(s) → {added} line(s).", metadata={"path": path, "sha256": _sha256(data), "previous_sha256": actual_hash})


def list_dir(path: str = ".", workspace: Optional[str] = None, **_) -> str:
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return f"Error: {err}"
    if not resolved.exists():
        return f"Error: path not found — {path}"
    if not resolved.is_dir():
        return f"Error: {path} is not a directory."
    try:
        entries = sorted(resolved.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
    except PermissionError:
        return f"Error: permission denied reading {path}"

    lines = [f"Directory: {path}\n"]
    shown = 0
    for entry in entries:
        if _sensitive_path_reason(entry) is not None:
            continue
        if shown >= DIR_ENTRY_LIMIT:
            lines.append(f"  … {len(entries) - shown} more entries not shown")
            break
        icon = "📁" if entry.is_dir() else "📄"
        size_note = ""
        if entry.is_file():
            try:
                size_note = f"  ({_human_bytes(entry.stat().st_size)})"
            except OSError:
                pass
        lines.append(f"  {icon}  {entry.name}{size_note}")
        shown += 1
    lines.append(f"\n{shown} entries.")
    return "\n".join(lines)


def file_info(path: str, workspace: Optional[str] = None, **_) -> str:
    resolved, err = _safe_resolve(path, workspace)
    if err:
        return f"Error: {err}"
    if not resolved.exists():
        return f"Error: path not found — {path}"
    try:
        s = resolved.stat()
    except OSError as exc:
        return f"Error reading metadata for {path}: {exc}"

    kind = "directory" if resolved.is_dir() else "file"
    mtime = datetime.fromtimestamp(s.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    rows = [
        f"Path:        {path}", f"Type:        {kind}",
        f"Size:        {_human_bytes(s.st_size)} ({s.st_size:,} bytes)",
        f"Modified:    {mtime}", f"Permissions: {stat.filemode(s.st_mode)}",
    ]
    if resolved.is_file():
        try:
            raw = resolved.read_bytes()
            rows.append(f"Lines:       {len(raw.decode('utf-8', errors='replace').splitlines()):,}")
            rows.append(f"SHA256:      {_sha256(raw)}")
        except OSError:
            pass
    return "\n".join(rows)


def _human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024:
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"
