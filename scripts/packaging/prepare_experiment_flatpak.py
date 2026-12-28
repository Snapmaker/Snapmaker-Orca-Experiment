#!/usr/bin/env python3
"""Generate a variant manifest next to the upstream Flatpak files for this build."""

import argparse
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

if __package__:
    from .check_identity import check_identity
    from .prepare_packages import app_display_name, read_version
else:
    from check_identity import check_identity
    from prepare_packages import app_display_name, read_version


BASE_ID = "io.github.Snapmaker.Snapmaker_Orca"
REPOSITORY = "https://github.com/Snapmaker/Snapmaker-Orca-Experiment"


def check_install(root: Path, arch: str, app_id: str, identity: dict) -> None:
    """Check the installed payload inside flatpak-builder, before export."""
    key = identity["SLIC3R_APP_KEY"]
    command = identity["SLIC3R_APP_CMD"]
    if app_id != f"io.github.Snapmaker.{key}":
        raise ValueError(f"{app_id} does not match the installed app key {key}")

    # The Linux Connect executable keeps its upstream name under the variant data root.
    architectures = {"x86_64": ("x64", 62), "aarch64": ("arm64", 183)}
    if arch not in architectures:
        raise ValueError(f"Unsupported Flatpak architecture {arch}")
    cli, machine = architectures[arch]
    executable = root / "bin" / command
    connect = root / "share" / key / f"snapmaker_control_linux_{cli}"
    engine = root / "lib" / key / "lib3mf_engine.so"
    for path in (executable, connect, engine):
        with path.open("rb") as stream:
            header = stream.read(20)
        # ELF64, little endian, followed by the expected e_machine at offset 18.
        if not header.startswith(b"\x7fELF\x02\x01") or header[18:20] != machine.to_bytes(2, "little"):
            raise ValueError(f"Expected a {arch} ELF file at {path}")
        if path != engine and not os.access(path, os.X_OK):
            raise ValueError(f"Not executable: {path}")
    for size in (32, 128, 192):
        icon = root / "share/icons/hicolor" / f"{size}x{size}" / "apps" / f"{key}.png"
        if not icon.stat().st_size:
            raise ValueError(f"Empty icon: {icon}")
    desktop = root / "share/applications" / f"{key}.desktop"
    fields = desktop.read_text(encoding="utf-8").splitlines()
    expected = {f"Name={identity['SLIC3R_APP_NAME']}", f"Icon={key}", f"Exec={command} %U"}
    if not expected.issubset(fields):
        raise ValueError(f"Incorrect name, icon or command in {desktop}")


def replace_once(source: str, old: str, new: str) -> str:
    # Refuse to silently build the stock app after an upstream template change.
    if source.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r} in the Flatpak template")
    return source.replace(old, new)


