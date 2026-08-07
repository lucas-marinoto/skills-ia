# Architecture

## Runtime model

Jarvis follows a local-harness architecture:

```text
User
  -> Engine
      -> StackSpot provider (reasoning only)
      <- ModelDecision JSON
      -> ActionCatalog
          -> filesystem/search/shell/validators
          -> progressive Skill loading
      <- ActionResult (structured evidence)
      -> CompletionGate + PolicyRegistry
          -> accept or reject completion
```

The LLM never receives direct operating-system capabilities. Every side effect
crosses the local catalog, security policy and execution boundary.

## Core contracts

### ModelDecision

Defined by `jarvis/core/protocol.py`:

- `status=continue` requires actions.
- `status=needs_input` requires a focused question, allows optional choices, and forbids actions.
- `status=done` forbids actions.
- plain prose is neither an action nor completion.

### ActionResult

Defined by `jarvis/toolbox/result.py` and normalized at `ActionCatalog`:

```python
ActionResult(
    action="run_command",
    success=True,
    output="...",
    exit_code=0,
    error_code=None,
    metadata={"command": "pytest", "cwd": "."},
)
```

UI strings are derived from this object; business logic must not reverse-parse
UI strings.

### ExecutionState

Tracks:

- files successfully changed by Jarvis, including structured changed-file metadata from specialized tools;
- the sequence number of each latest change;
- structured command evidence.

Sequence tracking is crucial: a test executed before a subsequent edit is stale
and cannot satisfy completion.

## Validation policies

`jarvis/core/policies.py` is a registry of independently testable policies. Policies
activate based on changed files and `ProjectProfile` markers. New ecosystems
should be added here without expanding `Engine`.

## Context boundary

`jarvis/core/context.py` is the model-facing context boundary. It applies one
generic budget to action results after execution/security/redaction. The full
sanitized result is retained by `jarvis/toolbox/result_store.py`; the model gets
a deterministic head/tail excerpt plus a run-scoped `result_id` when compaction
occurs. `read_result` provides bounded random-access chunks on demand.

The initial tool catalog follows the same progressive-disclosure design:
`ActionCatalog.compact_index()` sends one-line signatures and `describe_tool`
expands only one requested definition. Skills independently use metadata-first
progressive disclosure.

This layer must remain provider- and technology-agnostic. Completion policies
consume the original `ActionResult`/`ExecutionState`, never the compact prompt
representation. See `docs/CONTEXT_EFFICIENCY.md`.

## Audit trail

`jarvis/core/audit.py` writes metadata-only JSONL events outside the target repository.
It records action names, sanitized parameters, approvals, outcomes and timing but
never file content, model prompts/responses or command output.

## Change journal

`ChangeJournal` snapshots candidate source files immediately before known mutating actions.
It supports direct file edits plus specialized mutation effects such as Terraform formatting and `.terraform.lock.hcl` changes from init. Optional rollback restores only files the action actually changed. A hash guard prevents
rollback from overwriting a human edit made after Jarvis's last write.

This is intentionally safer than `git reset --hard` and works in dirty
worktrees.

## Extensibility

Preferred extension points:

- Provider: implement `LLMProvider`.
- Tool: register `ToolDef` returning `ActionResult`.
- Validation: implement a completion policy and add it to `PolicyRegistry`.
- UI: implement engine hooks; never move policy into the display layer.

## Skills and profiles

`jarvis/skills/registry.py` discovers standard `SKILL.md` directories and exposes
only their metadata initially. `use_skill` loads the selected procedure and its
optional workspace/user profile; `read_skill_resource` loads larger references
on demand. This is progressive disclosure rather than adding every domain prompt
to every request.

Skills are reasoning context, not execution plugins. All local side effects still
cross `ActionCatalog`, approval policy and `CompletionGate`. Profiles are data
used to customize reusable skills and must not contain secrets.
