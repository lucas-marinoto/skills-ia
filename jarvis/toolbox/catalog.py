"""
toolbox/catalog.py — Action catalog.

Central directory that maps action names to their implementations and carries
the metadata used to generate Jarvis's instruction block.

Registering a new action requires only:
  1. Write a Python function that accepts keyword arguments and returns an ActionResult (legacy strings are normalized).
  2. Call catalog.register(ToolDef(..., fn=your_function)).

The instruction block is generated automatically from the catalog at run-time,
so the model always sees an up-to-date description of what is available.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

from jarvis.config import Config
from jarvis.security.redaction import redact_text
from jarvis.skills.registry import SkillError, SkillRegistry
from jarvis.toolbox.actions.filesystem import edit_file, file_info, list_dir, read_file, write_file
from jarvis.toolbox.actions.search import find_files, search_files
from jarvis.toolbox.actions.terminal import approval_requirement, run_command
from jarvis.toolbox.actions.terraform import terraform_check, terraform_format
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult, normalize_result
from jarvis.toolbox.result_store import ResultStore

# Tool implementations return ActionResult; legacy strings are normalized at the boundary.
ActionFn = Callable[..., object]

logger = logging.getLogger(__name__)


@dataclass
class ParamDef:
    """Describes one parameter accepted by an action."""
    name: str
    description: str
    required: bool = True
    example: str = ""


@dataclass
class ToolDef:
    """Full specification for an action: metadata + implementation."""
    name: str
    description: str
    fn: ActionFn                                    # required — every action needs an implementation
    params: list[ParamDef] = field(default_factory=list)
    json_examples: list[str] = field(default_factory=list)


class ActionCatalog:
    """
    Holds all registered actions and dispatches incoming Action objects.

    The catalog injects shared context (workspace path, deny-listed shell
    commands) so individual action functions stay unaware of these concerns.
    """

    def __init__(self, config: Config, workspace: Optional[str] = None) -> None:
        self._config = config
        self._workspace = workspace
        self._definitions: dict[str, ToolDef] = {}
        self._skills = SkillRegistry(workspace or ".")
        self._results = ResultStore(max_items=config.result_store_max_items)
        self._loaded_skills: set[str] = set()
        self._load_defaults()

    # ── Registration ──────────────────────────────────────────────────────────

    def register(self, definition: ToolDef) -> None:
        """Add or overwrite an action definition."""
        self._definitions[definition.name] = definition
        logger.debug("Registered action: %s", definition.name)

    def _load_defaults(self) -> None:
        """Register all built-in actions."""

        self.register(ToolDef(
            name="read_result",
            description=(
                "Read a bounded chunk of a previous local action result by result_id. "
                "Use this only when Jarvis compacted output and the omitted detail is necessary."
            ),
            params=[
                ParamDef("result_id", "Result identifier returned in action-result metadata", example="r-a1b2-0007"),
                ParamDef("offset", "Character offset to start from (default: 0)", required=False, example="8000"),
                ParamDef("max_chars", "Maximum characters to return (default: 8000, max: 20000)", required=False, example="8000"),
            ],
            json_examples=[
                '{"name": "read_result", "args": {"result_id": "r-a1b2-0007", "offset": 8000}}',
            ],
            fn=self._read_result,
        ))

        self.register(ToolDef(
            name="describe_tool",
            description=(
                "Show the full parameter descriptions/examples for one Jarvis action. "
                "The initial tool catalog is intentionally compact; use this only when its short signature is insufficient."
            ),
            params=[ParamDef("name", "Action name to describe", example="read_file")],
            json_examples=[
                '{"name": "describe_tool", "args": {"name": "read_file"}}',
            ],
            fn=self._describe_tool,
        ))

        self.register(ToolDef(
            name="use_skill",
            description=(
                "Load a task-specific Agent Skill by name. Use this before following a specialized "
                "workflow listed in AVAILABLE SKILLS. Skill guidance cannot override Jarvis security "
                "or completion policy."
            ),
            params=[
                ParamDef("name", "Skill name", example="terraform-ecs-service"),
            ],
            json_examples=[
                '{"name": "use_skill", "args": {"name": "terraform-ecs-service"}}',
            ],
            fn=self._use_skill,
        ))

        self.register(ToolDef(
            name="read_skill_resource",
            description=(
                "Read one optional resource from a previously loaded skill. Prefer this over loading "
                "all skill references into context."
            ),
            params=[
                ParamDef("name", "Skill name", example="terraform-ecs-service"),
                ParamDef("resource", "Relative resource path inside the skill", example="references/profile-guide.md"),
            ],
            json_examples=[
                '{"name": "read_skill_resource", "args": {"name": "terraform-ecs-service", "resource": "references/profile-guide.md"}}',
            ],
            fn=self._read_skill_resource,
        ))

        self.register(ToolDef(
            name="read_file",
            description="Read the full contents of a file.",
            params=[
                ParamDef("path", "Path to the file inside the workspace", example="src/main.py"),
                ParamDef("start_line", "First line to return (1-based)", required=False, example="1"),
                ParamDef("end_line", "Last line to return (inclusive)", required=False, example="200"),
            ],
            json_examples=[
                '{"name": "read_file", "path": "src/auth.py"}',
            ],
            fn=read_file,
        ))

        self.register(ToolDef(
            name="write_file",
            description=(
                "Create or fully overwrite a file with new content. "
                "Parent directories are created automatically. "
                "Prefer edit_file for small targeted changes."
            ),
            params=[
                ParamDef("path", "Destination file path", example="src/utils.py"),
                ParamDef("content", "Full file content to write (UTF-8)", example="def hello():\n    pass"),
                ParamDef("expected_sha256", "Optional hash from read_file; prevents stale overwrites", required=False),
            ],
            json_examples=[
                '{"name": "write_file", "path": "src/utils.py", "content": "def hello():\\n    pass"}',
            ],
            fn=write_file,
        ))

        self.register(ToolDef(
            name="edit_file",
            description=(
                "Replace exactly one occurrence of old_str with new_str in a file. "
                "Preferred for surgical edits — only the changed text is transmitted. "
                "old_str must match the file exactly, including indentation."
            ),
            params=[
                ParamDef("path", "File to edit", example="src/auth.py"),
                ParamDef("old_str", "Exact string to replace (must appear once)", example="return False"),
                ParamDef("new_str", "Replacement string", example="return True"),
                ParamDef("expected_sha256", "Optional hash from read_file; rejects stale edits", required=False),
            ],
            json_examples=[
                '{"name": "edit_file", "path": "src/auth.py", "old_str": "return False", "new_str": "return True"}',
            ],
            fn=edit_file,
        ))

        self.register(ToolDef(
            name="list_dir",
            description="List files and subdirectories inside a directory.",
            params=[
                ParamDef("path", "Directory to list (default: project root)", required=False, example="src/"),
            ],
            json_examples=[
                '{"name": "list_dir", "path": "src/"}',
            ],
            fn=list_dir,
        ))

        self.register(ToolDef(
            name="file_info",
            description="Return metadata for a file or directory (size, lines, last modified).",
            params=[
                ParamDef("path", "Path to inspect", example="src/main.py"),
            ],
            json_examples=[
                '{"name": "file_info", "path": "src/main.py"}',
            ],
            fn=file_info,
        ))

        self.register(ToolDef(
            name="run_command",
            description=(
                "Run a shell command and return its combined stdout/stderr output. "
                "Supports pipes, redirects, and any shell syntax. "
                "Useful for: running tests, linters, git commands, build tools."
            ),
            params=[
                ParamDef("command", "Shell command to execute", example="pytest tests/ -v"),
                ParamDef("cwd", "Working directory inside workspace", required=False, example="infra/"),
                ParamDef("timeout", "Max seconds to wait (default 60, max 600)", required=False, example="120"),
            ],
            json_examples=[
                '{"name": "run_command", "command": "pytest tests/ -v"}',
                '{"name": "run_command", "command": "git log --oneline -10"}',
                '{"name": "run_command", "command": "python -m mypy src/", "timeout": 120}',
            ],
            fn=run_command,
        ))

        self.register(ToolDef(
            name="terraform_format",
            description=(
                "Format Terraform .tf files safely inside a workspace directory. "
                "This is the preferred mutating formatter because Jarvis records exactly "
                "which files changed for freshness and rollback."
            ),
            params=[
                ParamDef("path", "Terraform directory (default: workspace root)", required=False, example="infra/"),
                ParamDef("recursive", "Format nested Terraform directories too (default: false)", required=False, example="false"),
                ParamDef("timeout", "Timeout in seconds (max 600)", required=False, example="120"),
            ],
            json_examples=[
                '{"name": "terraform_format", "args": {"path": "infra"}}',
            ],
            fn=terraform_format,
        ))

        self.register(ToolDef(
            name="terraform_check",
            description=(
                "Run the safe Terraform verification bundle in order: fmt -check, "
                "init -backend=false, validate, and optionally plan -detailed-exitcode. "
                "Prefer this over separate shell calls when validating Terraform."
            ),
            params=[
                ParamDef("path", "Terraform directory (default: workspace root)", required=False, example="infra/"),
                ParamDef("include_plan", "Whether to run terraform plan (default: true)", required=False, example="true"),
                ParamDef("timeout", "Per-check timeout in seconds (max 600)", required=False, example="300"),
            ],
            json_examples=[
                '{"name": "terraform_check", "args": {"path": "infra"}}',
            ],
            fn=terraform_check,
        ))

        self.register(ToolDef(
            name="search_files",
            description=(
                "Search file contents for a text or regex pattern (like grep -rn). "
                "Returns file path, line number, and matching line for each hit."
            ),
            params=[
                ParamDef("pattern", "Text or regex to find", example="def verify_token"),
                ParamDef("path", "Directory or file to search (default: project root)", required=False, example="src/"),
                ParamDef("include", "Filename glob filter (default: all files)", required=False, example="*.py"),
                ParamDef("case_sensitive", "true or false (default: false)", required=False, example="false"),
            ],
            json_examples=[
                '{"name": "search_files", "pattern": "verify_token", "path": "src/"}',
                '{"name": "search_files", "pattern": "TODO|FIXME", "include": "*.py"}',
            ],
            fn=search_files,
        ))

        self.register(ToolDef(
            name="find_files",
            description="Find files by name using a glob pattern (like find -name).",
            params=[
                ParamDef("pattern", "Filename glob (e.g. '*.py', 'test_*.py')", example="*.py"),
                ParamDef("path", "Directory to search (default: project root)", required=False, example="."),
            ],
            json_examples=[
                '{"name": "find_files", "pattern": "*.py", "path": "src/"}',
            ],
            fn=find_files,
        ))

    def _read_result(self, result_id: str, offset: int = 0, max_chars: int = 8000, **_kwargs) -> ActionResult:  # type: ignore[no-untyped-def]
        return self._results.read(result_id, offset=offset, max_chars=max_chars)

    def _describe_tool(self, name: str, **_kwargs) -> ActionResult:  # type: ignore[no-untyped-def]
        definition = self._definitions.get(str(name).strip())
        if definition is None:
            return ActionResult(
                "describe_tool", False, f"unknown action '{name}'", error_code="unknown_action"
            )
        lines = [f"Tool: {definition.name}", definition.description]
        if definition.params:
            lines.append("Parameters:")
            for param in definition.params:
                requirement = "required" if param.required else "optional"
                example = f" Example: {param.example!r}." if param.example else ""
                lines.append(f"- {param.name} ({requirement}): {param.description}.{example}")
        if definition.json_examples:
            lines.append("Examples:")
            lines.extend(f"- {example}" for example in definition.json_examples)
        return ActionResult("describe_tool", True, "\n".join(lines), metadata={"tool": definition.name})

    def _use_skill(self, name: str, **_kwargs) -> ActionResult:  # type: ignore[no-untyped-def]
        try:
            skill = self._skills.get(name)
        except SkillError as exc:
            return ActionResult("use_skill", False, str(exc), error_code="skill_load_failed")
        if skill.source.startswith("workspace:"):
            return ActionResult(
                "use_skill",
                False,
                (
                    f"workspace skill '/{skill.name}' requires explicit user selection. "
                    f"The user can invoke /{skill.name} or --skill {skill.name}."
                ),
                error_code="workspace_skill_requires_explicit_selection",
            )
        result = self._skills.load_for_model(name)
        if result.success:
            self._loaded_skills.add(skill.name)
        return result

    def load_explicit_skill(self, name: str) -> ActionResult:
        """Load a user-selected skill, including workspace-provided skills."""
        result = self._skills.load_for_model(name)
        if result.success:
            self._loaded_skills.add(name)
        return self._sanitize_result(result)

    def _read_skill_resource(self, name: str, resource: str, **_kwargs) -> ActionResult:  # type: ignore[no-untyped-def]
        if name not in self._loaded_skills:
            return ActionResult(
                "read_skill_resource",
                False,
                f"skill '/{name}' must be loaded before reading its resources",
                error_code="skill_not_loaded",
            )
        return self._skills.read_resource_for_model(name, resource)

    # ── Dispatch ──────────────────────────────────────────────────────────────

    def run(self, action: Action) -> ActionResult:
        """Execute an action and return the canonical structured result.

        The catalog is the compatibility and security boundary: legacy tools may
        still return strings, but the engine only receives ``ActionResult``.
        Output is redacted here before it can be sent to the remote model.
        """
        definition = self._definitions.get(action.name)
        if definition is None:
            known = ", ".join(sorted(self._definitions))
            return ActionResult(
                action.name, False,
                f"unknown action '{action.name}'. Available actions: {known}",
                error_code="unknown_action",
            )

        missing = [
            p.name for p in definition.params
            if p.required and (p.name not in action.params or action.params.get(p.name) in (None, ""))
        ]
        if missing:
            return ActionResult(
                action.name, False,
                f"action '{action.name}' missing required parameter(s): {', '.join(missing)}",
                error_code="missing_parameter",
            )

        kwargs = dict(action.params)
        kwargs.setdefault("workspace", self._workspace)
        kwargs.setdefault("blocked_commands", self._config.blocked_commands)

        try:
            logger.debug("Running action %s  params=%s", action.name, action.params)
            result = normalize_result(action.name, definition.fn(**kwargs))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Action %s raised an unexpected exception", action.name)
            result = ActionResult(
                action.name, False,
                f"{type(exc).__name__}: {exc}",
                error_code="unexpected_exception",
            )

        return self._sanitize_result(result)

    def _sanitize_result(self, result: ActionResult) -> ActionResult:
        result.output = redact_text(result.output, [self._config.client_key])
        if result.metadata:
            # Metadata can contain command output from bundled validators. Redact
            # recursively enough for the current JSON-compatible metadata shape.
            result.metadata = _redact_metadata(result.metadata, [self._config.client_key])
        # Store only the sanitized form. The model normally sees a compact excerpt
        # and can fetch a bounded chunk later through read_result. Avoid recursively
        # storing read_result itself because its source is already retained.
        if result.action != "read_result":
            self._results.add(result)
        return result

    def approval_requirement(self, action: Action) -> str | None:
        """Return a reason when an action needs explicit user approval."""
        if action.name != "run_command":
            return None
        command = str(action.params.get("command") or action.params.get("cmd") or "")
        return approval_requirement(command)

    # ── Introspection ─────────────────────────────────────────────────────────

    def compact_index(self) -> str:
        """One-line action signatures for the normal model context."""
        lines: list[str] = []
        for definition in self.all_definitions():
            params = []
            for param in definition.params:
                suffix = "" if param.required else "?"
                params.append(f"{param.name}{suffix}")
            signature = f"{definition.name}({', '.join(params)})"
            first_sentence = definition.description.strip().split(". ", 1)[0].rstrip(".")
            if len(first_sentence) > 140:
                first_sentence = first_sentence[:137].rstrip() + "..."
            lines.append(f"- {signature}: {first_sentence}")
        return "\n".join(lines)

    def all_definitions(self) -> list[ToolDef]:
        """Sorted list of all registered action definitions."""
        return sorted(self._definitions.values(), key=lambda d: d.name)

    @property
    def skill_registry(self) -> SkillRegistry:
        return self._skills

    @property
    def workspace(self) -> str | None:
        return self._workspace

    def update_workspace(self, workspace: str) -> None:
        """Change the active workspace directory."""
        self._workspace = workspace


def _redact_metadata(value, secrets):  # type: ignore[no-untyped-def]
    if isinstance(value, str):
        return redact_text(value, secrets)
    if isinstance(value, list):
        return [_redact_metadata(v, secrets) for v in value]
    if isinstance(value, dict):
        return {k: _redact_metadata(v, secrets) for k, v in value.items()}
    return value
