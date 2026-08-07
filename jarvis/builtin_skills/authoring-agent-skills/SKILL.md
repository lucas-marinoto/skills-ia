---
name: authoring-agent-skills
description: Create or improve portable SKILL.md agent skills for Jarvis, Claude Code, and GitHub Copilot, with concise discovery metadata, progressive disclosure, optional references, profiles, safety constraints, and testable workflows. Use when the user asks to create, package, customize, or review an agent skill.
---

# Authoring portable agent skills

## Goal

Create a small task-focused skill that can be discovered by multiple coding
agents and by Jarvis without duplicating global engineering rules.

## Rules

1. Put always-on engineering/security rules in `AGENTS.md`, not in every skill.
2. Use a dedicated directory with an uppercase `SKILL.md`.
3. Keep frontmatter minimal: `name` and a specific `description` explaining both
   what the skill does and when it should be selected.
4. Keep SKILL.md focused on workflow and decision rules. Move long module/API
   contracts to `references/` and load them only when needed.
5. Put environment/company customization in a Jarvis profile when possible;
   avoid forking the procedural skill for each environment.
6. Prefer deterministic scripts/tools for deterministic checks, but never make a
   skill script bypass Jarvis approvals or filesystem/security boundaries.
7. Include explicit validation and failure/recovery steps for critical workflows.
8. Never place credentials in skills, examples, profiles or references.

## Portable project location

Prefer `.claude/skills/<skill-name>/SKILL.md` when the same repository should be
usable by Claude Code, GitHub Copilot and Jarvis. Jarvis also discovers
`.agents/skills`, `.github/skills` and `.jarvis/skills`.

## Suggested layout

```text
.claude/skills/my-skill/
├── SKILL.md
├── profile.example.json
└── references/
    └── README.md
```

## Quality check

Before finishing a new skill, verify that:

- its name is lowercase kebab-case and <=64 characters;
- description contains concrete trigger terms;
- the main workflow is concise;
- optional references are at most one hop from SKILL.md;
- customization is separated from reusable procedure;
- safety and validation are explicit;
- examples use placeholders rather than real secrets/accounts.
