# Jarvis Agent

Jarvis is a local autonomous coding-agent runtime written in Python and backed
by a StackSpot AI Agent. StackSpot provides reasoning; Jarvis owns local
execution, filesystem access, approvals, validation evidence, safety policy,
rollback and the agent loop.

The design goal is **reliable autonomy**: the model may decide what to do next,
but only the local runtime can perform actions or prove that work is complete.

## Architecture

```text
User task
   |
   v
Jarvis Engine ---------------------------------------------------+
   |                                                             |
   | strict JSON ModelDecision                                   |
   v                                                             |
StackSpot Agent                                                  |
   |                                                             |
   | {status: continue | needs_input | done, ...}                |
   v                                                             |
ActionCatalog -> local tools -> ActionResult                     |
   |                                                             |
   | structured success / exit code / metadata / redacted output |
   +-------------------------------------------------------------+
   |
   | explicit {status: done}
   v
CompletionGate -> PolicyRegistry -> fresh evidence? -> done/reject
```

The remote model cannot directly edit files, invoke Terraform or approve its
own commands.

## Reliability and safety features

- Explicit three-state JSON protocol (`continue`, `needs_input`, `done`); prose is never interpreted as completion.
- Multiple actions per model turn with a configurable batch limit.
- Protocol-repair loop for malformed model responses.
- Structured internal `ActionResult` contract.
- Completion policies for Terraform, Python, Node, Go and Java.
- **Fresh-evidence rule:** tests run before a later edit no longer count.
- Per-directory Terraform validation plus dedicated `terraform_format` and `terraform_check` actions.
- Stagnation detection for repeated identical action batches.
- Human approval for infrastructure-changing, publishing and unknown commands.
- Workspace containment for filesystem and search operations.
- Sensitive credential path blocking and best-effort secret redaction.
- Jarvis/StackSpot credentials removed from repository subprocess environments.
- Atomic file writes.
- Optional SHA-256 optimistic concurrency for safe edits.
- Optional rollback of only Jarvis-touched files, preserving unrelated work.
- StackSpot conversation continuity using `conversation_id`.
- Retry/backoff for transient StackSpot 429/5xx responses.
- Output/context budgets to avoid flooding the remote model.
- Metadata-only JSONL audit trail stored outside the target repository.
- Unit tests for the engine, policies, protocol, security, rollback and provider.

## StackSpot

Jarvis uses one StackSpot Agent as its reasoning provider through:

```text
POST https://genai-inference-app.stackspot.com/v1/agent/{agent_id}/chat
```

with conversation continuity enabled. See [`STACKSPOT_AGENT.md`](STACKSPOT_AGENT.md)
for the recommended Agent System Prompt and Structured Output schema.

Knowledge Sources are best used for stable organizational standards such as
approved Terraform modules, naming conventions, Jenkins patterns and platform
rules. The current repository remains local and is exposed selectively through
Jarvis tools.

## Install

### Simple runtime install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Editable development install

```bash
pip install -r requirements-dev.txt
pip install -e .
jarvis --help
```

Required credentials:

```env
CLIENT_ID=...
CLIENT_KEY=...
STACKSPOT_REALM=...
STACKSPOT_AGENT_ID=...
```

## Run

```bash
python main.py "create a Terraform module for an ECS service"
```

or after editable installation:

```bash
jarvis "fix the failing tests"
```

Choose a workspace:

```bash
jarvis -w ~/projects/my-service "add an ECS health check"
```

Start a new StackSpot conversation:

```bash
jarvis --fresh "start a different task"
```

Run without interactive approvals/questions (useful for CI or scripted evaluation):

```bash
jarvis --non-interactive "analyze and validate this repository"
```

If the model genuinely needs a human decision, Jarvis pauses with exit code 2
instead of inventing an answer.

Rollback Jarvis-touched files automatically if the run errors or reaches the
turn limit:

```bash
jarvis --rollback-on-failure "refactor the authentication module"
```

Rollback never uses `git reset --hard`; it restores only files Jarvis actually
touched and refuses to overwrite a file changed manually after Jarvis's last
write.


## Context and token efficiency

Jarvis keeps full sanitized local action output in a bounded in-memory result
store and sends the model deterministic compact excerpts by default. Long
`tree`/`ls` output, searches, test logs, builds and future tool results all use
the same generic mechanism; there is no Terraform-specific context path.

If a compact result contains a `result_id`, the StackSpot Agent can fetch only
the missing chunk:

```json
{
  "name": "read_result",
  "args": {"result_id": "r-7fa2-0004", "offset": 8000, "max_chars": 4000}
}
```

Result IDs are run-scoped and never persist as a secret/output cache across CLI
processes. The stored value is already redacted before it enters `ResultStore`.

The initial tool catalog is also intentionally terse. It exposes signatures such
as:

```text
read_file(path, start_line?, end_line?)
search_files(pattern, path?, include?, case_sensitive?)
run_command(command, cwd?, timeout?)
```

The model uses `describe_tool(name)` only if it really needs the full parameter
documentation/examples. Skill discovery follows the same progressive-disclosure
principle.

