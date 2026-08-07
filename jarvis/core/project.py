"""Project capability detection and nearest-project helpers for monorepos."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "dist", "build", "target", "__pycache__"}


def relative_cwd(workspace: Path, project_root: Path) -> str:
    try:
        rel = project_root.resolve().relative_to(workspace.resolve())
    except ValueError:
        return "."
    text = str(rel)
    return text if text not in {"", "."} else "."


def nearest_marker_root(workspace: Path, changed_path: str, markers: Iterable[str]) -> Path | None:
    """Find the nearest ancestor inside workspace containing one of ``markers``."""
    root = workspace.resolve()
    p = Path(changed_path)
    current = (root / p).resolve().parent if not p.is_absolute() else p.resolve().parent
    try:
        current.relative_to(root)
    except ValueError:
        return None

    marker_tuple = tuple(markers)
    while True:
        if any((current / marker).exists() for marker in marker_tuple):
            return current
        if current == root:
            break
        current = current.parent
    return None


def node_scripts(project_root: Path) -> frozenset[str]:
    package_json = project_root / "package.json"
    try:
        data = json.loads(package_json.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return frozenset()
    scripts = data.get("scripts")
    if not isinstance(scripts, dict):
        return frozenset()
    return frozenset(str(k) for k in scripts)


def package_manager(project_root: Path) -> str:
    if (project_root / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (project_root / "yarn.lock").exists():
        return "yarn"
    return "npm"


def _bounded_contains_suffix(root: Path, suffix: str, max_depth: int = 3, max_dirs: int = 1500) -> bool:
    """Cheap capability hint without recursively traversing huge dependency trees."""
    visited = 0
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        visited += 1
        if visited > max_dirs:
            return False
        current = Path(dirpath)
        depth = len(current.parts) - root_depth
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and depth < max_depth]
        if any(name.endswith(suffix) for name in filenames):
            return True
    return False


@dataclass(frozen=True)
class ProjectProfile:
    root: Path
    terraform: bool = False
    python: bool = False
    go: bool = False
    node: bool = False
    gradle: bool = False
    maven: bool = False
    node_scripts: frozenset[str] = field(default_factory=frozenset)
    package_manager: str = "npm"

    @classmethod
    def detect(cls, workspace: str | Path | None) -> "ProjectProfile":
        root = Path(workspace or ".").resolve()
        scripts = node_scripts(root) if (root / "package.json").exists() else frozenset()
        return cls(
            root=root,
            terraform=_bounded_contains_suffix(root, ".tf"),
            python=any((root / marker).exists() for marker in ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")),
            go=(root / "go.mod").exists(),
            node=(root / "package.json").exists(),
            gradle=any((root / marker).exists() for marker in ("gradlew", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")),
            maven=any((root / marker).exists() for marker in ("mvnw", "pom.xml")),
            node_scripts=scripts,
            package_manager=package_manager(root),
        )

    def summary(self) -> str:
        detected = [name for name in ("terraform", "python", "go", "node", "gradle", "maven") if getattr(self, name)]
        return ", ".join(detected) if detected else "generic/unknown"
