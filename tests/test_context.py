import json
import tempfile
import unittest

from jarvis.config import Config
from jarvis.core.context import ContextBudget, ContextManager, compact_text
from jarvis.core.engine import Engine
from jarvis.core.instructions import build_initial_prompt, build_result_message
from jarvis.toolbox.catalog import ActionCatalog, ToolDef
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


class CapturingProvider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.messages = []
        self._conversation_id = "ctx-conv"

    def send_message(self, text):
        self.messages.append(text)
        return next(self.responses)

    def reset(self):
        self._conversation_id = None

    @property
    def conversation_id(self):
        return self._conversation_id


class ContextTests(unittest.TestCase):
    def test_context_modes_are_predictably_bounded(self):
        lean = ContextBudget.for_mode("lean")
        balanced = ContextBudget.for_mode("balanced")
        full = ContextBudget.for_mode("full")
        self.assertLess(lean.per_result_chars, balanced.per_result_chars)
        self.assertLess(balanced.per_result_chars, full.per_result_chars)

    def test_compaction_preserves_head_and_error_tail_without_summarizing(self):
        text = "HEADER\n" + ("middle-line\n" * 1000) + "FATAL: useful diagnostic at the end\n"
        compacted, changed = compact_text(text, limit=1200, success=False)
        self.assertTrue(changed)
        self.assertIn("HEADER", compacted)
        self.assertIn("FATAL: useful diagnostic", compacted)
        self.assertIn("Jarvis compacted", compacted)
        self.assertLessEqual(len(compacted), 1200)

    def test_result_store_allows_on_demand_chunk_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = ActionCatalog(Config(), workspace=tmp)
            catalog.register(ToolDef(
                name="big_output",
                description="Return a long deterministic result.",
                fn=lambda **_: ActionResult("big_output", True, "A" * 20_000),
            ))
            result = catalog.run(Action("big_output", {}))
            result_id = result.metadata["result_id"]
            self.assertRegex(result_id, r"^r-[0-9a-f]{4}-0001$")

            chunk = catalog.run(Action("read_result", {"result_id": result_id, "offset": 7500, "max_chars": 1000}))
            self.assertTrue(chunk.success)
            self.assertIn("chars 7500-8500 of 20000", chunk.output)
            self.assertEqual(chunk.metadata["next_offset"], 8500)

    def test_small_model_result_does_not_pay_result_id_overhead(self):
        ctx = ContextManager("balanced")
        result = ActionResult("list_dir", True, "a.py\nb.py", metadata={"result_id": "r-a1b2-0001"})
        payload = json.loads(build_result_message([result], ctx))["results"][0]
        self.assertNotIn("result_id", payload.get("metadata", {}))
        self.assertNotIn("output_compacted", payload.get("metadata", {}))

    def test_compact_model_result_keeps_result_id_and_fetch_hint(self):
        ctx = ContextManager("lean")
        result = ActionResult(
            "run_command", True, "line\n" * 5000,
            exit_code=0, metadata={"result_id": "r-a1b2-0042", "command": "tree"},
        )
        message = build_result_message([result], ctx)
        payload = json.loads(message)
        item = payload["results"][0]
        self.assertTrue(item["metadata"]["output_compacted"])
        self.assertEqual(item["metadata"]["result_id"], "r-a1b2-0042")
        self.assertIn("read_result", item["metadata"]["detail_hint"])
        self.assertLess(len(item["output"]), len(result.output))

    def test_initial_prompt_uses_compact_tool_signatures(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = ActionCatalog(Config(), workspace=tmp)
            prompt = build_initial_prompt(catalog, "inspect repository")
            self.assertIn("AVAILABLE ACTIONS (compact signatures)", prompt)
            self.assertIn("read_file(path, start_line?, end_line?)", prompt)
            self.assertIn("describe_tool", prompt)
            self.assertNotIn("Parameters:\n- path (required)", prompt)

    def test_describe_tool_expands_only_requested_definition(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = ActionCatalog(Config(), workspace=tmp)
            result = catalog.run(Action("describe_tool", {"name": "read_file"}))
            self.assertTrue(result.success)
            self.assertIn("Tool: read_file", result.output)
            self.assertIn("Parameters:", result.output)
            self.assertIn("start_line", result.output)

    def test_engine_compacts_big_output_and_model_can_fetch_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(max_turns=5, context_mode="lean")
            catalog = ActionCatalog(cfg, workspace=tmp)
            catalog.register(ToolDef(
                name="big_output",
                description="Return long line-oriented output.",
                fn=lambda **_: ActionResult("big_output", True, "item\n" * 8000),
            ))
            class AdaptiveProvider:
                def __init__(self):
                    self.messages = []
                    self.calls = 0
                    self._conversation_id = "ctx-conv"

                def send_message(self, text):
                    self.messages.append(text)
                    self.calls += 1
                    if self.calls == 1:
                        return '{"status":"continue","actions":[{"name":"big_output","args":{}}]}'
                    if self.calls == 2:
                        payload = json.loads(text)
                        result_id = payload["results"][0]["metadata"]["result_id"]
                        return json.dumps({
                            "status": "continue",
                            "actions": [{
                                "name": "read_result",
                                "args": {"result_id": result_id, "offset": 5000, "max_chars": 1200},
                            }],
                        })
                    return '{"status":"done","message":"inspected enough","actions":[]}'

                def reset(self):
                    self._conversation_id = None

                @property
                def conversation_id(self):
                    return self._conversation_id

            provider = AdaptiveProvider()
            result = Engine(cfg, provider, catalog).run("inspect a large generated listing")
            self.assertEqual(result.outcome, "done")
            self.assertEqual(len(provider.messages), 3)
            self.assertIn('"output_compacted": true', provider.messages[1])
            self.assertRegex(provider.messages[1], r'"result_id": "r-[0-9a-f]{4}-0001"')
            self.assertLess(len(provider.messages[1]), 5000)
            self.assertIn("chars 5000-6200", provider.messages[2])
            self.assertGreater(result.context_stats["chars_saved"], 0)

    def test_full_result_store_contains_redacted_output_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(client_key="do-not-leak-this-value")
            catalog = ActionCatalog(cfg, workspace=tmp)
            catalog.register(ToolDef(
                name="secretish",
                description="Return a value that must be redacted.",
                fn=lambda **_: ActionResult("secretish", True, "token=do-not-leak-this-value"),
            ))
            result = catalog.run(Action("secretish", {}))
            stored = catalog.run(Action("read_result", {"result_id": result.metadata["result_id"]}))
            self.assertNotIn("do-not-leak-this-value", stored.output)
            self.assertIn("[REDACTED]", stored.output)


if __name__ == "__main__":
    unittest.main()
