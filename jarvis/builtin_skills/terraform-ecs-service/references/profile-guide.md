# Terraform ECS profile guide

The built-in skill is intentionally module-agnostic. Put organization-specific
facts in `.jarvis/profiles/terraform-ecs-service.json` rather than editing the
built-in skill.

## Minimum useful customization

```json
{
  "module": {
    "source": "git::ssh://git@github.com/acme/terraform-aws-ecs-service.git",
    "ref": "v3.2.1",
    "call_name": "service",
    "input_map": {
      "service_name": "service_name",
      "cluster_arn": "cluster_arn",
      "task_definition_arn": "task_definition_arn",
      "target_group_arn": "target_group_arn"
    }
  },
  "features": {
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

`input_map` maps Jarvis's logical concepts to the *actual* input names exposed by
your module. Add only inputs you know exist. Do not add guessed names just to
make the profile look complete.

## Good separation

Keep these in the profile:

- module source and pinned ref/version;
- exact module input/output names;
- organization defaults and naming conventions;
- feature preferences.

Keep these in the target repository or user request:

- account-specific ARNs;
- subnet/VPC IDs;
- environment-specific schedules;
- secrets;
- application image/tag values.

## Creating the workspace profile

Run:

```bash
jarvis --init-skill-profile terraform-ecs-service -w /path/to/project
```

Then edit:

```text
.jarvis/profiles/terraform-ecs-service.json
```

The profile is automatically attached when the skill is loaded.

## Ownership mapping

Use `ownership` when your module deliberately owns only part of the stack.

- `module`: generated through the reusable module's supported interface.
- `caller`: create/manage this capability in the service repository.
- `existing`: discover/reference an already-managed resource rather than creating it.

This prevents Jarvis from duplicating an ALB target group or autoscaling resource
that your platform module already owns.
