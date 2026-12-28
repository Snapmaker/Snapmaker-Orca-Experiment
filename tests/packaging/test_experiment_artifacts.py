import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/packaging/experiment_artifacts.py"
DMG = "Snapmaker_Orca_Insiders_Mac_universal_V2.5.0_MCP_Plugin_R1.dmg"
ZIP = "Snapmaker_Orca_Insiders_Windows_x64_portable_V2.5.0_MCP_Plugin_R1.zip"
START = "2026-12-28T03:00:00Z"
PLAN = "2026-12-28T01:00:00Z"
EARLIER = "2026-12-28T02:00:00Z"


def artifact(name, number):
    return {"name": name, "id": number, "expired": False, "created_at": START,
            "digest": "sha256:" + hashlib.sha256(name.encode()).hexdigest()}


class ExperimentArtifactsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "manifest.json"
        self.dist = self.root / "dist"
        self.dist.mkdir()
        self.env = dict(os.environ, FILES=json.dumps({"MAC_DMG": DMG, "WIN_PORTABLE": ZIP}),
                        ATTEMPT_START=START, SOURCE_BRANCH="feature_plugin-mcp", SOURCE_SHA="a" * 40,
                        BUILD_DATE="20261228", VERSION="2.5.0", VARIANT="MCP_Plugin", REVISION="1",
                        GITHUB_RUN_ID="200", GITHUB_RUN_ATTEMPT="2", GITHUB_SHA="b" * 40)
        self.dmg, self.zip = artifact(DMG, 20), artifact(ZIP, 10)
        self.sums = self.dist / "SHA256SUMS"
        lines = []
        for name in (DMG, ZIP):
            (self.dist / name).write_bytes(name.encode())
            lines.append(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n")
        self.sums.write_text("".join(lines), encoding="ascii")

    def run_helper(self, mode, *items):
        pages = [{"artifacts": [item]} for item in items]
        (self.root / "artifacts.json").write_text(json.dumps(pages), encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), mode, "artifacts.json"],
                              cwd=self.root, env=self.env, capture_output=True, text=True)

    def test_select_across_pages_and_allow_partial(self):
        other = artifact(DMG.replace("MCP_Plugin", "Community"), 40)
        result = self.run_helper("select", self.dmg, other, self.zip, artifact("checksums", 30))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "ids=10,20\n")
        self.assertEqual(self.run_helper("select", self.zip).stdout, "ids=10\n")

    def test_retry_mac_reuses_five_successful_packages_from_the_same_plan(self):
        files = {"MAC_DMG": DMG, "WIN_PORTABLE": ZIP, "WIN_INSTALLER": "windows.exe",
                 "APPIMAGE_NAME": "ubuntu.AppImage", "FLATPAK_X86_64": "x64.flatpak", "FLATPAK_AARCH64": "arm.flatpak"}
        self.env.update(FILES=json.dumps(files), PLAN_START=PLAN)
        previous = [dict(artifact(name, i), created_at=EARLIER) for i, name in enumerate(list(files.values())[1:], 1)]
        result = self.run_helper("select", *previous, self.dmg)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "ids=1,2,3,4,5,20\n")

    def test_retry_selects_latest_ids_and_verifies_the_same_files_regardless_of_page_order(self):
        self.env["PLAN_START"] = PLAN
        old = dict(self.dmg, id=1, created_at=PLAN, digest="sha256:" + "0" * 64)
        previous = dict(self.zip, created_at=EARLIER)
        for items in [(old, previous, self.dmg), (self.dmg, previous, old)]:
            self.assertEqual(self.run_helper("select", *items).stdout, "ids=10,20\n")
            result = self.run_helper("receipt", *items)
            self.assertEqual(result.returncode, 0, result.stderr)
            files = json.loads(self.manifest.read_text())["files"]
            self.assertEqual((files[ZIP]["id"], files[DMG]["id"]), (10, 20))

    def test_retry_of_verifier_only_uses_newest_previous_upload_without_fallback(self):
        self.env["PLAN_START"] = PLAN
        old = dict(self.dmg, id=1, created_at=PLAN)
        newer = dict(self.dmg, created_at=EARLIER)
        self.assertEqual(self.run_helper("select", newer, old).stdout, "ids=20\n")
        self.assertNotEqual(self.run_helper("select", old, dict(newer, expired=True)).returncode, 0)

    def test_full_rerun_excludes_previous_plan_even_with_matching_names(self):
        self.env["PLAN_START"] = START
        stale = dict(self.zip, created_at=EARLIER)
        self.assertEqual(self.run_helper("select", stale, self.dmg).stdout, "ids=20\n")
        self.assertNotEqual(self.run_helper("select", stale).returncode, 0)

    def test_reject_unusable_selection(self):
        for items in [
            [artifact(DMG.lower(), 1)], [self.dmg, artifact(DMG, 21)], [self.dmg, artifact(ZIP, 20)],
            [dict(self.dmg, id="20,30")], [dict(self.dmg, expired=True)],
            [self.zip, dict(self.dmg, created_at="2026-12-28T02:59:59Z")],
        ]:
            with self.subTest(items=items):
                result = self.run_helper("select", *items)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_receipt_is_stable_across_page_order_with_optional_digest(self):
        result = self.run_helper("receipt", self.dmg, self.zip)
        self.assertEqual(result.returncode, 0, result.stderr)
        first = self.manifest.read_bytes()
        manifest = json.loads(first)
        self.assertEqual(manifest["source_sha"], "a" * 40)
        self.assertEqual(manifest["github_sha"], "b" * 40)
        self.assertEqual(manifest["github_run_attempt"], "2")
        self.assertEqual(manifest["files"][ZIP], {"id": 10, "sha256": self.zip["digest"][7:]})
        self.manifest.unlink()
        result = self.run_helper("receipt", self.zip, dict(self.dmg, digest=None))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(first, self.manifest.read_bytes())

    def test_receipt_rejects_digest_and_filename_mismatches(self):
        for items in [(dict(self.dmg, digest=self.zip["digest"]), self.zip), (self.dmg,)]:
            self.assertNotEqual(self.run_helper("receipt", *items).returncode, 0)
            self.assertFalse(self.manifest.exists())
        self.sums.write_text(self.sums.read_text().splitlines()[0], encoding="ascii")
        self.assertNotEqual(self.run_helper("receipt", self.dmg, self.zip).returncode, 0)
        self.assertFalse(self.manifest.exists())
