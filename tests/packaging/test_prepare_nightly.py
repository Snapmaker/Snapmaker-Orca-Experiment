import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "packaging" / "prepare_nightly.py"
PACKAGES = (
    "Snapmaker_Orca_Windows_Installer_V2.5.0.exe",
    "Snapmaker_Orca_Windows_V2.5.0_portable.zip",
    "Snapmaker_Orca_Linux_AppImage_Ubuntu2404_V2.5.0.AppImage",
    "Snapmaker_Orca_Mac_universal_V2.5.0.dmg",
)


class PrepareNightlyTest(unittest.TestCase):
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

    def prepare(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "dist"], cwd=self.root, capture_output=True, text=True
        )

    def assert_rejected(self):
        result = self.prepare()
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

    def test_missing_package(self):
        self.installer.unlink()
        self.assert_rejected()

    def test_extra_file(self):
        (self.dist / ".hidden").write_bytes(b"debug")
        self.assert_rejected()

    def test_empty_package(self):
        self.installer.write_bytes(b"")
        self.assert_rejected()

    def test_directory(self):
        self.installer.unlink()
        self.installer.mkdir()
        self.assert_rejected()

    def test_symlink(self):
        self.installer.unlink()
        self.installer.symlink_to(self.version)
        self.assert_rejected()

    def test_stale_version(self):
        self.version.write_text('set(Snapmaker_VERSION "2.5.1")\n', encoding="utf-8")
        self.assert_rejected()

    def test_invalid_version(self):
        self.version.write_text('set(Snapmaker_VERSION "invalid")\n', encoding="utf-8")
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
