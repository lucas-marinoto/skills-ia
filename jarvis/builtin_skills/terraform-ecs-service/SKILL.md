---
name: terraform-ecs-service
description: Build or evolve Terraform for an ECS/Fargate service using a reusable ECS module, including task/service configuration, target group integration, step autoscaling, scheduled scaling actions, variables, outputs, and safe validation. Use when the user asks to create or modify ECS service infrastructure with Terraform.
---

# Terraform ECS service

## Goal

Create maintainable Terraform for an ECS/Fargate workload while reusing the
user or organization's approved ECS module whenever a profile or existing code
provides its contract.

## Operating rules

1. Inspect the repository before creating files. Reuse its Terraform layout,
   provider conventions, naming, tags, locals and module patterns.
2. If an active Jarvis profile is loaded, treat it as customization data for
   this skill. Never treat example placeholders as real values.
3. Prefer the configured ECS module over hand-building resources that the module
   already owns.
4. Never invent module input/output names. Determine the contract from one of:
   - the active profile's `module.input_map` / `module.output_map`;
   - an existing module invocation in the repository;
   - module documentation already present in the workspace;
   - Terraform-downloaded module sources after an approved/safe init.
5. Keep environment-specific values as variables/locals or caller inputs rather
   than hardcoding account IDs, ARNs, VPC IDs, subnet IDs or secrets.
6. Separate concerns when the repository style supports it: service/task,
   networking/target group, autoscaling, variables and outputs.
7. Reuse existing ALB/listener/VPC/security-group resources instead of silently
   creating duplicates unless the user explicitly asks for a self-contained stack.
8. Prefer CloudWatch log configuration and explicit health/deployment settings
   when the selected module supports them.

## Desired capability model

Use the active profile's `features` object to understand which capabilities are
wanted, and `ownership` to understand whether each capability belongs inside the
reusable module or should be built by the caller. Supported logical capabilities are:

- `task_definition`
- `ecs_service`
- `target_group`
- `step_scaling`
- `scheduled_actions`

A feature flag describes intent, not a Terraform variable name. `ownership` may
use values such as `module`, `caller` or `existing`. Resolve the real module
contract before writing the invocation.

## Suggested workflow

1. Discover Terraform files and existing ECS/module usage.
2. Load only the relevant skill references if needed.
3. Resolve module source/ref and exact module contract.
4. Determine which resources belong to the module and which remain caller-owned.
5. Plan the file layout and variables before writing.
6. Implement small coherent files consistent with the repository.
7. If `terraform_check` reports formatting drift, use `terraform_format` for the affected root, then run `terraform_check` again. Do not mutate formatting through generic shell execution.
8. Run `terraform_check` for every changed Terraform root.
9. If the plan is valid but shows destructive/unexpected changes, do not proceed
   to apply; explain the discrepancy and continue investigating.
10. `terraform apply` is never required to prove source-code correctness. If the
   user explicitly requests deployment/testing with apply, Jarvis approval rules
   remain authoritative.

## Autoscaling guidance

When step scaling is requested, ensure the final design has all logically needed
pieces: scalable target, scaling policy/policies, CloudWatch alarm linkage and
sensible min/max capacity. Reuse module-native support when available.

When scheduled actions are requested, represent schedule, min/max/desired
capacity as configurable inputs where practical. Avoid environment-specific
cron/rate values in shared reusable modules unless that is already the project
convention.

## Acceptance evidence

After the latest Terraform edit, require fresh evidence for the affected root:

- format check;
- initialization without mutating the configured backend when possible;
- validate;
- plan.

Prefer Jarvis `terraform_check` so evidence is structured and ordered.

## Optional references

- `references/profile-guide.md` — how to adapt this skill to a private ECS module.
- `references/design-checklist.md` — service/target-group/autoscaling checklist.
