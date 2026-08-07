# Terraform ECS Skill — Quickstart

Use this path when you want Jarvis to create or evolve an ECS/Fargate stack with
an approved reusable Terraform module without teaching the module contract in
every prompt.

## 1. Inspect the ready-made skill

```bash
jarvis --show-skill terraform-ecs-service
```

Jarvis ships three profile starting points:

- `minimal-service`
- `with-target-group`
- `full-autoscaling`

For a service + task definition + target group + step scaling + scheduled
actions, start with `full-autoscaling`.

## 2. Create the project profile

From the application/infrastructure repository:

```bash
jarvis -w . \
  --init-skill-profile terraform-ecs-service \
  --profile-preset full-autoscaling
```

This creates:

```text
.jarvis/profiles/terraform-ecs-service.json
```

The profile is configuration, not executable code. Never put AWS credentials,
tokens, passwords or secret values in it.

## 3. Point it at the real module contract

Edit the profile and replace placeholders with the actual module source/ref and
known input/output names:

```json
{
  "module": {
    "source": "git::ssh://git@github.com/my-org/terraform-aws-ecs-service.git",
    "ref": "v3.2.1",
    "call_name": "ecs_service",
    "input_map": {
      "service_name": "name",
      "cluster_arn": "cluster_arn",
      "task_definition_arn": "task_definition_arn",
      "target_group_arn": "target_group_arn",
      "min_capacity": "autoscaling_min_capacity",
      "max_capacity": "autoscaling_max_capacity"
    },
    "output_map": {
      "service_name": "service_name",
      "service_arn": "service_arn"
    }
  }
}
```

The left side is Jarvis's logical vocabulary. The right side is the exact
variable/output name in your module. Do not add mappings that you have not
verified exist.

If the module contract is already documented or used in the repository, Jarvis
should inspect that first. A safe Terraform init may also make downloaded module
sources available for inspection.

## 4. Say who owns each capability

Use `ownership` to avoid creating the same infrastructure twice:

```json
{
  "ownership": {
    "task_definition": "module",
    "ecs_service": "module",
    "target_group": "caller",
    "step_scaling": "caller",
    "scheduled_actions": "caller"
  }
}
```

Values mean:

- `module`: use the reusable module's supported interface;
- `caller`: create the resource in the service repository around the module;
- `existing`: discover/reference infrastructure already managed elsewhere.

For example, if your module already creates target groups, switch
`target_group` to `module` and map its real inputs/outputs instead of letting the
caller create another target group.

## 5. Run the task

```bash
jarvis -w . --skill terraform-ecs-service \
  "Create the Terraform for this service using our ECS module. Include target group, step autoscaling and scheduled scaling actions. Follow the existing repository conventions and validate everything."
```

The skill guides reasoning. Local Jarvis tools still own filesystem access,
command execution, approvals and deterministic completion.

For changed Terraform roots Jarvis requires fresh validation evidence. If
formatting needs to modify files it uses `terraform_format`, then proves the
final source state with the structured `terraform_check` sequence:

```text
fmt -> init -> validate -> plan
```

`terraform apply` is not automatically required to call source-code work
complete. If you explicitly request an apply, the normal approval policy still
applies.

## 6. Optional: expose the same skill to Claude Code and Copilot

If you also want other coding agents working in this repository to discover the
same workflow:

```bash
jarvis -w . --install-skill terraform-ecs-service
```

That creates:

```text
.claude/skills/terraform-ecs-service/
```

The project now owns that copy, so review future changes to it like normal
source code. The workspace copy also takes precedence over Jarvis's built-in
copy.

## Recommended repository layout

A simple arrangement is:

```text
repo/
├── AGENTS.md                         # optional project-specific standing rules
├── .claude/
│   └── skills/                       # optional portable installed/custom skills
├── .jarvis/
│   └── profiles/
│       └── terraform-ecs-service.json
└── infra/
    └── ... Terraform managed by the repository ...
```

Keep the reusable procedure in the Skill and module/company-specific values in
the Profile. Do not create one Skill per environment unless the actual workflow
is materially different.
