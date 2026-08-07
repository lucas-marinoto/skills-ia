# Development guide

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Or install editable with the CLI entry point:

```bash
pip install -e .
jarvis --help
```

## Quality loop

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
ruff check .
mypy .
```

The first two are dependency-free beyond the runtime requirements and are the
minimum required checks.

## Adding a tool

1. Implement the tool under `jarvis/toolbox/actions/`.
2. Return `ActionResult` with stable metadata/error codes.
3. Keep workspace/security checks local and deterministic.
4. Register it in `ActionCatalog` with parameter descriptions.
5. Add tests for success and rejection/failure.
6. Update README/context when it changes the agent contract.

## Adding a provider

Providers translate Jarvis messages to/from one model API. They must not know
how files, shell commands or completion work.

## Adding a completion policy

See `docs/VALIDATION_POLICIES.md`. Prefer a small policy over adding technology
branches to `Engine`.

## Review checklist

- Does the change introduce a new side effect?
- Can repository-controlled text influence a permission decision?
- Can a secret reach model output/logs?
- Is stale evidence possible?
- Could a failure be silently treated as success?
- Does rollback preserve unrelated user work?
- Is the new behavior testable without a real StackSpot account?
