import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "packaging" / "prepare_packages.py"
SHA = "3c482e4dfc119555a9f739b5a08dec78d8bddd0c"
PACKAGES = (
    "Snapmaker_Orca_Experiment_plugin-mcp_Windows_x64_V2.5.0_20261224_3c482e4.exe",
    "Snapmaker_Orca_Experiment_plugin-mcp_Windows_x64_portable_V2.5.0_20261224_3c482e4.zip",
    "Snapmaker_Orca_Experiment_plugin-mcp_Linux_ubuntu_2404_x86_64_V2.5.0_20261224_3c482e4.AppImage",
    "Snapmaker_Orca_Experiment_plugin-mcp_Mac_universal_V2.5.0_20261224_3c482e4.dmg",
    "Snapmaker_Orca_Experiment_plugin-mcp_Linux_flatpak_x86_64_V2.5.0_20261224_3c482e4.flatpak",
    "Snapmaker_Orca_Experiment_plugin-mcp_Linux_flatpak_aarch64_V2.5.0_20261224_3c482e4.flatpak",
)


class PreparePackagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.version = self.root / "version.inc"
        self.version.write_text('set(Snapmaker_VERSION "2.5.0")\n', encoding="utf-8")
        self.dist = self.root / "dist"
        self.dist.mkdir()
        for name in PACKAGES:
            (self.dist / name).write_bytes(name.encode())
        self.installer = self.dist / PACKAGES[0]
        self.manifest = self.dist / "SHA256SUMS"

    def run_script(self, *args, branch="feature_plugin-mcp", sha=SHA, date="20261224"):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args, "--branch", branch, "--sha", sha, "--date", date],
            cwd=self.root, capture_output=True, text=True,
        )

    def prepare(self, *args):
        return self.run_script("dist", *args)

    def assert_rejected(self, *args):
        result = self.prepare(*args)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.manifest.exists())

    def test_sorted_checksums_and_version(self):
        result = self.prepare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "2.5.0\n")
        expected = "".join(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n" for name in sorted(PACKAGES))
        self.assertEqual(self.manifest.read_bytes(), expected.encode())

    def test_other_branch_version(self):
        self.version.write_text('set(Snapmaker_VERSION "2.4.3")\n', encoding="utf-8")
        for name in PACKAGES:
            (self.dist / name).rename(self.dist / name.replace("2.5.0", "2.4.3"))
        result = self.prepare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "2.4.3\n")
        self.assertEqual(self.manifest.read_text().count("V2.4.3"), len(PACKAGES))

    def test_artifact_stems(self):
        result = self.run_script("--github-env")
        self.assertEqual(result.returncode, 0, result.stderr)
        names = dict(line.split("=", 1) for line in result.stdout.splitlines())
        self.assertEqual(names.pop("ver"), "V2.5.0")
        self.assertCountEqual(names.values(), [Path(filename).stem for filename in PACKAGES])

    def test_experiment_and_temporary_branches(self):
        for branch, feature in [
            ("feature_ai-assistant", "ai-assistant"),
            ("feature_mixed-nozzle", "mixed-nozzle"),
            ("feature_community", "community"),
            ("tmp_main-nightly", "tmp_main-nightly"),
            ("fix/test+ci", "fix-test-ci"),
        ]:
            with self.subTest(branch=branch):
                result = self.run_script("--github-env", branch=branch)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.count(f"Snapmaker_Orca_Experiment_{feature}_"), len(PACKAGES))

    def test_invalid_metadata_cannot_emit_environment(self):
        for options in [
            {"branch": "feature_"}, {"sha": SHA[:7]}, {"sha": "z" * 40},
            {"date": "20260230"}, {"date": "2026122"},
        ]:
            with self.subTest(options=options):
                result = self.run_script("--github-env", **options)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_checksums_reject_mixed_builds_even_when_partial(self):
        for source, replacement in [
            ("plugin-mcp", "ai-assistant"), ("3c482e4", "bc4a0b5"), ("20261224", "20261225"),
        ]:
            with self.subTest(source=source):
                other = self.installer.rename(self.dist / PACKAGES[0].replace(source, replacement))
                self.assert_rejected("--allow-partial")
                other.rename(self.installer)

    def test_missing_arm_flatpak(self):
        (self.dist / PACKAGES[-1]).unlink()
        self.assert_rejected()
        result = self.prepare("--allow-partial")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.manifest.read_text().split()[1::2], sorted(PACKAGES[:-1]))

    def test_partial_rejects_empty_directory(self):
        for package in self.dist.iterdir():
            package.unlink()
        self.assert_rejected("--allow-partial")

    def test_upstream_name_is_rejected(self):
        self.installer.rename(self.dist / "Snapmaker_Orca_Windows_Installer_V2.5.0.exe")
        self.assert_rejected()
        self.assert_rejected("--allow-partial")

    def test_missing_package(self):
        self.installer.unlink()
        self.assert_rejected()

    def test_extra_file(self):
        (self.dist / ".hidden").write_bytes(b"debug")
        self.assert_rejected()

    def test_empty_package(self):
        self.installer.write_bytes(b"")
        self.assert_rejected()
        self.assert_rejected("--allow-partial")

    def test_directory(self):
        self.installer.unlink()
        self.installer.mkdir()
        self.assert_rejected()

    def test_symlink(self):
        self.installer.unlink()
        try:
            self.installer.symlink_to(self.version)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows requires additional privileges to create symbolic links")
            raise
        self.assert_rejected()

    def test_stale_version(self):
        self.version.write_text('set(Snapmaker_VERSION "2.5.1")\n', encoding="utf-8")
        self.assert_rejected()

    def test_invalid_version(self):
        self.version.write_text('set(Snapmaker_VERSION "invalid")\n', encoding="utf-8")
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
