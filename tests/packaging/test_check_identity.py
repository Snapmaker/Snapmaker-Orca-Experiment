import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/packaging/check_identity.py"
IDENTITY = {
    "SLIC3R_APP_KEY": "Snapmaker_Orca_MCP_Plugin",
    "SLIC3R_APP_NAME": "Snapmaker Orca Insiders MCP Plugin",
    "SLIC3R_APP_CMD": "snapmaker-orca-mcp-plugin",
    "SNAPMAKER_CONTROL_CLI_PREFIX": "snapmaker_control_mcp_plugin",
    "SNAPMAKER_APP_VARIANT": "MCP_Plugin",
    "SNAPMAKER_MACOS_BUNDLE_ID": "com.snapmaker.snapmaker-orca-mcp-plugin",
    "SNAPMAKER_WATCHER_LABEL": "com.snapmaker.orca-monitor-mcp-plugin",
    "SNAPMAKER_WATCHER_NAME": "Snapmaker Orca Insiders MCP Plugin Monitor",
    "SNAPMAKER_VERSION": "2.5.0",
}


class NativeIdentityTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.build = Path(temp.name)
        self.env = self.build / "app_identity.env"
        self.header = self.build / "src/common_func/AppIdentity.hpp"
        self.header.parent.mkdir(parents=True)
        self.env.write_text("".join(f'{k}="{v}"\n' for k, v in IDENTITY.items()), encoding="utf-8")
        self.header.write_text(
            "".join(f'#define {k} "{v}"\n' for k, v in IDENTITY.items() if k != "SNAPMAKER_VERSION")
            + '#define SLIC3R_APP_FULL_NAME "Snapmaker Orca Insiders MCP Plugin"\n'
            + '#define SLIC3R_LEGACY_APP_KEY "Snapmaker_Orca"\n'
            + '#define SLIC3R_HTTP_CLIENT_NAME "Snapmaker Orca"\n'
            + "#define SNAPMAKER_IS_VARIANT_BUILD 1\n#define SNAPMAKER_DISABLE_APP_UPDATE_CHECK 1\n",
            encoding="utf-8",
        )

    def run_check(self, variant="MCP_Plugin", version="V2.5.0"):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.build), "--app-variant", variant, "--version", version, "--github-env"],
            capture_output=True, text=True,
        )

    def test_exports_only_verified_values(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dict(line.split("=", 1) for line in result.stdout.splitlines()), IDENTITY)

    def test_rejects_other_builds_and_missing_variant(self):
        for variant, version in [("AI_Assistant", "2.5.0"), ("MCP_Plugin", "V2.6.0"), ("", "2.5.0")]:
            with self.subTest(variant=variant, version=version):
                result = self.run_check(variant, version)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_rejects_conflicting_identity_files(self):
        source = self.header.read_text(encoding="utf-8")
        for value in ["snapmaker-orca-mcp-plugin", "IS_VARIANT_BUILD 1", "DISABLE_APP_UPDATE_CHECK 1",
                      "SLIC3R_APP_FULL_NAME", "SLIC3R_LEGACY_APP_KEY", "SLIC3R_HTTP_CLIENT_NAME"]:
            with self.subTest(value=value):
                self.header.write_text(source.replace(value, "wrong"), encoding="utf-8")
                self.assertNotEqual(self.run_check().returncode, 0)

    def test_rejects_old_display_name_or_rebranded_data_key(self):
        original = {path: path.read_text(encoding="utf-8") for path in (self.header, self.env)}
        for old, new in [(" Insiders ", " "), ("Snapmaker_Orca_MCP_Plugin", "Snapmaker_Orca_Insiders_MCP_Plugin")]:
            with self.subTest(replacement=new):
                for path, source in original.items():
                    path.write_text(source.replace(old, new), encoding="utf-8")
                self.assertNotEqual(self.run_check().returncode, 0)

    def test_rejects_extra_env_entries(self):
        with self.env.open("a", encoding="utf-8") as output:
            output.write('EXTRA="value"\n')
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
