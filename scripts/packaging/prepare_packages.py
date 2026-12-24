#!/usr/bin/env python3
"""Validate experimental packages, write SHA256SUMS, and print the release version."""

import argparse
import hashlib
import re
import stat
from pathlib import Path


# Artifact stems and release assets share the same platform, variant and version.
PACKAGES = {
    "WIN_INSTALLER": ("Windows_x64", ".exe"),
    "WIN_PORTABLE": ("Windows_x64_portable", ".zip"),
    "MAC_DMG": ("Mac_universal", ".dmg"),
    "APPIMAGE_NAME": ("Linux_ubuntu_2404_x86_64", ".AppImage"),
    "FLATPAK_X86_64": ("Linux_flatpak_x86_64", ".flatpak"),
    "FLATPAK_AARCH64": ("Linux_flatpak_aarch64", ".flatpak"),
}


def read_version() -> str:
    source = Path("version.inc").read_text(encoding="utf-8")
    versions = re.findall(r'^\s*set\(Snapmaker_VERSION\s+"([0-9]+\.[0-9]+\.[0-9]+)"\)\s*$', source, re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("Expected a single Snapmaker_VERSION in version.inc (major.minor.patch)")
    return versions[0]


def package_names(version: str):
    return {key: f"Snapmaker_Orca_Experiment_{target}_V{version}" for key, (target, _) in PACKAGES.items()}


def prepare_packages(dist: Path, *, allow_partial: bool = False) -> str:
    version = read_version()
    expected = {name + PACKAGES[key][1] for key, name in package_names(version).items()}
    if dist.is_symlink():
        raise ValueError(f"Package directory cannot be a symlink: {dist}")
    actual = {path.name for path in dist.iterdir()}
    missing = expected - actual
    unexpected = actual - expected
    if not actual or unexpected or (missing and not allow_partial):
        raise ValueError(f"Missing packages: {sorted(missing)}. Unexpected entries: {sorted(unexpected)}")

    checksums = []
    for name in sorted(actual):
        path = dist / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            raise ValueError(f"Expected a nonempty regular file: {path}")
        with path.open("rb") as package:
            digest = hashlib.file_digest(package, "sha256").hexdigest()
        checksums.append(f"{digest}  {name}\n")
    with (dist / "SHA256SUMS").open("x", encoding="ascii", newline="\n") as manifest:
        manifest.writelines(checksums)
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("dist", nargs="?", type=Path, help="Directory containing the six application packages")
    mode.add_argument("--github-env", action="store_true", help="Print version and artifact names for GitHub Actions")
    parser.add_argument("--allow-partial", action="store_true", help="Checksum available packages after a failed build")
    args = parser.parse_args()
    try:
        if args.github_env:
            version = read_version()
            print(f"ver=V{version}")
            for key, name in package_names(version).items():
                print(f"{key}={name}")
        else:
            print(prepare_packages(args.dist, allow_partial=args.allow_partial))
    except (OSError, ValueError) as error:
        parser.error(str(error))
