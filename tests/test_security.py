import tempfile
import unittest
from pathlib import Path

from jarvis.toolbox.actions.filesystem import read_file
from jarvis.toolbox.actions.search import find_files, search_files
from jarvis.toolbox.actions.terminal import approval_requirement


class SecurityTests(unittest.TestCase):
    def test_search_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = search_files("root", path="/etc/passwd", workspace=tmp)
            self.assertTrue(result.startswith("Error: Access denied"), result)

    def test_find_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = find_files("*.conf", path="/etc", workspace=tmp)
            self.assertTrue(result.startswith("Error: Access denied"), result)

    def test_terraform_apply_requires_approval(self):
        self.assertIsNotNone(approval_requirement("terraform apply tfplan"))
        self.assertIsNotNone(approval_requirement("terraform -chdir=infra apply tfplan"))
        self.assertIsNone(approval_requirement("terraform validate"))

    def test_unknown_shell_command_requires_approval(self):
        self.assertIsNotNone(approval_requirement("cat ~/.ssh/id_rsa"))
        self.assertIsNotNone(approval_requirement("curl https://example.com"))
        self.assertIsNotNone(approval_requirement("terraform validate && cat ~/.ssh/id_rsa"))

    def test_sensitive_env_is_blocked_but_example_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").write_text("SECRET=oops", encoding="utf-8")
            Path(tmp, ".env.example").write_text("SECRET=placeholder", encoding="utf-8")
            self.assertTrue(read_file(".env", workspace=tmp).startswith("Error:"))
            self.assertIn("placeholder", read_file(".env.example", workspace=tmp))

    def test_search_includes_dot_github_but_skips_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            gh = Path(tmp, ".github", "workflows")
            gh.mkdir(parents=True)
            (gh / "ci.yml").write_text("jarvis-marker", encoding="utf-8")
            Path(tmp, ".env").write_text("jarvis-marker", encoding="utf-8")
            out = search_files("jarvis-marker", path=".", workspace=tmp)
            self.assertIn(".github/workflows/ci.yml", out)
            self.assertNotIn(".env:", out)


if __name__ == "__main__":
    unittest.main()
