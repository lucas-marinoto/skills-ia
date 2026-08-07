---
applyTo: "jarvis/skills/**,jarvis/builtin_skills/**,docs/SKILLS.md"
---

# Agent Skill implementation


Preserve compatibility with standard `SKILL.md` frontmatter (`name` and
`description`). Keep skill discovery metadata small, load bodies/references only
on demand, keep profiles separate from reusable procedures, and never let a
skill bypass runtime security or completion policy.

Prefer a few profile presets for common starting configurations over duplicated
skills. Keep presets secret-free, JSON-object based, and subordinate to the
workspace profile once copied.
