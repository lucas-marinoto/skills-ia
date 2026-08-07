import unittest

from jarvis.config import Config
from jarvis.providers.stackspot import StackSpotClient


class FakeResponse:
    def __init__(self, status_code=200, body=None, headers=None):
        self.status_code = status_code
        self._body = body or {}
        self.headers = headers or {}
        self.text = str(self._body)
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._body


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.agent_payloads = []
        self.auth_calls = 0

    def post(self, url, **kwargs):
        if "/oidc/oauth/token" in url:
            self.auth_calls += 1
            return FakeResponse(body={"access_token": "jwt", "expires_in": 3600})
        self.agent_payloads.append(kwargs["json"])
        return FakeResponse(body={
            "message": '{"status":"done","message":"ok","actions":[]}',
            "conversation_id": "conv-123",
            "tokens": {"user": 10, "enrichment": 2, "output": 4},
        })


class StackSpotProviderTests(unittest.TestCase):
    def test_current_chat_endpoint_and_conversation_reuse(self):
        cfg = Config(
            client_id="id",
            client_key="key",
            realm="realm",
            agent_id="agent",
            api_url="https://genai-inference-app.stackspot.com",
        )
        client = StackSpotClient(cfg)
        fake = FakeSession()
        client._http = fake  # test seam

        client.send_message("first")
        client.send_message("second")

        self.assertEqual(fake.auth_calls, 1)
        first, second = fake.agent_payloads
        self.assertEqual(first["user_prompt"], "first")
        self.assertTrue(first["use_conversation"])
        self.assertNotIn("conversation_id", first)
        self.assertEqual(second["conversation_id"], "conv-123")
        self.assertEqual(client.total_usage["user"], 20)
        self.assertEqual(client.conversation_id, "conv-123")


if __name__ == "__main__":
    unittest.main()
