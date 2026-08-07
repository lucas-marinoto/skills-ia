import tempfile
import unittest
from pathlib import Path

from jarvis.core.completion import CompletionGate, ExecutionState
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult


def command_result(command: str, code: int = 0, cwd: str = ".") -> ActionResult:
    success = code == 0
    return ActionResult(
        "run_command",
        success,
        "OK" if success else "failed",
        exit_code=code,
        metadata={"command": command, "cwd": cwd},
    )


class CompletionTests(unittest.TestCase):
    def test_terraform_requires_all_checks_for_changed_directory(self):
        state = ExecutionState()
        state.record(Action("write_file", {"path": "infra/main.tf"}), ActionResult("write_file", True, "wrote"))
        gate = CompletionGate().evaluate(state)
        self.assertFalse(gate.accepted)
        self.assertIn("terraform validate [infra]", gate.missing)
        self.assertIn("terraform plan [infra]", gate.missing)

    def test_terraform_passes_with_evidence_in_same_directory(self):
        state = ExecutionState(changed_files={"infra/main.tf"})
        for command in [
            "terraform fmt -check",
            "terraform init -backend=false",
            "terraform validate",
            "terraform plan",
        ]:
            state.record(Action("run_command", {"command": command, "cwd": "infra"}), command_result(command, cwd="infra"))
        self.assertTrue(CompletionGate().evaluate(state).accepted)

    def test_detailed_plan_exit_two_counts_as_success(self):
        state = ExecutionState(changed_files={"main.tf"})
        for command in ["terraform fmt", "terraform init", "terraform validate"]:
            state.record(Action("run_command", {"command": command}), command_result(command))
        cmd = "terraform plan -detailed-exitcode"
        state.record(Action("run_command", {"command": cmd}), command_result(cmd, code=2))
        self.assertTrue(CompletionGate().evaluate(state).accepted)

    def test_echo_cannot_spoof_terraform_validation(self):
        state = ExecutionState(changed_files={"main.tf"})
        for word in ["fmt", "init", "validate", "plan"]:
            cmd = f"echo terraform {word}"
            state.record(Action("run_command", {"command": cmd}), command_result(cmd))
        self.assertFalse(CompletionGate().evaluate(state).accepted)

    def test_shell_chain_cannot_spoof_terraform_exit(self):
        state = ExecutionState(changed_files={"main.tf"})
        for word in ["fmt", "init", "validate", "plan"]:
            cmd = f"terraform {word}; true"
            state.record(Action("run_command", {"command": cmd}), command_result(cmd))
        self.assertFalse(CompletionGate().evaluate(state).accepted)

    def test_old_validation_becomes_stale_after_new_edit(self):
        state = ExecutionState()
        state.record(Action("write_file", {"path": "main.tf"}), ActionResult("write_file", True, "wrote"))
        for cmd in ["terraform fmt", "terraform init", "terraform validate", "terraform plan"]:
            state.record(Action("run_command", {"command": cmd}), command_result(cmd))
        self.assertTrue(CompletionGate().evaluate(state).accepted)

        state.record(Action("edit_file", {"path": "main.tf"}), ActionResult("edit_file", True, "edited"))
        gate = CompletionGate().evaluate(state)
        self.assertFalse(gate.accepted)
        self.assertIn("terraform validate", gate.missing)

    def test_terraform_check_supplies_structured_evidence(self):
        state = ExecutionState()
        state.record(Action("write_file", {"path": "infra/main.tf"}), ActionResult("write_file", True, "wrote"))
        checks = []
        for sub, code in [("fmt", 0), ("init", 0), ("validate", 0), ("plan", 2)]:
            checks.append({
                "command": f"terraform {sub}" + (" -detailed-exitcode" if sub == "plan" else ""),
                "subcommand": sub,
                "exit_code": code,
                "success": code in (0, 2),
                "output": "ok",
            })
        state.record(
            Action("terraform_check", {"path": "infra"}),
            ActionResult("terraform_check", True, "passed", metadata={"path": "infra", "checks": checks}),
        )
        self.assertTrue(CompletionGate().evaluate(state).accepted)

    def test_python_policy_requires_fresh_compile_and_tests_when_tests_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "tests").mkdir()
            Path(tmp, "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            state = ExecutionState()
            state.record(Action("write_file", {"path": "app.py"}), ActionResult("write_file", True, "wrote"))
            gate = CompletionGate(tmp).evaluate(state)
            self.assertIn("python compile", gate.missing)
            self.assertIn("python tests", gate.missing)
            c1 = "python -m compileall -q ."
            c2 = "python -m unittest discover -s tests -v"
            state.record(Action("run_command", {"command": c1}), command_result(c1))
            state.record(Action("run_command", {"command": c2}), command_result(c2))
            self.assertTrue(CompletionGate(tmp).evaluate(state).accepted)

    def test_node_policy_finds_nested_monorepo_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            frontend = Path(tmp, "apps", "web")
            (frontend / "src").mkdir(parents=True)
            (frontend / "package.json").write_text(
                '{"scripts":{"lint":"eslint .","test":"vitest","build":"vite build"}}',
                encoding="utf-8",
            )
            state = ExecutionState()
            state.record(
                Action("write_file", {"path": "apps/web/src/app.ts"}),
                ActionResult("write_file", True, "wrote"),
            )
            gate = CompletionGate(tmp).evaluate(state)
            self.assertIn("node lint [apps/web]", gate.missing)
            self.assertIn("node test [apps/web]", gate.missing)
            self.assertIn("node build [apps/web]", gate.missing)

            for cmd in ["npm run lint", "npm test", "npm run build"]:
                state.record(
                    Action("run_command", {"command": cmd, "cwd": "apps/web"}),
                    command_result(cmd, cwd="apps/web"),
                )
            self.assertTrue(CompletionGate(tmp).evaluate(state).accepted)


if __name__ == "__main__":
    unittest.main()
