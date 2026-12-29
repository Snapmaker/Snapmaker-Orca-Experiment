import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/packaging/experiment_plan.py"
with patch.object(sys, "path", [str(SCRIPT.parent), *sys.path]):
    import experiment_plan as plan


class ExperimentPlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "version.inc").write_text('set(Snapmaker_VERSION "2.5.1")\n', encoding="utf-8")
        (self.root / "tags.txt").write_text(
            "v2.5.1-plugin-mcp.10\nv2.5.1-plugin-mcp.9\nv2.5.1-plugin-mcp.020\n"
            "v2.5.0-plugin-mcp.40\nv2.5.1-community.50\nv2.5.1-plugin-mcp.60-rc\n", encoding="utf-8"
        )

    def run_plan(self, *args, branch="feature_plugin-mcp"):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--branch", branch, "--sha", "a" * 40,
             "--date", "20261228", "--tags", "tags.txt", *args],
            cwd=self.root, capture_output=True, text=True,
        )

    def test_registry(self):
        entries = plan.registry()
        for branch, variant in [
            ("feature_plugin-mcp", "MCP_Plugin"), ("feature_community", "Community"),
            ("feature_ai-assistant", "AI_Assistant"), ("feature_mixed-nozzle", "Mixed_Nozzle"),
        ]:
            self.assertEqual(plan.resolve(entries, branch), variant)

    def test_invalid_registry(self):
        path = self.root / "registry.json"
        for data in [
            '{"feature_a":"Alpha","feature_a":"Beta"}',
            '{"feature_a":"MCP_Plugin","feature_b":"mcp_plugin"}',
            '{"main":"Stable"}', '{"feature_a":"Bad Name"}', '{}',
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                path.write_text(data, encoding="utf-8")
                plan.registry(path)

    def test_temporary_variant_must_be_distinct_and_explicit(self):
        entries = plan.registry()
        temporary = self.run_plan("--temporary", "Dev_Test", branch="fix/test")
        self.assertEqual(temporary.returncode, 0, temporary.stderr)
        outputs = dict(line.split("=", 1) for line in temporary.stdout.splitlines())
        self.assertEqual((outputs["variant"], outputs["revision"]), ("Dev_Test", "1"))
        for branch, variant in [
            ("main", "Dev_Test"), ("feature_unknown", "Dev_Test"), ("feature_plugin-mcp", "Dev_Test"),
            ("fix/test", ""), ("fix/test", "mcp_plugin"), ("refs/tags/v2.5.1", "Dev_Test"),
        ]:
            with self.subTest(branch=branch, variant=variant), self.assertRaises(ValueError):
                plan.resolve(entries, branch, variant)

    def test_nightly_and_pre_release_share_next_numeric_revision(self):
        for args in [(), ("--revision", "11", "--base-tag", "v2.5.1")]:
            result = self.run_plan(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            outputs = dict(line.split("=", 1) for line in result.stdout.splitlines())
            files = json.loads(outputs.pop("files"))
            self.assertEqual(outputs, {"variant": "MCP_Plugin", "version": "2.5.1", "revision": "11"})
            self.assertEqual(len(files), 6)
            self.assertEqual(files["MAC_DMG"], "Snapmaker_Orca_Insiders_Mac_universal_V2.5.1_MCP_Plugin_R11.dmg")
        self.assertEqual(plan.next_revision("feature_plugin-mcp", "2.6.0", ["v2.5.1-plugin-mcp.10"]), "1")

    def test_only_the_published_branch_advances_and_previews_do_not_reserve(self):
        tags = self.root / "tags.txt"
        tags.write_text("v2.5.1-plugin-mcp.3\n", encoding="utf-8")

        def expect(branch, variant, number):
            result = self.run_plan(branch=branch)
            self.assertEqual(result.returncode, 0, result.stderr)
            outputs = dict(line.split("=", 1) for line in result.stdout.splitlines())
            self.assertEqual(outputs["revision"], str(number))
            names = json.loads(outputs["files"]).values()
            self.assertEqual(len(names), 6)
            for name in names:
                self.assertIn(f"_V2.5.1_{variant}_R{number}.", name)

        for _ in range(2):  # CI and Nightly only preview.
            expect("feature_plugin-mcp", "MCP_Plugin", 4)
            expect("feature_ai-assistant", "AI_Assistant", 1)
        with tags.open("a", encoding="utf-8") as stream:
            stream.write("v2.5.1-ai-assistant.1\n")
        expect("feature_ai-assistant", "AI_Assistant", 2)
        expect("feature_plugin-mcp", "MCP_Plugin", 4)

    def test_reject_wrong_pre_release_inputs_without_output(self):
        for revision, base in [("10", "v2.5.1"), ("12", "v2.5.1"), ("011", "v2.5.1"), ("11", "v2.5.0"), ("11", ""), ("", "v2.5.1")]:
            with self.subTest(revision=revision, base=base):
                result = self.run_plan("--revision", revision, "--base-tag", base)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
        temporary = self.run_plan("--temporary", "Dev_Test", "--revision", "1", "--base-tag", "v2.5.1", branch="fix/test")
        self.assertNotEqual(temporary.returncode, 0)
        self.assertEqual(temporary.stdout, "")