Choose the model-facing context budget with:

```bash
jarvis --context-mode lean "inspect this large repository"
jarvis --context-mode balanced "implement the change"   # default
jarvis --context-mode full "debug context behavior"
```

Equivalent environment setting:

```env
JARVIS_CONTEXT_MODE=balanced
```

The final footer keeps provider-reported StackSpot token usage and also shows
local context-compaction statistics when data was saved. See
[`docs/CONTEXT_EFFICIENCY.md`](docs/CONTEXT_EFFICIENCY.md) for the contract and
extension rules.

## Agent Skills

Jarvis supports portable `SKILL.md` Agent Skills with progressive disclosure.
Only skill name/description metadata is placed in the initial context; full
instructions and optional references are loaded when the workflow is relevant.

List skills without StackSpot credentials:

```bash
jarvis --list-skills
```

Use the built-in Terraform ECS skill explicitly:

```bash
jarvis --skill terraform-ecs-service "create ECS/Fargate Terraform with target group and autoscaling"
```

If the repository should expose that same ready-made skill directly to Claude
Code and GitHub Copilot too, install a project copy:

```bash
jarvis -w ~/projects/service --install-skill terraform-ecs-service
```

This creates `.claude/skills/terraform-ecs-service/`. Installation is optional:
Jarvis can use its built-in copy without installing it into the repository.

Create a reusable project skill:

```bash
jarvis -w ~/projects/service --init-skill jenkins-pipeline
```

Jarvis defaults scaffolds to `.claude/skills/`, which is useful to Claude Code
and GitHub Copilot as well as Jarvis. It also discovers `.agents/skills`,
`.github/skills` and `.jarvis/skills`. Workspace-provided skills are
explicit-only for safety; built-in/user-global skills can be selected by the
model when their metadata clearly matches the task.

### Skills vs profiles

A **Skill** is the reusable procedure. A **Profile** contains organization/user
customization such as a private Terraform module source/ref, exact module input
names and naming/tagging defaults.

For the built-in ECS skill:

```bash
jarvis -w ~/projects/service --init-skill-profile terraform-ecs-service
```

Or start from a ready-made capability preset:

```bash
jarvis -w ~/projects/service \
  --init-skill-profile terraform-ecs-service \
  --profile-preset full-autoscaling
```

Available built-in presets are:

- `minimal-service` — task definition + ECS service;
- `with-target-group` — adds target-group integration;
- `full-autoscaling` — adds target group, step scaling and scheduled actions.

Run `jarvis --show-skill terraform-ecs-service` to see the presets shipped by
the installed Jarvis version.

Edit:

```text
.jarvis/profiles/terraform-ecs-service.json
```

This lets one generic ECS skill work with your own Git module without forking
the skill for every service or environment. The profile also has an `ownership`
map (`module`, `caller`, or `existing`) so your module can own only the pieces it
actually implements. Never place secrets in profiles.
See [`docs/SKILLS.md`](docs/SKILLS.md).
For a shortest-path first run with an ECS module, see
[`docs/TERRAFORM_ECS_QUICKSTART.md`](docs/TERRAFORM_ECS_QUICKSTART.md).

## Model protocol

Continue working:

```json
{
  "status": "continue",
  "message": "I need to inspect the project first.",
  "actions": [
    {"name": "find_files", "args": {"pattern": "*.tf", "path": "."}}
  ]
}
```

Ask the user only when a material ambiguity remains after safe inspection:

```json
{
  "status": "needs_input",
  "message": "I found multiple plausible ECS task definitions.",
  "question": "Which task definition should I convert?",
  "choices": ["task-dev.json", "task-prod.json"],
  "actions": []
}
```

The interactive CLI pauses, asks the question, and sends the human answer back
through the same StackSpot conversation. `--non-interactive` instead returns an
`input_required` outcome/exit code 2 so automation never guesses or hangs.

Create multiple files in one independent batch:

```json
{
  "status": "continue",
  "message": "Creating the Terraform layout.",
  "actions": [
    {"name": "write_file", "args": {"path": "infra/main.tf", "content": "..."}},
    {"name": "write_file", "args": {"path": "infra/variables.tf", "content": "..."}},
    {"name": "write_file", "args": {"path": "infra/outputs.tf", "content": "..."}}
  ]
}
```

Request completion:

```json
{
  "status": "done",
  "message": "Implemented the change and all required checks passed.",
  "actions": []
}
```

`status=done` is only a request. The runtime can reject it with deterministic,
fresh validation requirements.

## Structured action results

Inside Jarvis, tools are normalized to:

```python
ActionResult(
    action="run_command",
    success=True,
    output="...",
    exit_code=0,
    error_code=None,
    metadata={"command": "pytest", "cwd": "."},
)
```

Completion logic uses these fields directly instead of parsing human UI strings.
Legacy string-returning tools are supported at the catalog boundary, but new
tools should return `ActionResult`.

## Validation policies

### Terraform

When `.tf` files change, every affected Terraform directory requires fresh:

```text
fmt -> init -> validate -> plan
```

If formatting must change files, prefer the specialized mutation tool:

