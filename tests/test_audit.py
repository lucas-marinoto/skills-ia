import json
import tempfile
import unittest
from pathlib import Path

from jarvis.core.audit import AuditLog
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


class AuditTests(unittest.TestCase):
    def test_audit_omits_file_content_and_command_output(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as state:
            log = AuditLog(tmp, root=state)
            action = Action("write_file", {"path": "x.py", "content": "SUPER SECRET SOURCE"})
            log.action_requested(action)
            log.action_result(action, ActionResult("write_file", True, "full output should not be logged"), 0.1)
            lines = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
            serialized = json.dumps(lines)
            self.assertNotIn("SUPER SECRET SOURCE", serialized)
            self.assertNotIn("full output should not be logged", serialized)
            self.assertIn("<omitted:", serialized)


if __name__ == "__main__":
    unittest.main()
