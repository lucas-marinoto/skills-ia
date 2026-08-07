# Completion and validation policies

Jarvis does not equate "the model says done" with completion.

## Fresh evidence rule

Every successful command has a sequence number. Every changed file stores the
sequence of its latest modification. Evidence satisfies a policy only when it
was produced after the latest relevant modification.

Example:

```text
edit app.py       sequence 1
pytest PASS       sequence 2
edit app.py       sequence 3
status=done       -> REJECT (pytest is stale)
pytest PASS       sequence 4
status=done       -> ACCEPT if all other policies pass
```

## Current policies

### Terraform

For every directory containing changed `.tf` files:

- fmt
- init
- validate
- plan

Use `terraform_format` when formatting must mutate `.tf` files; it reports exact
changed files for freshness/rollback. Then prefer `terraform_check` for proof. It
uses direct subprocess execution and returns fmt-check/init/validate/plan as
structured metadata. Plan exit code 2 with `-detailed-exitcode` is valid evidence.
`terraform_check` tracks `.terraform.lock.hcl` changes caused by init while
ignoring transient `.terraform/` cache directories.

### Python

For changed `.py` files:

- `python -m compileall -q .`
- tests when a `tests/` directory or pytest marker exists (`unittest` or pytest)

### Go

When `go.mod` exists and `.go` files changed:

- `go vet`
- `go test`

### Node

When `package.json` exists and JS/TS files changed, require only scripts that
actually exist in `package.json` among:

- lint
- test
- build

The package manager is inferred from lockfiles.

### Java

For `.java` changes:

- Gradle projects: test/check/build evidence
- Maven projects: test/verify/package evidence

## Adding a policy

Keep activation, matching and freshness deterministic. Add tests for:

- activation;
- successful evidence;
- failed evidence;
- stale evidence after a later edit;
- common spoofing/compound-command cases when relevant.
