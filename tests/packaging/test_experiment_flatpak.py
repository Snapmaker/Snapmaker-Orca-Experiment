import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from scripts.packaging.prepare_experiment_flatpak import BASE_ID, check_install, generate


TEMPLATES = Path(__file__).resolve().parents[2] / "scripts/flatpak"
KEY = "Snapmaker_Orca_MCP_Plugin"
APP_ID = f"io.github.Snapmaker.{KEY}"
COMMAND = "snapmaker-orca-mcp-plugin"
NAME = "Snapmaker Orca Insiders MCP Plugin"


class ExperimentFlatpakTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "scripts/flatpak"
        self.directory.mkdir(parents=True)
        self.templates = (f"{BASE_ID}.yml", f"{BASE_ID}.metainfo.xml", "entrypoint")
        for name in self.templates:
            shutil.copyfile(TEMPLATES / name, self.directory / name)

    def test_isolated_manifest_keeps_the_source_locations_and_cmake_target(self):
        generate(self.directory, "MCP_Plugin")
        for name in self.templates:
            self.assertEqual((self.directory / name).read_bytes(), (TEMPLATES / name).read_bytes())
        manifest = (self.directory / "experiment.yml").read_text(encoding="utf-8")
        self.assertEqual(manifest.count("path: ../../\n"), 2)
        self.assertNotIn("SNAP_LOG_PUBLIC_HMAC_SECRET", manifest)
        self.assertNotIn("find /app/lib /app/lib64", manifest)
        self.assertIn('if test -d "$libdir"; then', manifest)
        for expected in (
            f"app-id: {APP_ID}\n", f"rename-icon: {KEY}", f"--talk-name={APP_ID}.InstanceCheck.*",
            "-DSNAPMAKER_APP_VARIANT=MCP_Plugin ", "--target Snapmaker_Orca ",
            f'-DSLIC3R_APP_NAME_OVERRIDE="{NAME}" ',
            f"mv /app/share/applications/{KEY}.desktop ", "path: experiment-entrypoint",
            f"path: {APP_ID}.metainfo.xml", "if test -f resources/images/Snapmaker_Orca.svg;",
            "https://sources.buildroot.net/opencv4/opencv4-4.6.0.tar.gz", "--check-install",
        ):
            self.assertIn(expected, manifest)
        entrypoint = (self.directory / "experiment-entrypoint").read_text(encoding="utf-8")
        self.assertIn("export LC_NUMERIC=C", entrypoint)
        self.assertIn(f'exec /app/bin/{COMMAND} "$@"', entrypoint)
        meta = ET.parse(self.directory / f"{APP_ID}.metainfo.xml")
        self.assertEqual(meta.findtext("id"), APP_ID)
        self.assertEqual(meta.findtext("launchable"), f"{APP_ID}.desktop")
        self.assertEqual(meta.findtext("provides/id"), f"{APP_ID}.desktop")
        self.assertEqual(meta.findtext("name"), NAME)
        self.assertTrue(meta.findtext("url[@type='bugtracker']").endswith("/Snapmaker-Orca-Experiment/issues"))

    def test_propagates_valid_job_limits_to_the_build_sandbox(self):
        for jobs in ("4", "2"):
            with self.subTest(jobs=jobs), patch.dict("os.environ", FLATPAK_BUILDER_N_JOBS=jobs):
                generate(self.directory, "MCP_Plugin")
                manifest = (self.directory / "experiment.yml").read_text(encoding="utf-8")
                self.assertIn(f'build-options:\n  env:\n    FLATPAK_BUILDER_N_JOBS: "{jobs}"\n', manifest)
        with patch.dict("os.environ", FLATPAK_BUILDER_N_JOBS="0"), self.assertRaises(ValueError):
            generate(self.directory, "MCP_Plugin")

    def test_rejects_unknown_template_shape_and_invalid_variants(self):
        for name in ("", "MCP-Plugin", "../release", "Dev Plugin", "A\nB"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                generate(self.directory, name)
        (self.directory / "entrypoint").write_text("exec another-program\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Flatpak template"):
            generate(self.directory, "AI_Assistant")
        self.assertFalse((self.directory / "experiment.yml").exists())

    def test_both_architectures_require_matching_engine_connect_and_executable(self):
        identity = {"SLIC3R_APP_KEY": KEY, "SLIC3R_APP_CMD": COMMAND, "SLIC3R_APP_NAME": NAME}
        for size in (32, 128, 192):
            icon = self.root / f"share/icons/hicolor/{size}x{size}/apps/{KEY}.png"
            icon.parent.mkdir(parents=True)
            icon.write_bytes(b"png")
        desktop = self.root / f"share/applications/{KEY}.desktop"
        desktop.parent.mkdir()
        fields = f"Name={NAME}\nExec={COMMAND} %U\nIcon={KEY}\n"
        desktop.write_text(fields, encoding="utf-8")
        for arch, cli, machine in (("x86_64", "x64", 62), ("aarch64", "arm64", 183)):
            header = b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")
            binaries = (f"bin/{COMMAND}", f"share/{KEY}/snapmaker_control_linux_{cli}", f"lib/{KEY}/lib3mf_engine.so")
            for name in binaries:
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(header)
                path.chmod(0o755)
            check_install(self.root, arch, APP_ID, identity)
            desktop.write_text(fields.replace(" Insiders ", " "), encoding="utf-8")
            with self.assertRaises(ValueError):
                check_install(self.root, arch, APP_ID, identity)
            desktop.write_text(fields, encoding="utf-8")
            with self.assertRaises(ValueError):
                check_install(self.root, arch, BASE_ID, identity)
            for name in binaries:
                path = self.root / name
                path.write_bytes(header[:-2] + bytes(2))
                with self.subTest(arch=arch, binary=name), self.assertRaisesRegex(ValueError, "ELF"):
                    check_install(self.root, arch, APP_ID, identity)
                path.write_bytes(header)
