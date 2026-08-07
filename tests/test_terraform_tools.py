import os
import stat
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core.checkpoint import ChangeJournal
from jarvis.core.completion import CompletionGate, ExecutionState
from jarvis.toolbox.actions.terminal import approval_requirement, run_command
from jarvis.toolbox.actions.terraform import terraform_check, terraform_format
from jarvis.toolbox.parser import Action


class TerraformToolTests(unittest.TestCase):
    def _fake_terraform(self, root: str) -> Path:
        bin_dir = Path(root, "bin")
        bin_dir.mkdir()
        script = bin_dir / "terraform"
        script.write_text(textwrap.dedent("""\
            #!/usr/bin/env python3
            import pathlib, sys
            args = sys.argv[1:]
            cmd = next((a for a in args if not a.startswith('-')), '')
            if cmd == 'fmt':
                for p in pathlib.Path('.').glob('*.tf'):
                    p.write_text(p.read_text().replace('  =', ' ='))
                sys.exit(0)
            if cmd == 'init':
                pathlib.Path('.terraform.lock.hcl').write_text('# generated lockfile\\n')
                sys.exit(0)
            if cmd == 'plan':
                sys.exit(2)
            sys.exit(0)
        """), encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        return bin_dir

    def test_terraform_format_reports_changed_files_and_requires_fresh_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            infra = Path(tmp, "infra")
            infra.mkdir()
            tf = infra / "main.tf"
            tf.write_text('x  = 1\n', encoding='utf-8')
            bin_dir = self._fake_terraform(tmp)
            with patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}):
                result = terraform_format(path="infra", workspace=tmp)
            self.assertTrue(result.success, result.output)
            self.assertEqual(result.metadata["changed_files"], ["infra/main.tf"])

            state = ExecutionState()
            state.record(Action("terraform_format", {"path": "infra"}), result)
            gate = CompletionGate(tmp).evaluate(state)
            self.assertFalse(gate.accepted)
            self.assertIn("terraform validate [infra]", gate.missing)

    def test_journal_rolls_back_terraform_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            infra = Path(tmp, "infra")
            infra.mkdir()
            tf = infra / "main.tf"
            tf.write_text('x  = 1\n', encoding='utf-8')
            original = tf.read_text(encoding='utf-8')
            bin_dir = self._fake_terraform(tmp)
            action = Action("terraform_format", {"path": "infra"})
            journal = ChangeJournal(tmp)
            journal.before(action)
            with patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}):
                result = terraform_format(path="infra", workspace=tmp)
            journal.after(action, result)
            self.assertIn("infra/main.tf", journal.touched_files)
            report = journal.rollback()
            self.assertIn("infra/main.tf", report.restored)
            self.assertEqual(tf.read_text(encoding='utf-8'), original)

    def test_terraform_check_journals_generated_lockfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            infra = Path(tmp, "infra")
            infra.mkdir()
            (infra / "main.tf").write_text('x = 1\n', encoding='utf-8')
            bin_dir = self._fake_terraform(tmp)
            action = Action("terraform_check", {"path": "infra"})
            journal = ChangeJournal(tmp)
            journal.before(action)
            with patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}):
                result = terraform_check(path="infra", workspace=tmp)
            journal.after(action, result)
            self.assertTrue(result.success)
            self.assertEqual(result.metadata["changed_files"], ["infra/.terraform.lock.hcl"])
            self.assertIn("infra/.terraform.lock.hcl", journal.touched_files)
            report = journal.rollback()
            self.assertIn("infra/.terraform.lock.hcl", report.removed)
            self.assertFalse((infra / ".terraform.lock.hcl").exists())

    def test_mutating_terraform_fmt_is_redirected_to_specialized_tool(self):
        self.assertIsNotNone(approval_requirement("terraform fmt"))
        result = run_command("terraform fmt", workspace=".")
        self.assertFalse(result.success)
        self.assertEqual(result.error_code, "use_specialized_tool")
        self.assertEqual(result.metadata["recommended_action"], "terraform_format")
        self.assertIsNone(approval_requirement("terraform fmt -check"))


if __name__ == "__main__":
    unittest.main()
