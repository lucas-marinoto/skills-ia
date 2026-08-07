# Agent Skills in Jarvis

Jarvis supports portable Agent Skills using the standard directory pattern:

```text
<skills-root>/<skill-name>/SKILL.md
```

A skill teaches the reasoning model **how to perform a specialized workflow**.
It does not receive local permissions and cannot override the Jarvis
Constitution, approval policy or deterministic completion requirements.

## Why Skills + Profiles

Keep reusable procedure and local customization separate:

```text
Skill
  = workflow + decision rules + validation + references

Profile
  = module source/ref + exact input names + org defaults + conventions
```

This avoids copying an ECS skill for every application/environment.

## Discovery locations

Jarvis searches in this order; the first skill name wins:

1. `<workspace>/.claude/skills/`
2. `<workspace>/.agents/skills/`
3. `<workspace>/.github/skills/`
4. `<workspace>/.jarvis/skills/`
5. `~/.jarvis/skills/`
6. Jarvis built-in skills

The default scaffold location is `.claude/skills/` because it is directly
useful to Claude Code and is also supported by GitHub Copilot. Jarvis still
accepts the neutral `.agents/skills` and other common locations so existing
skills can be reused instead of copied.

For safety, skills discovered inside the current workspace are marked
**explicit-only**: the remote model cannot auto-load repository-controlled skill
instructions. Select them with `/skill-name` or `--skill`. Built-in and
user-global `~/.jarvis/skills` entries are eligible for model-selected loading.

## Progressive disclosure

Jarvis puts only skill names/descriptions into the initial model prompt. The
model loads the full skill only when relevant using:

```json
{"name":"use_skill","args":{"name":"terraform-ecs-service"}}
```

A skill can keep larger material under `references/`. The model reads an
individual file only when needed:

```json
{
  "name": "read_skill_resource",
  "args": {
    "name": "terraform-ecs-service",
    "resource": "references/profile-guide.md"
  }
}
```

This keeps context smaller and makes skills easier to maintain.

## Skill format

Minimum portable skill:

```text
.claude/skills/jenkins-pipeline/
└── SKILL.md
```

```markdown
---
name: jenkins-pipeline
description: Create and modify Jenkins pipelines using organization standards. Use when the user asks about Jenkinsfile, Jenkins stages, Shared Libraries or CI/CD pipelines.
---

# Jenkins pipeline

## Workflow

1. Inspect the existing pipeline and repository conventions.
2. Reuse approved shared components.
3. Make the smallest coherent change.
4. Validate syntax/tests after the latest edit.
```

Use lowercase kebab-case names. Make the description specific because agents
use it to decide whether a skill is relevant.

## Create a skill

```bash
jarvis -w /path/to/project --init-skill jenkins-pipeline
```

This creates:

```text
.claude/skills/jenkins-pipeline/
├── SKILL.md
├── profile.example.json
└── references/
    └── README.md
```

Then edit the scaffold. You can also ask Jarvis to use the built-in
`/authoring-agent-skills` skill to help author it.

## Install a ready-made skill into a project

Jarvis built-ins do not need to be copied for Jarvis itself. Copy one only when
you want the repository to expose the same `SKILL.md` to Claude Code and GitHub
Copilot as well:

```bash
jarvis -w /path/to/project --install-skill terraform-ecs-service
```

Jarvis copies the complete, contained skill into:

```text
.claude/skills/terraform-ecs-service/
```

After that, the workspace copy takes precedence. Treat it like project code:
review changes and avoid silently diverging it from a newer built-in version.

## Use a skill

Automatic selection is available because Jarvis exposes the metadata to the
reasoning model. For deterministic user intent, explicitly select it:

```bash
jarvis --skill terraform-ecs-service "create the ECS Terraform infrastructure"
```

or in the task text:

```text
/terraform-ecs-service create an ECS service with target group and autoscaling
```

## Skill profiles

A profile customizes a reusable skill without forking its instructions.
Workspace profiles live at:

```text
.jarvis/profiles/<skill-name>.json
```

User-global profiles may live at:

```text
~/.jarvis/profiles/<skill-name>.json
```

Workspace config takes precedence.

If a skill ships `profile.example.json`, create an editable workspace copy:

```bash
jarvis -w /path/to/project --init-skill-profile terraform-ecs-service
```

Skills may also ship small named profile presets. They are convenience starting
points, not separate procedures. For the ECS skill:

```bash
jarvis -w /path/to/project \
  --init-skill-profile terraform-ecs-service \
  --profile-preset full-autoscaling
```

`jarvis --show-skill terraform-ecs-service` lists available presets.

Then edit:

```text
.jarvis/profiles/terraform-ecs-service.json
```

Profiles are sent to the model when the skill is loaded, so **never put secrets
in them**.

## Built-in Terraform ECS skill

Jarvis ships `/terraform-ecs-service` for Terraform ECS/Fargate workflows. It
covers the logical design of:

- task definition;
- ECS service;
- target group integration;
- step autoscaling;
- scheduled scaling actions;
- variables/outputs;
- fresh `fmt -> init -> validate -> plan` evidence.

It is deliberately module-agnostic. Configure your private/reusable ECS module
through the profile rather than changing Jarvis source.

Three presets provide simple starting points:

| Preset | Capabilities enabled |
| --- | --- |
| `minimal-service` | task definition + ECS service |
| `with-target-group` | service + target group |
| `full-autoscaling` | service + target group + step scaling + scheduled actions |

Presets intentionally contain placeholder module coordinates. Copy one, then
replace `module.source`, `module.ref`, `input_map` and `output_map` with the
real contract of your module.

Example customization:

```json
{
  "module": {
    "source": "git::ssh://git@github.com/my-org/terraform-aws-ecs-service.git",
    "ref": "v3.2.1",
    "call_name": "service",
    "input_map": {
      "service_name": "service_name",
      "cluster_arn": "cluster_arn",
      "task_definition_arn": "task_definition_arn",
      "target_group_arn": "target_group_arn",
      "min_capacity": "min_capacity",
      "max_capacity": "max_capacity"
    }
  },
  "features": {
    "task_definition": true,
    "ecs_service": true,
    "target_group": true,
    "step_scaling": true,
    "scheduled_actions": true
  },
  "ownership": {
    "task_definition": "module",
    "ecs_service": "module",
    "target_group": "caller",
    "step_scaling": "caller",
    "scheduled_actions": "caller"
  }
}
```

`input_map` maps a logical capability to the **real variable name exposed by
your module**. Jarvis is instructed not to invent missing module inputs.

The `ownership` map answers a different question: **where is each capability
implemented?** Valid values are:

- `module` — the reusable module owns the Terraform resource/behavior;
- `caller` — the current service stack should create it around the module;
- `existing` — Jarvis should integrate with an already-existing capability.

This is useful when your ECS module creates the task definition/service but the
application repository owns its target group or autoscaling resources.

## What belongs where

### `AGENTS.md`

Always-on architecture, security, completion and engineering rules.

### `SKILL.md`

Task-specific procedure, decision rules and validation workflow.

### `references/`

Long module contracts, examples, API docs and domain details loaded only when
needed.

### `.jarvis/profiles/*.json`

Organization/user-specific module configuration, defaults and conventions.

### Runtime policies/tools

Deterministic enforcement. If something must *always* be safe or proven, put it
in Python policy/tooling, not only in a skill prompt.

## Authoring checklist

- `SKILL.md` has `name` + a concrete `description` frontmatter.
- Main skill body stays concise and procedural.
- Large details move to one-hop `references/` files.
- No credentials/account secrets are stored.
- Profile contains customization rather than cloned skill prose.
- Workflow says how to validate the latest edit.
- Failure/recovery behavior is explicit for critical operations.
- The skill never claims it can override local permissions or completion rules.
- At least a few realistic prompts are used to test skill selection and behavior.
