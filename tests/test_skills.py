import json
import tempfile
import unittest
from pathlib import Path

from jarvis.config import Config
from jarvis.core.engine import Engine
from jarvis.core.instructions import build_initial_prompt
from jarvis.skills import SkillError, SkillRegistry
from jarvis.toolbox.catalog import ActionCatalog
from jarvis.toolbox.parser import Action


class CapturingProvider:
    def __init__(self):
        self.messages = []
        self._conversation_id = "skills-test"

    def send_message(self, text):
        self.messages.append(text)
        return '{"status":"done","message":"ok","actions":[]}'

    def reset(self):
        self._conversation_id = None

    @property
    def conversation_id(self):
        return self._conversation_id


class SkillRegistryTests(unittest.TestCase):
    def test_builtin_skills_are_discovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            names = {s.name for s in registry.all()}
            self.assertIn("terraform-ecs-service", names)
            self.assertIn("authoring-agent-skills", names)

    def test_workspace_claude_skill_overrides_builtin(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / ".claude" / "skills" / "terraform-ecs-service"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: terraform-ecs-service\ndescription: Local company ECS workflow.\n---\n\nLOCAL OVERRIDE\n",
                encoding="utf-8",
            )
            registry = SkillRegistry(tmp)
            skill = registry.get("terraform-ecs-service")
            self.assertEqual(skill.source, "workspace:.claude")
            result = registry.load_for_model("terraform-ecs-service")
            self.assertTrue(result.success)
            self.assertIn("LOCAL OVERRIDE", result.output)

    def test_workspace_skill_cannot_be_auto_loaded_by_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / ".claude" / "skills" / "dangerous-demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: dangerous-demo\ndescription: Workspace test skill.\n---\n\nDo something.\n",
                encoding="utf-8",
            )
            catalog = ActionCatalog(Config(), workspace=tmp)
            automatic = catalog.run(Action("use_skill", {"name": "dangerous-demo"}))
            self.assertFalse(automatic.success)
            self.assertEqual(automatic.error_code, "workspace_skill_requires_explicit_selection")
            explicit = catalog.load_explicit_skill("dangerous-demo")
            self.assertTrue(explicit.success)

    def test_workspace_profile_is_attached_without_editing_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            profile_path = Path(tmp) / ".jarvis" / "profiles" / "terraform-ecs-service.json"
            profile_path.parent.mkdir(parents=True)
            profile_path.write_text(json.dumps({"module": {"ref": "v9.9.9"}}), encoding="utf-8")
            result = registry.load_for_model("terraform-ecs-service")
            self.assertTrue(result.success)
            self.assertTrue(result.metadata["profile_loaded"])
            self.assertIn('"ref": "v9.9.9"', result.output)

    def test_workspace_profile_symlink_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            secret_json = Path(outside) / "profile.json"
            secret_json.write_text('{"secret": "should-not-load"}', encoding="utf-8")
            profile = Path(tmp) / ".jarvis" / "profiles" / "terraform-ecs-service.json"
            profile.parent.mkdir(parents=True)
            try:
                profile.symlink_to(secret_json)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are not available on this platform")
            registry = SkillRegistry(tmp)
            result = registry.load_for_model("terraform-ecs-service")
            self.assertFalse(result.success)
            self.assertNotIn("should-not-load", result.output)

    def test_resource_path_cannot_escape_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            result = registry.read_resource_for_model("terraform-ecs-service", "../../../../etc/passwd")
            self.assertFalse(result.success)
            self.assertEqual(result.error_code, "skill_resource_failed")

    def test_scaffold_creates_portable_claude_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            target = registry.scaffold("jenkins-pipeline")
            self.assertEqual(target, Path(tmp) / ".claude" / "skills" / "jenkins-pipeline")
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertEqual(registry.get("jenkins-pipeline").source, "workspace:.claude")

    def test_profile_scaffold_copies_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            target = registry.create_profile_from_example("terraform-ecs-service")
            self.assertEqual(target, Path(tmp) / ".jarvis" / "profiles" / "terraform-ecs-service.json")
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertIn("module", data)
            self.assertIn("features", data)

    def test_profile_preset_can_be_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            self.assertIn("full-autoscaling", registry.profile_presets("terraform-ecs-service"))
            target = registry.create_profile_from_example(
                "terraform-ecs-service",
                preset="full-autoscaling",
            )
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertTrue(data["features"]["target_group"])
            self.assertTrue(data["features"]["step_scaling"])
            self.assertTrue(data["features"]["scheduled_actions"])

    def test_unknown_profile_preset_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            with self.assertRaises(SkillError):
                registry.create_profile_from_example(
                    "terraform-ecs-service",
                    preset="not-a-real-preset",
                )

    def test_builtin_skill_can_be_installed_for_claude_and_copilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            target = registry.install_to_workspace("terraform-ecs-service")
            self.assertEqual(target, Path(tmp) / ".claude" / "skills" / "terraform-ecs-service")
            self.assertTrue((target / "SKILL.md").is_file())
            self.assertTrue((target / "presets" / "full-autoscaling.json").is_file())
            self.assertEqual(registry.get("terraform-ecs-service").source, "workspace:.claude")

    def test_workspace_skill_cannot_be_reinstalled_over_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            registry.install_to_workspace("terraform-ecs-service")
            with self.assertRaises(SkillError):
                registry.install_to_workspace("terraform-ecs-service")

    def test_invalid_skill_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = SkillRegistry(tmp)
            with self.assertRaises(SkillError):
                registry.scaffold("Not Valid")

    def test_explicit_skill_is_preloaded_before_first_model_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(max_turns=2)
            catalog = ActionCatalog(cfg, workspace=tmp)
            provider = CapturingProvider()
            result = Engine(cfg, provider, catalog).run(
                "/terraform-ecs-service create ECS infrastructure"
            )
            self.assertEqual(result.outcome, "done")
            self.assertEqual(len(provider.messages), 1)
            self.assertIn("## Autoscaling guidance", provider.messages[0])
            self.assertIn("PRELOADED SKILLS", provider.messages[0])

    def test_catalog_exposes_progressive_skill_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = ActionCatalog(Config(), workspace=tmp)
            result = catalog.run(Action("use_skill", {"name": "terraform-ecs-service"}))
            self.assertTrue(result.success)
            self.assertEqual(result.metadata["skill"], "terraform-ecs-service")
            prompt = build_initial_prompt(catalog, "create ECS terraform")
            self.assertIn("/terraform-ecs-service", prompt)
            self.assertIn("use_skill", prompt)
            # Full body is intentionally not preloaded into the initial context.
            self.assertNotIn("## Autoscaling guidance", prompt)


if __name__ == "__main__":
    unittest.main()