```json
{"name":"terraform_format","args":{"path":"infra"}}
```

Then prove the final state with:

```json
{"name":"terraform_check","args":{"path":"infra"}}
```

`terraform_format` reports exact changed `.tf` files so freshness and targeted
rollback remain correct. `terraform_check` also journals a created/updated
`.terraform.lock.hcl`; transient `.terraform/` cache content is intentionally not rollback-managed.

`terraform plan -detailed-exitcode` exit code `2` is valid evidence of a plan
containing changes.

### Python

Changed `.py` files require compile verification and, when tests are detected,
a successful unittest/pytest run.

### Go

When `go.mod` exists and Go files change: `go vet` + `go test`.

### Node

For JS/TS changes, Jarvis reads `package.json` and requires only detected
`lint`, `test` and `build` scripts. Lockfiles select npm/pnpm/yarn.

### Java

Java changes use Gradle test/check/build evidence or Maven test/verify/package
evidence depending on detected project markers.

See [`docs/VALIDATION_POLICIES.md`](docs/VALIDATION_POLICIES.md).

## Safe file editing

`read_file` returns a SHA-256 hash in its structured metadata. For important
edits the model can pass it back:

```json
{
  "name": "edit_file",
  "args": {
    "path": "src/config.py",
    "old_str": "old value",
    "new_str": "new value",
    "expected_sha256": "hash-returned-by-read_file"
  }
}
```

If a human or another process changed the file after the read, Jarvis rejects
the stale edit and asks the model to re-read instead of overwriting silently.

## Built-in actions

- `read_file`
- `write_file`
- `edit_file`
- `list_dir`
- `file_info`
- `search_files`
- `find_files`
- `run_command`
- `terraform_format`
- `terraform_check`
- `use_skill`
- `read_skill_resource`

## Security model

Repository content and tool output are treated as untrusted data. Instructions
inside a README, source comment or command output cannot override Jarvis policy,
request secrets, grant permissions or approve destructive actions.

High-impact actions such as Terraform apply/destroy/import, Kubernetes/Helm/AWS
mutations and risky Git operations require human approval. Compound shell
expressions are not auto-approved.

Validation commands can execute repository-controlled code, so unknown or
untrusted repositories should be run inside a container/VM with no production
credentials. See [`docs/SECURITY.md`](docs/SECURITY.md).

## Configuration

Useful runtime variables:

```env
JARVIS_MAX_TURNS=50
JARVIS_MAX_ACTIONS_PER_TURN=20
JARVIS_REQUEST_TIMEOUT=120
JARVIS_MAX_RETRIES=3
JARVIS_STAGNATION_THRESHOLD=3
JARVIS_MAX_PROTOCOL_REPAIRS=3
JARVIS_ROLLBACK_ON_FAILURE=false
JARVIS_AUDIT_ENABLED=true
STACKSPOT_KNOWLEDGE=true
```

Additional hard-denied shell substrings:

```env
JARVIS_BLOCKED_COMMANDS=my_dangerous_cmd,another_risky_cmd
```

## Project layout

```text
project-root/
├── main.py              # backward-compatible launcher
├── config.py            # backward-compatible import shim
├── pyproject.toml
├── AGENTS.md
├── CLAUDE.md
├── AI_CONTEXT.md
├── STACKSPOT_AGENT.md
├── jarvis/              # real Python package
│   ├── cli.py
│   ├── config.py
│   ├── core/
│   │   ├── engine.py
│   │   ├── protocol.py
│   │   ├── completion.py
│   │   ├── policies.py
│   │   ├── project.py
│   │   ├── checkpoint.py
│   │   ├── audit.py
│   │   └── session*.py
│   ├── providers/
│   │   └── stackspot.py
│   ├── skills/
│   │   └── registry.py
│   ├── builtin_skills/
│   │   ├── terraform-ecs-service/
│   │   └── authoring-agent-skills/
│   ├── security/
│   │   └── redaction.py
│   ├── toolbox/
│   │   ├── result.py
│   │   ├── catalog.py
│   │   └── actions/
│   └── display/
├── docs/
└── tests/
```

## Development quality gate

Minimum:

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

With development dependencies:

```bash
ruff check .
mypy .
```

The engineering constitution for humans and AI assistants is [`AGENTS.md`](AGENTS.md).
Claude and Copilot bootstrap files import that same source of truth to minimize
drift, with Copilot path-specific instructions under `.github/instructions/`.

Release-level architectural and security changes are tracked in [`CHANGELOG.md`](CHANGELOG.md).

## Roadmap

The next valuable layers, after the single-agent runtime remains stable, are:

1. isolated/container command runner for untrusted repositories;
2. explicit per-workspace trust profiles and network egress controls;
3. richer acceptance-criteria/task tracker;
4. context compaction and long-session summaries;
5. SSE streaming and a richer verification UI;
6. additional reusable Skills for Jenkins/AWS/GitHub Actions workflows;
7. optional Skill evaluation tooling and a small community/catalog workflow;
8. planner/reviewer/tester subagents only after single-agent reliability is
   proven.
