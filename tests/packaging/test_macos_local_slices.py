"""Smoke-test handoff between clean workspaces, including failed-job retries."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/packaging/macos_local_slices.py"
ARCHES = ("arm64", "x86_64")


class MacLocalSlicesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "Mac runner"
        self.home.mkdir()
        self.plan = "mac-CI_Build-" + "a" * 40 + "-1"
        self.env = dict(os.environ, HOME=str(self.home), GITHUB_REPOSITORY_ID="19",
                        GITHUB_RUN_ID="25", GITHUB_RUN_ATTEMPT="1", SLICE=self.plan)
        self.runs = self.home / "Library/Caches/Snapmaker-Orca/slices/19"
        self.local = self.runs / "25" / self.plan

    def invoke(self, cwd, *args, fails=False, **env):
        proc = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd, env={**self.env, **env},
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode != 0, fails, proc.stdout + proc.stderr)
        if fails:
            self.assertIn("Missing or corrupt", proc.stderr)

    def save(self, arch, version="original"):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / f"build/{arch}/Snapmaker_Orca"
            (app / "dSYM").mkdir(parents=True)
            (app / "dSYM/debug").write_text(arch)
            (app / "tool").write_text(arch + version)
            (app / "tool").chmod(0o755)
            (app / "alias").symlink_to("tool")
            subprocess.run(["tar", "-cf", arch + ".tar", "--exclude=*/dSYM", "build"], cwd=tmp, check=True)
            self.invoke(tmp, "--save", arch)
        self.assertEqual((self.local / arch / "dSYM/debug").read_text(), arch)

    def assemble(self, arm="original", **env):
        with tempfile.TemporaryDirectory() as tmp:
            self.invoke(tmp, "--restore", **env)
            for arch in ARCHES:
                archive = Path(tmp) / f"{arch}.tar"
                subprocess.run(["tar", "-xf", archive], cwd=tmp, check=True)
                archive.unlink()
                app = Path(tmp) / f"build/{arch}/Snapmaker_Orca"
                self.assertEqual((app / "alias").read_text(), arch + (arm if arch == "arm64" else "original"))
                self.assertTrue((app / "alias").is_symlink())
                self.assertTrue(os.access(app / "alias", os.X_OK))
                self.assertFalse((app / "dSYM").exists())

    def test_retry_reuses_successful_jobs(self):
        for arch in ARCHES:
            self.save(arch)
        self.assemble()
        self.assemble(GITHUB_RUN_ATTEMPT="2")
        self.save("arm64", "replacement")
        self.assemble(arm="replacement", GITHUB_RUN_ATTEMPT="3")

    def test_missing_corrupt_and_unrelated_bundles_are_rejected(self):
        self.save("x86_64")
        with tempfile.TemporaryDirectory() as tmp:
            self.invoke(tmp, "--restore", fails=True)
        self.save("arm64")
        for other in ({"GITHUB_RUN_ID": "26"}, {"GITHUB_REPOSITORY_ID": "20"},
                      {"SLICE": self.plan[:-1] + "2"}, {"SLICE": self.plan.replace("a" * 40, "b" * 40)}):
            with tempfile.TemporaryDirectory() as tmp:
                self.invoke(tmp, "--restore", fails=True, **other)
        (self.local / "x86_64/x86_64.tar").write_bytes(b"truncated")
        with tempfile.TemporaryDirectory() as tmp:
            self.invoke(tmp, "--restore", fails=True)

    def test_prune_only_old_runs(self):
        old = self.runs / "20"
        old.mkdir(parents=True)
        (self.runs / "23").mkdir()
        when = time.time() - 8 * 86400
        os.utime(old, (when, when))
        self.save("arm64")
        self.assertFalse(old.exists())
        self.assertTrue((self.runs / "23").is_dir())
