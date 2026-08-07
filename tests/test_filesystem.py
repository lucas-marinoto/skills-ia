import tempfile
import unittest
from pathlib import Path

from jarvis.toolbox.actions.filesystem import edit_file, read_file, write_file


class FileSystemTests(unittest.TestCase):
    def test_read_file_line_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "x.txt").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
            out = read_file("x.txt", workspace=tmp, start_line=2, end_line=3)
            self.assertTrue(out.success)
            self.assertIn("lines 2-3 of 4", out)
            self.assertIn("two\nthree", out)
            self.assertNotIn("one\n", out)
            self.assertIn("sha256", out.metadata)

    def test_stale_hash_rejects_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "x.txt")
            path.write_text("one\n", encoding="utf-8")
            read = read_file("x.txt", workspace=tmp)
            path.write_text("changed\n", encoding="utf-8")
            result = edit_file(
                "x.txt", old_str="changed", new_str="new",
                expected_sha256=read.metadata["sha256"], workspace=tmp,
            )
            self.assertFalse(result.success)
            self.assertEqual(result.error_code, "stale_file")
            self.assertEqual(path.read_text(encoding="utf-8"), "changed\n")

    def test_write_is_structured(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = write_file("new.txt", "hello", workspace=tmp)
            self.assertTrue(result.success)
            self.assertEqual(result.metadata["size_bytes"], 5)


if __name__ == "__main__":
    unittest.main()