def generate(directory: Path, variant: str) -> None:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*", variant):
        raise ValueError("Expected an experiment variant valid in a D-Bus interface")
    key = f"Snapmaker_Orca_{variant}"
    app_id = f"{BASE_ID}_{variant}"
    command = "snapmaker-orca-" + variant.lower().replace("_", "-")
    manifest = (directory / f"{BASE_ID}.yml").read_text(encoding="utf-8")
    entrypoint = (directory / "entrypoint").read_text(encoding="utf-8")
    metadata = ET.parse(directory / f"{BASE_ID}.metainfo.xml")
    entrypoint = replace_once(entrypoint, 'exec /app/bin/snapmaker-orca "$@"', f'exec /app/bin/{command} "$@"')
    metadata.find("id").text = app_id
    metadata.find("launchable").text = metadata.find("provides/id").text = f"{app_id}.desktop"
    name = app_display_name(variant)
    metadata.find("name").text = name
    for url in metadata.findall("url"):
        url.text = REPOSITORY + ("/issues" if url.get("type") == "bugtracker" else "")

    manifest = replace_once(manifest, f"app-id: {BASE_ID}\n", f"app-id: {app_id}\n")
    manifest = replace_once(manifest, "rename-icon: Snapmaker_Orca", f"rename-icon: {key}")
    manifest = replace_once(manifest, f"path: {BASE_ID}.metainfo.xml", f"path: {app_id}.metainfo.xml")
    manifest = replace_once(manifest, "path: entrypoint\n", "path: experiment-entrypoint\n        dest-filename: entrypoint\n")
    manifest = replace_once(manifest, "    build-options:\n      secret-env: [SNAP_LOG_PUBLIC_HMAC_SECRET]\n", "")
    # flatpak-builder creates a fresh environment for each module. Explicitly
    # carry the runner's parallelism limit into the sandbox.
    jobs = os.environ.get("FLATPAK_BUILDER_N_JOBS")
    if jobs is not None:
        if not re.fullmatch(r"[1-9][0-9]*", jobs):
            raise ValueError("FLATPAK_BUILDER_N_JOBS must be a positive integer")
        env = "build-options:\n  env:\n"
        manifest = replace_once(manifest, env, env + f'    FLATPAK_BUILDER_N_JOBS: "{jobs}"\n')
    manifest = replace_once(manifest, "        dest: external-packages/OpenCV\n", """\
        mirror-urls:
          - https://sources.buildroot.net/opencv4/opencv4-4.6.0.tar.gz
        dest: external-packages/OpenCV
""")
    # Use this ID's own D-Bus namespace in flatpak-builder's private source copy.
    bus = app_id + ".InstanceCheck"
    manifest = replace_once(manifest, f"--talk-name={BASE_ID}.InstanceCheck.*", f"--talk-name={bus}.*")
    manifest = replace_once(manifest, "        mkdir -p build_flatpak\n", f"""\
        instance=src/slic3r/GUI/InstanceCheck.cpp
        grep -Fq 'com.snapmaker.snapmaker-orca.InstanceCheck' "$instance"
        sed -i 's/com\\.snapmaker\\.snapmaker-orca\\.InstanceCheck/{bus}/g' "$instance"
        mkdir -p build_flatpak
""")
    manifest = replace_once(manifest, "          -DSLIC3R_FHS=ON", f"""\
          -DSNAPMAKER_APP_VARIANT={variant} \\
          -DSLIC3R_APP_NAME_OVERRIDE="{name}" \\
          -DCMAKE_INSTALL_LIBDIR=lib \\
          -DSLIC3R_FHS=ON""")
    # Some SDKs only populate /app/lib. Preserve failures on real cleanup errors.
    cleanup = "        find /app/lib /app/lib64 -name '*.a' -delete\n        find /app/lib /app/lib64 -name '*.la' -delete"
    manifest = replace_once(manifest, cleanup, """\
        for libdir in /app/lib /app/lib64; do
          if test -d "$libdir"; then
            find "$libdir" \\( -name '*.a' -o -name '*.la' \\) -delete
          fi
        done""")
    # CMake's FHS install always includes the PNG sizes. The SVG is optional on
    # branches that have not picked up the new artwork. rename-icon exports both.
    svg = "        install -Dm644 -t /app/share/icons/hicolor/scalable/apps/ resources/images/Snapmaker_Orca.svg"
    manifest = replace_once(manifest, svg, f"""\
        set -eu
        python3 scripts/packaging/prepare_experiment_flatpak.py --app-variant={variant} --check-install
        if test -f resources/images/Snapmaker_Orca.svg; then
          install -Dm644 resources/images/Snapmaker_Orca.svg /app/share/icons/hicolor/scalable/apps/{key}.svg
        fi""")
    manifest = replace_once(manifest, "/applications/Snapmaker_Orca.desktop", f"/applications/{key}.desktop")

    (directory / "experiment-entrypoint").write_text(entrypoint, encoding="utf-8", newline="\n")
    metadata.write(directory / f"{app_id}.metainfo.xml", encoding="utf-8", xml_declaration=True)
    (directory / "experiment.yml").write_text(manifest, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-variant", required=True)
    parser.add_argument("--check-install", action="store_true", help="Verify an install in the Flatpak SDK")
    args = parser.parse_args()
    try:
        if args.check_install:
            app = check_identity(Path("build_flatpak"), args.app_variant, read_version())
            check_install(Path(os.environ["FLATPAK_DEST"]), os.environ["FLATPAK_ARCH"], os.environ["FLATPAK_ID"], app)
        else:
            generate(Path("scripts/flatpak"), args.app_variant)
    except (OSError, ValueError) as error:
        parser.error(str(error))
