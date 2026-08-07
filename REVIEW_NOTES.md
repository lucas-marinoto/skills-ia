# Jarvis implementation review and evolution notes

## Current maturity

Jarvis now has a clear local-agent architecture rather than a prompt wrapper:
remote reasoning, local tool execution, structured evidence, deterministic
completion and explicit safety boundaries.

## Implemented reliability layers

- strict three-state JSON decision protocol (`continue`, `needs_input`, `done`) and repair loop;
- bounded turns/actions and stagnation detection;
- structured `ActionResult` boundary;
- fresh-evidence completion state with sequence tracking;
- policy registry for Terraform/Python/Node/Go/Java;
- per-directory Terraform requirements, tracked `terraform_format`, and structured `terraform_check`;
- real exit-code semantics including Terraform detailed plan code 2;
- current StackSpot Agents API conversation flow;
- retries/backoff and token usage tracking;
- context/output budgeting.

## Implemented safety layers

- filesystem/search workspace containment;
- sensitive credential path blocking;
- outbound secret redaction;
- StackSpot/Jarvis credentials stripped from repository subprocess env;
- infrastructure/risky command approval;
- compound command approval requirement;
- atomic writes;
- optional SHA-256 stale-write protection;
- Jarvis-only change journal and hash-safe rollback, including specialized Terraform mutations/lockfile changes;
- explicit prompt-injection trust boundary in model instructions.

## Engineering/reuse improvements

- reusable validation policies rather than technology branches in Engine;
- project capability detection;
- generic tool result contract;
- `AGENTS.md` canonical AI engineering contract;
- Claude/Copilot context files and explicit Jarvis Constitution;
- architecture/security/validation/development docs;
- installable Python package with `pyproject.toml` and `jarvis` console entry point;
- portable SKILL.md framework with profiles/presets and built-in Terraform ECS skill.

## Current test baseline

Run:

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

The reviewed version currently has **55 unit tests** covering completion freshness,
Terraform spoofing/formatting/lockfile journaling, policy activation, structured
results, secret redaction, stale file edits, rollback safety, `needs_input` protocol
behavior, skills/profiles, provider conversation flow, audit privacy and path containment.

## Next milestones worth doing later

1. **Sandbox runner** — container/VM execution for untrusted repositories.
2. **Trust profiles** — per-workspace command/network/credential policy.
3. **Acceptance-criteria tracker** — explicit task objectives with evidence links.
4. **Long-context compaction** — summarize old turns while preserving decisions.
5. **Streaming UI** — SSE after reliability remains stable.
6. **More built-in Skills** — Jenkins/AWS/GitHub Actions/Kubernetes procedures using the established portable Skill/Profile pattern.
7. **Subagents** — planner/reviewer/tester only when the single-agent loop is
   reliable enough that parallelism does not amplify unsafe behavior.
