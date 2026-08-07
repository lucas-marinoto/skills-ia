import unittest

from jarvis.core.protocol import ProtocolError, parse_model_response


class ProtocolTests(unittest.TestCase):
    def test_multiple_actions(self):
        decision = parse_model_response(
            '{"status":"continue","message":"x","actions":['
            '{"name":"write_file","args":{"path":"main.tf","content":"x"}},'
            '{"name":"write_file","args":{"path":"variables.tf","content":"y"}}]}'
        )
        self.assertEqual(decision.status, "continue")
        self.assertEqual([a.name for a in decision.actions], ["write_file", "write_file"])
        self.assertEqual(decision.actions[1].params["path"], "variables.tf")

    def test_plain_prose_is_not_completion(self):
        with self.assertRaises(ProtocolError):
            parse_model_response("Everything looks good!")

    def test_done_is_explicit(self):
        decision = parse_model_response('{"status":"done","message":"verified","actions":[]}')
        self.assertEqual(decision.status, "done")

    def test_needs_input_is_explicit(self):
        decision = parse_model_response(
            '{"status":"needs_input","message":"ambiguous","question":"Which file?",'
            '"choices":["task-dev.json","task-prod.json"],"actions":[]}'
        )
        self.assertEqual(decision.status, "needs_input")
        self.assertEqual(decision.question, "Which file?")
        self.assertEqual(decision.choices[1], "task-prod.json")

    def test_needs_input_requires_question_and_no_actions(self):
        with self.assertRaises(ProtocolError):
            parse_model_response('{"status":"needs_input","message":"x","actions":[]}')
        with self.assertRaises(ProtocolError):
            parse_model_response(
                '{"status":"needs_input","question":"Which?","actions":[{"name":"list_dir","args":{}}]}'
            )

    def test_legacy_action_is_supported(self):
        decision = parse_model_response('<action>{"name":"read_file","path":"x"}</action>')
        self.assertEqual(decision.status, "continue")
        self.assertEqual(decision.actions[0].name, "read_file")


if __name__ == "__main__":
    unittest.main()
