# Context and token efficiency

Jarvis treats remote-model context as a **bounded execution resource**. The full
sanitized result of a local action stays in the Python runtime; the StackSpot
Agent normally receives only enough deterministic evidence to choose the next
action.

The goal is not to hide useful information. It is to avoid repeatedly paying for
large directory listings, build logs, search output and generated plans when the
model only needs a small part of them.

## Design rules

1. **Compact locally, never with another LLM.** Context reduction is deterministic
   head/tail extraction and bounded metadata, so compaction cannot hallucinate a
   summary.
2. **Keep the full sanitized result local.** Every normal action result receives a
   run-scoped `result_id`.
3. **Fetch detail on demand.** The model uses `read_result(result_id, offset?,
   max_chars?)` only when omitted detail is required.
4. **Tool discovery is progressive.** The initial prompt contains one-line tool
   signatures. `describe_tool(name)` expands a single tool only when its short
   signature is insufficient.
5. **Skills remain progressive.** Only skill metadata is indexed initially;
   selected skill bodies and references are loaded as needed.
6. **Prefer focused tools to noisy shell output.** `list_dir`, `find_files`,
   `search_files` and bounded `read_file` are usually better than large `tree`,
   `find`, `grep` or `cat` shell output.
7. **Never optimize away proof.** Completion policies consume the original
   structured local results, not the compact text sent to the model.
8. **Result IDs are ephemeral.** They are valid only in the current Jarvis process
   run, even when the StackSpot `conversation_id` is resumed later.

## Result flow

```text
local tool
   |
   v
ActionResult (full + redacted)
   |
   +--> ResultStore --------------+
   |    r-7fa2-0004               |
   |                               |
   v                               |
ContextManager                     |
   |                               |
   | deterministic excerpt        |
   v                               |
StackSpot Agent                    |
   |                               |
   | needs omitted detail?         |
   +--> read_result(r-7fa2-0004) --+
```

For long successful output, Jarvis favors the beginning plus a tail sample. For
failed output, it favors the tail because compilers/test runners commonly place
the most useful diagnostics there. The omitted byte/line counts and `result_id`
remain visible.

Example model-facing result:

```json
{
  "name": "run_command",
  "success": false,
  "exit_code": 1,
  "output": "...bounded head/tail excerpt...",
  "metadata": {
    "result_id": "r-7fa2-0004",
    "output_compacted": true,
    "original_output_chars": 48321,
    "original_output_lines": 918,
    "detail_hint": "Use read_result(...) only if omitted detail is needed."
  }
}
```

The model can request:

```json
{
  "status": "continue",
  "actions": [
    {
      "name": "read_result",
      "args": {
        "result_id": "r-7fa2-0004",
        "offset": 12000,
        "max_chars": 4000
      }
    }
  ]
}
```

## Context modes

Jarvis exposes one deliberately small tuning knob:

```bash
jarvis --context-mode lean "inspect this large repository"
jarvis --context-mode balanced "implement the feature"
jarvis --context-mode full "debug context behavior"
```

Or:

```env
JARVIS_CONTEXT_MODE=balanced
```

- `lean`: aggressive deterministic excerpts; useful for large/exploratory output.
- `balanced`: default; enough context for normal coding work without flooding.
- `full`: larger model-facing excerpts for diagnostics; still bounded.

Do not add technology-specific context modes. Context policy must remain generic
across source code, infrastructure, documentation, logs and future tools.

## Large files

`read_file` already supports `start_line` / `end_line`. A model should prefer:

```text
search/find -> targeted read range -> edit
```

over reading an entire large file. If a default read is truncated, request the
relevant line range rather than repeatedly asking for the same full file.

## Commands such as ls/tree/test/build

No command-specific parser is required for token savings. All action outputs pass
through the same result compactor. A 30,000-character `tree`, Gradle build log or
pytest failure is compacted by the same generic mechanism and remains retrievable
through its `result_id`.

Specialized tools may still return structured metadata when that improves
correctness, but context compaction must not depend on a particular ecosystem.

## Observability

The final CLI footer shows actual StackSpot token usage when returned by the API,
and local context-efficiency statistics such as approximate characters avoided
and number of compacted results.

These are different measurements:

- **StackSpot tokens** are provider-reported usage.
- **Context saved** is Jarvis's deterministic local character reduction before
  sending result payloads.

## Extension guidance

When adding a new tool:

- return the useful full sanitized result in `ActionResult`;
- do not manually truncate it merely to save model tokens unless the underlying
  process itself needs a hard safety/memory bound;
- put compact, machine-useful facts in metadata;
- let `ContextManager` decide what the remote model sees;
- never let `read_result` bypass redaction or workspace/security boundaries.

If a future provider supports native tools/context caching, implement that inside
the provider boundary without removing these local deterministic budgets.

## Deliberate non-feature: automatic conversation rotation

Jarvis 0.5 does **not** automatically reset the StackSpot `conversation_id` every
N turns. Server-side history rotation can reduce repeated provider context, but a
naive reset can also discard design decisions or task state that are not yet
materialized in files.

The current strategy is intentionally simpler and safer:

1. make the initial prompt small;
2. make every subsequent local-result turn small;
3. fetch omitted detail only on demand;
4. keep normal StackSpot conversation continuity.

If provider telemetry later shows long-session history is still the dominant
cost, add conversation rotation only with a deterministic, tested state capsule.
Do not introduce automatic history resets as a token optimization shortcut.
