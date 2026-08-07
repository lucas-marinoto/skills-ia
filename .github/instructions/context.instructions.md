---
applyTo: "jarvis/core/context.py,jarvis/core/instructions.py,jarvis/toolbox/result_store.py,jarvis/toolbox/catalog.py"
---

# Context-efficiency code

Preserve deterministic local compaction: full sanitized action output stays local,
model-facing excerpts are bounded, and omitted detail is fetched explicitly by
run-scoped `result_id`. Do not introduce LLM-generated summaries into this layer.
Do not make context policy technology-specific. Completion/security logic must
continue consuming full structured local evidence rather than compact prompt text.
Add tests for any change to compaction, result retrieval or tool-catalog disclosure.
