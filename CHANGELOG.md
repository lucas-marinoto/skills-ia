# Changelog

All notable Jarvis runtime changes should be recorded here. Keep entries focused
on externally visible behavior, architecture contracts, security boundaries and
migration concerns rather than implementation trivia.

## 0.5.0 - 2026-08-07

### Added

- generic deterministic `ContextManager` with `lean`, `balanced` and `full` model-context budgets;
- bounded run-local `ResultStore` that retains full **sanitized** action output;
- run-scoped `result_id` values plus `read_result` for bounded on-demand retrieval of omitted output;
- progressive `describe_tool` action so full tool parameter/examples are loaded only when needed;
- CLI `--context-mode` override and environment configuration for context budgets/result-store bounds;
- local context-efficiency statistics in the final CLI footer alongside provider-reported StackSpot tokens;
- `docs/CONTEXT_EFFICIENCY.md` plus matching Constitution/Claude/Copilot engineering guidance.

### Changed

- initial Jarvis prompt now uses compact one-line action signatures instead of full tool documentation;
- default Skill metadata index and preloaded Skill/Profile context use explicit context budgets;
- all model-facing action results now pass through one technology-agnostic head/tail compactor;
- failed outputs preserve proportionally more tail diagnostics while successful listings preserve more leading context;
- task-pin cadence defaults to every 8 model turns instead of a larger repeated prompt footprint;
- Jarvis package version advanced to 0.5.0 and Constitution to 1.1.

### Security / reliability

- full result storage occurs only **after** outbound secret redaction;
- completion/security continue to consume original structured local evidence, never compact prompt text;
- result IDs are deliberately process-run scoped to prevent stale result references when a StackSpot conversation is resumed;
- context compaction performs no LLM-generated summarization and therefore cannot invent evidence;
- context policy remains generic across code, infrastructure, docs, search, builds and future tools.

## 0.4.0 - 2026-08-07

### Added

- first-class `needs_input` model-decision state with focused question + optional choices;
- interactive Engine hook/terminal prompt that resumes the same StackSpot conversation after a human answer;
- `--non-interactive` mode that never prompts and returns an input-required outcome instead of guessing;
- dedicated `terraform_format` action that runs bounded `terraform fmt` and reports exact changed `.tf` files;
- source-aware mutation journaling for specialized tools, including Terraform formatting;
- `.terraform.lock.hcl` change tracking around `terraform_check`/`terraform init`.

### Changed

- Jarvis protocol is now explicitly three-state: `continue`, `needs_input`, `done`;
- generic `run_command` refuses mutating `terraform fmt` and directs the model to `terraform_format`;
- Terraform actions were extracted from generic terminal execution into a focused `actions/terraform.py` module with shared subprocess primitives in `actions/process.py`;
- ExecutionState consumes structured `metadata.changed_files` so specialized actions participate in fresh-evidence completion;
- StackSpot Structured Output guidance, README, Constitution, Claude/Copilot context and Terraform skill docs reflect the new protocol/tooling;
- Jarvis package version advanced to 0.4.0.

### Security / reliability

- Terraform formatting can no longer silently mutate source outside Jarvis mutation tracking;
- targeted rollback now restores only `.tf` files actually changed by `terraform_format`;
- lockfile creation/update from Terraform init is journaled while transient `.terraform/` cache content remains intentionally unmanaged;
- material ambiguity can be escalated to the user rather than guessed by the model.

## 0.3.0 - 2026-08-07

### Added

- explicit **Jarvis Constitution** in `AGENTS.md` with precedence and non-negotiable invariants;
- thin Claude Code and GitHub Copilot bootstrap files that reference the same canonical rules;
- Copilot path-specific instruction files for security-sensitive code, skills and tests;
- portable `SKILL.md` discovery across `.claude/skills`, `.agents/skills`, `.github/skills`, `.jarvis/skills`, user and built-in locations;
- progressive `use_skill` and `read_skill_resource` actions;
- workspace/user Skill profiles separated from reusable Skill procedures;
- CLI helpers to list/show/scaffold skills and initialize workspace profiles without StackSpot credentials;
- optional installation of ready-made built-in/user skills into `.claude/skills` for shared Jarvis/Claude/Copilot discovery;
- built-in `terraform-ecs-service` skill for ECS/Fargate, target group, step scaling and scheduled actions;
- ECS profile presets for `minimal-service`, `with-target-group` and `full-autoscaling` starting points;
- built-in `authoring-agent-skills` skill for creating portable Claude/Copilot/Jarvis skills;
- `docs/SKILLS.md` with authoring, compatibility and Terraform module-profile guidance.

### Changed

- initial model context now exposes compact skill metadata and loads full domain guidance only on demand;
- Jarvis package version advanced to 0.3.0;
- README/architecture/AI context now distinguish Constitution, Skills, Profiles, tools and deterministic policies.

### Security

- skill resources are path-contained to their own skill directory;
- skill installation/profile templates reject escaping symlinks, oversized files and malformed profile objects;
- repository-controlled workspace skills are explicit-only unless the user selects them;
- skills are explicitly subordinate to user intent, the Jarvis Constitution and runtime security/completion policy;
- example profiles are never automatically treated as active infrastructure configuration.

## 0.2.0 - 2026-08-07

### Added

- installable `jarvis` Python package and console entry point;
- structured `ActionResult` contract for local tool execution;
- deterministic completion policies for Terraform, Python, Node, Go and Java;
- fresh-evidence sequencing so verification becomes stale after relevant edits;
- monorepo-aware project-root detection for Node, Go, Gradle and Maven;
- dedicated structured `terraform_check` action;
- atomic writes and optional SHA-256 optimistic concurrency checks;
- Jarvis-only change journal with concurrency-safe rollback;
- outbound secret redaction and child-process credential stripping;
- metadata-only JSONL audit trail outside the target repository;
- bounded action batches and model-result context budgets;
- `AGENTS.md`, Claude/Copilot guidance and architecture/security/development docs;
- expanded test coverage for security, rollback, completion, protocol and provider behavior.

### Changed

- StackSpot integration uses the current Agents API conversation flow;
- model responses use an explicit JSON decision protocol;
- completion requires explicit `status=done` plus local deterministic proof;
- file/search operations consistently enforce workspace containment;
- state-changing or unknown shell/infrastructure operations require human approval;
- runtime modules live under the `jarvis/` package while top-level launch/import shims remain compatible.

### Security

- repository/tool output is explicitly treated as untrusted prompt data;
- sensitive credential paths are blocked from model-facing filesystem reads;
- compound shell commands cannot inherit auto-approval from a safe prefix;
- rollback refuses to overwrite concurrent manual changes;
- audit events omit source contents, prompts/responses and command output.

## Maintenance rule

Future AI-assisted changes must update this file when they alter public CLI
behavior, the model/tool protocol, security policy, completion semantics,
provider integration or architectural boundaries.
