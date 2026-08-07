import tempfile
import unittest
from pathlib import Path

from jarvis.core.checkpoint import ChangeJournal
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


class CheckpointTests(unittest.TestCase):
    def test_restores_existing_file_and_removes_created_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp, "a.txt")
            original.write_text("before", encoding="utf-8")
            journal = ChangeJournal(tmp)

            edit = Action("write_file", {"path": "a.txt"})
            journal.before(edit)
            original.write_text("after", encoding="utf-8")
            journal.after(edit, ActionResult("write_file", True, "ok"))

            create = Action("write_file", {"path": "b.txt"})
            journal.before(create)
            Path(tmp, "b.txt").write_text("new", encoding="utf-8")
            journal.after(create, ActionResult("write_file", True, "ok"))

            report = journal.rollback()
            self.assertEqual(original.read_text(encoding="utf-8"), "before")
            self.assertFalse(Path(tmp, "b.txt").exists())
            self.assertIn("a.txt", report.restored)
            self.assertIn("b.txt", report.removed)

    def test_does_not_overwrite_concurrent_manual_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "a.txt")
            path.write_text("before", encoding="utf-8")
            journal = ChangeJournal(tmp)
            action = Action("write_file", {"path": "a.txt"})
            journal.before(action)
            path.write_text("jarvis", encoding="utf-8")
            journal.after(action, ActionResult("write_file", True, "ok"))
            path.write_text("human", encoding="utf-8")

            report = journal.rollback()
            self.assertEqual(path.read_text(encoding="utf-8"), "human")
            self.assertTrue(report.skipped)


if __name__ == "__main__":
    unittest.main()
