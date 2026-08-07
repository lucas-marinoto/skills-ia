import tempfile
import unittest
from pathlib import Path

from jarvis.core.session_store import SessionStore


class SessionStoreTests(unittest.TestCase):
    def test_persists_outside_workspace(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as state:
            store = SessionStore(workspace, state_root=state)
            store.save_conversation_id("abc")
            self.assertEqual(SessionStore(workspace, state_root=state).load_conversation_id(), "abc")
            self.assertEqual(list(Path(workspace).iterdir()), [])
            store.clear()
            self.assertIsNone(store.load_conversation_id())


if __name__ == "__main__":
    unittest.main()
