import tempfile
import unittest

from jarvis.config import Config
from jarvis.core.engine import Engine, EngineHooks
from jarvis.toolbox.catalog import ActionCatalog


class FakeProvider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self._conversation_id = "test-conv"

    def send_message(self, text):
        return next(self.responses)

    def reset(self):
        self._conversation_id = None

    @property
    def conversation_id(self):
        return self._conversation_id


class FakeCatalog(ActionCatalog):
    def run(self, action):
        if action.name == "run_command" and str(action.params.get("command", "")).startswith("terraform "):
            cmd = str(action.params["command"])
            return f"✓ Exit 0  $ {cmd}\nmocked terraform success"
        return super().run(action)


class EngineTests(unittest.TestCase):
    def test_needs_input_continues_same_run_with_human_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(max_turns=5, stagnation_threshold=3, max_protocol_repairs=3)
            catalog = FakeCatalog(cfg, workspace=tmp)
            seen_questions = []
            llm = FakeProvider([
                '{"status":"needs_input","message":"ambiguous","question":"Which task definition?",'
                '"choices":["task-dev.json","task-prod.json"],"actions":[]}',
                '{"status":"done","message":"used task-prod.json","actions":[]}',
            ])
            hooks = EngineHooks(
                on_input_required=lambda q, c: seen_questions.append((q, c)) or "task-prod.json"
            )
            result = Engine(cfg, llm, catalog, hooks=hooks).run("convert task definition")
            self.assertEqual(result.outcome, "done")
            self.assertEqual(result.final_response, "used task-prod.json")
            self.assertEqual(result.turns_taken, 2)
            self.assertEqual(seen_questions[0][1], ["task-dev.json", "task-prod.json"])

    def test_needs_input_can_pause_for_noninteractive_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(max_turns=5, stagnation_threshold=3, max_protocol_repairs=3)
            catalog = FakeCatalog(cfg, workspace=tmp)
            llm = FakeProvider([
                '{"status":"needs_input","question":"Which file?","choices":[],"actions":[]}'
            ])
            result = Engine(cfg, llm, catalog).run("convert")
            self.assertEqual(result.outcome, "input_required")
            self.assertEqual(result.final_response, "Which file?")

    def test_completion_gate_forces_more_turns(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(max_turns=10, stagnation_threshold=3, max_protocol_repairs=3)
            catalog = FakeCatalog(cfg, workspace=tmp)
            llm = FakeProvider([
                '{"status":"continue","message":"create","actions":['
                '{"name":"write_file","args":{"path":"main.tf","content":"terraform {}"}}]}',
                '{"status":"done","message":"done","actions":[]}',
                '{"status":"continue","message":"fmt","actions":[{"name":"run_command","args":{"command":"terraform fmt -check"}}]}',
                '{"status":"continue","message":"init","actions":[{"name":"run_command","args":{"command":"terraform init -backend=false"}}]}',
                '{"status":"continue","message":"validate","actions":[{"name":"run_command","args":{"command":"terraform validate"}}]}',
                '{"status":"continue","message":"plan","actions":[{"name":"run_command","args":{"command":"terraform plan"}}]}',
                '{"status":"done","message":"verified","actions":[]}',
            ])
            result = Engine(cfg, llm, catalog).run("create terraform")
            self.assertEqual(result.outcome, "done")
            self.assertEqual(result.final_response, "verified")
            self.assertEqual(result.turns_taken, 7)


if __name__ == "__main__":
    unittest.main()
