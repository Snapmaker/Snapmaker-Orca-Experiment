#!/usr/bin/env python3
"""Validate experimental packages, write SHA256SUMS, and print the release version."""

import argparse
import hashlib
import re
import stat
from datetime import datetime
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


def package_names(version: str, branch: str, sha: str, date: str):
    feature = re.sub(r"[^A-Za-z0-9_-]+", "-", branch.removeprefix("feature_")).strip("-_")
    if not feature:
        raise ValueError("Expected a branch with a usable experiment name")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise ValueError("Expected the full 40-character source commit SHA")
    if not re.fullmatch(r"[0-9]{8}", date):
        raise ValueError("Expected the build date in YYYYMMDD format")
    datetime.strptime(date, "%Y%m%d")
    return {
        key: f"Snapmaker_Orca_Experiment_{feature}_{target}_V{version}_{date}_{sha[:7].lower()}"
        for key, (target, _) in PACKAGES.items()
    }


def prepare_packages(dist: Path, names: dict, *, allow_partial: bool = False) -> None:
    expected = {name + PACKAGES[key][1] for key, name in names.items()}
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("dist", nargs="?", type=Path, help="Directory containing the six application packages")
    mode.add_argument("--github-env", action="store_true", help="Print version and artifact names for GitHub Actions")
    parser.add_argument("--branch", required=True, help="Source branch")
    parser.add_argument("--sha", required=True, help="Full source commit SHA")
    parser.add_argument("--date", required=True, help="Shared build date (YYYYMMDD)")
    parser.add_argument("--allow-partial", action="store_true", help="Checksum available packages after a failed build")
    args = parser.parse_args()
    try:
        version = read_version()
        names = package_names(version, args.branch, args.sha, args.date)
        if args.github_env:
            print(f"ver=V{version}")
            for key, name in names.items():
                print(f"{key}={name}")
        else:
            prepare_packages(args.dist, names, allow_partial=args.allow_partial)
            print(version)
    except (OSError, ValueError) as error:
        parser.error(str(error))
