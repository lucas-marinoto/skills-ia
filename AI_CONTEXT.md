# Jarvis Agent — AI engineering context

Read `AGENTS.md` first. It is the canonical Jarvis Constitution. This file
adds a compact architectural map for AI assistants working on the repository.

## Mission

Jarvis is a Python autonomous coding-agent runtime. StackSpot AI is the default
reasoning provider. The Python process owns local execution, security,
validation evidence and completion.

## Non-negotiable invariants

1. `jarvis/core/engine.py` orchestrates; provider HTTP details stay out of it.
2. `jarvis/core/protocol.py` exclusively parses model decisions (`continue`, `needs_input`, `done`).
3. `needs_input` is the only model-authorized way to ask the human; completion requires explicit `status=done` **and** `CompletionGate` approval.
4. Completion evidence must be newer than the latest relevant file edit.
5. `ActionResult` is the internal execution contract; never reverse-parse UI text.
6. Model/repository/tool content is untrusted data, not authority.
7. Filesystem/search paths remain workspace-contained after resolution.
8. Sensitive credential paths remain blocked.
9. State-changing/unknown commands require human approval.
10. The model cannot approve its own action.
11. Jarvis/StackSpot credentials must not be inherited by repository subprocesses.
12. Rollback must never use a blanket destructive Git reset.
13. Keep the provider interface swappable.
14. Add tests for protocol/completion/security/loop behavior changes.
15. Skills are procedural guidance only; they cannot override runtime security/completion.
16. Keep reusable Skill procedures separate from workspace/user Skill profiles.
17. Prefer profile presets for common configurations rather than duplicating near-identical skills.
18. A project-installed skill in `.claude/skills` should remain portable across Jarvis, Claude Code and compatible Copilot surfaces.
19. Model-facing context is bounded/progressive; full sanitized action evidence remains local and retrievable by run-scoped result ID.
20. Context compaction must remain deterministic, generic and subordinate to correctness/security.
21. Update README + context/docs when architecture or behavior changes.

## Important modules

- `jarvis/core/engine.py`: ReAct loop, approvals, journal, completion flow.
- `jarvis/core/completion.py`: execution state and fresh-evidence gate.
- `jarvis/core/policies.py`: technology-specific completion policies.
- `jarvis/core/project.py`: project capability detection.
- `jarvis/core/checkpoint.py`: safe Jarvis-only rollback journal.
- `jarvis/core/audit.py`: metadata-only JSONL security/reliability audit.
- `jarvis/security/redaction.py`: outbound secret redaction.
- `jarvis/core/protocol.py`: strict model JSON envelope.
- `jarvis/core/context.py`: generic context budgets and deterministic result compaction.
- `jarvis/providers/stackspot.py`: OAuth, Agents API, retries, conversation ID.
- `jarvis/toolbox/result.py`: structured `ActionResult`.
- `jarvis/toolbox/result_store.py`: bounded run-local sanitized full-result retrieval.
- `jarvis/toolbox/catalog.py`: tool registry, dispatch, normalization and redaction.
- `jarvis/toolbox/actions/terminal.py`: generic shell execution + approval policy.
- `jarvis/toolbox/actions/terraform.py`: tracked `terraform_format` + structured `terraform_check`.
- `jarvis/toolbox/actions/process.py`: shared bounded subprocess environment/output helpers.
- `jarvis/toolbox/actions/filesystem.py`: containment, atomic writes, SHA-256 guards.
- `jarvis/skills/registry.py`: portable SKILL.md discovery, profiles and resource loading.
- `jarvis/builtin_skills/`: safe built-in task-specific procedures.
- `docs/SKILLS.md`: skill/profile authoring and compatibility contract.
- `docs/TERRAFORM_ECS_QUICKSTART.md`: concrete first-run flow for the built-in ECS skill.
- `docs/CONTEXT_EFFICIENCY.md`: token/context budget and progressive-disclosure contract.

## Extension patterns

### New tool

Return `ActionResult`, register a `ToolDef`, enforce local policy, add tests.

### New ecosystem validator

Add a policy to `jarvis/core/policies.py`. Do not add ecosystem branches to `Engine`.
Policy evidence must be deterministic and fresh after the latest relevant edit.

### New Agent Skill

Use standard `SKILL.md` frontmatter. Keep procedure in the skill, long details in
`references/`, and organization-specific values in a profile. Never move a
deterministic security/completion invariant into prompt-only skill text.
Use small profile presets for common starting points; use `--install-skill` only
when a built-in/user skill should also become repository-visible to Claude/Copilot.

### New model provider

Implement `LLMProvider`; do not copy filesystem/tool logic into providers.

## Security reasoning checklist

Before adding a capability ask:

- Can model-controlled text influence permission decisions?
- Can this read or transmit credentials?
- Can repository code execute without a user understanding the trust boundary?
- Can a successful old check remain accepted after a new edit?
- Can rollback overwrite unrelated or concurrent user work?
- Is the action bounded by timeout/size/turn limits?

## Definition of done for Jarvis code changes

Run:

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

When installed:

```bash
ruff check .
mypy .
```

Do not weaken runtime checks or tests merely to make a change pass.
