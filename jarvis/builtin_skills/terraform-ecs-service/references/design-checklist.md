# ECS Terraform design checklist

Use only the sections relevant to the requested architecture.

## Task definition

- CPU/memory compatible with Fargate when Fargate is selected.
- execution role vs task role are distinct where needed.
- container port/protocol and health behavior are explicit.
- secrets are references to managed secret stores, never literal values.
- CloudWatch logging convention is reused when available.

## ECS service

- cluster/service naming follows repository convention.
- desired count and deployment percentages are configurable.
- subnets/security groups come from callers or existing network modules.
- deployment circuit breaker/rollback is considered when supported.

## Target group

- protocol/port/target type are appropriate for ECS networking mode.
- health-check path, matcher, interval and thresholds are intentional.
- service load-balancer mapping references the correct container name/port.

## Step scaling

- scalable target exists with min/max capacity.
- policies have non-overlapping, intentional step adjustments.
- CloudWatch alarms point to the correct policies.
- cooldowns are deliberate rather than copied defaults.

## Scheduled actions

- timezone/cron semantics are clear.
- schedule-specific min/max capacity is configurable.
- schedules do not accidentally conflict with step-scaling expectations.
- environment-specific schedules remain outside reusable shared code when useful.
