import os
import unittest
from unittest.mock import patch

from jarvis.security.redaction import redact_text
from jarvis.toolbox.result import ActionResult, normalize_result


class ResultAndRedactionTests(unittest.TestCase):
    def test_legacy_string_normalizes_to_structured_result(self):
        result = normalize_result("x", "Error: boom")
        self.assertFalse(result.success)
        self.assertEqual(result.error_code, None)
        self.assertEqual(result.action, "x")

    def test_model_payload_contains_exit_code_and_metadata(self):
        result = ActionResult("run_command", True, "ok", exit_code=0, metadata={"command": "pytest"})
        payload = result.to_model_dict()
        self.assertEqual(payload["exit_code"], 0)
        self.assertEqual(payload["metadata"]["command"], "pytest")

    def test_known_secret_value_is_redacted(self):
        with patch.dict(os.environ, {"CLIENT_KEY": "super-secret-value-123"}, clear=False):
            self.assertNotIn("super-secret-value-123", redact_text("token super-secret-value-123"))

    def test_placeholder_is_not_needlessly_redacted(self):
        text = "password=placeholder"
        self.assertEqual(redact_text(text), text)


if __name__ == "__main__":
    unittest.main()
