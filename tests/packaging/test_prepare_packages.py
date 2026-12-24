import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "packaging" / "prepare_packages.py"
PACKAGES = (
    "Snapmaker_Orca_Experiment_Windows_x64_V2.5.0.exe",
    "Snapmaker_Orca_Experiment_Windows_x64_portable_V2.5.0.zip",
    "Snapmaker_Orca_Experiment_Linux_ubuntu_2404_x86_64_V2.5.0.AppImage",
    "Snapmaker_Orca_Experiment_Mac_universal_V2.5.0.dmg",
    "Snapmaker_Orca_Experiment_Linux_flatpak_x86_64_V2.5.0.flatpak",
    "Snapmaker_Orca_Experiment_Linux_flatpak_aarch64_V2.5.0.flatpak",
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

    def prepare(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "dist", *args], cwd=self.root, capture_output=True, text=True
        )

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
        output = subprocess.check_output([sys.executable, str(SCRIPT), "--github-env"], cwd=self.root, text=True)
        names = dict(line.split("=", 1) for line in output.splitlines())
        self.assertEqual(names.pop("ver"), "V2.5.0")
        self.assertCountEqual(names.values(), [Path(filename).stem for filename in PACKAGES])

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
