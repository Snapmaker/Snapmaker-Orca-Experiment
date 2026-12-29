#!/usr/bin/env python3
"""Validate experimental packages, write SHA256SUMS, and print the release version."""

import argparse
import hashlib
import json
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


def app_display_name(variant: str) -> str:
    return "Snapmaker Orca Insiders " + variant.replace("_", " ")


def package_names(version: str, branch: str, sha: str, date: str, app_variant: str, revision: str):
    # The workflow pins the source separately and supplies the registered variant.
    if branch == "main" or branch.startswith("refs/") or not re.fullmatch(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*", branch):
        raise ValueError("Expected a non-main source branch")
    if not re.search(r"[A-Za-z0-9]", branch.removeprefix("feature_")) or ".." in branch:
        raise ValueError("Expected a valid experiment or temporary branch")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise ValueError("Expected the full 40-character source commit SHA")
    if not re.fullmatch(r"[0-9]{8}", date):
        raise ValueError("Expected the build date in YYYYMMDD format")
    datetime.strptime(date, "%Y%m%d")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", app_variant):
        raise ValueError("Expected a nonempty app variant using only A-Z, a-z, 0-9, _ and -")
    if not re.fullmatch(r"[1-9][0-9]*", revision):
        raise ValueError("Expected a positive revision without the R prefix or leading zeros")
    return {
        key: f"Snapmaker_Orca_Insiders_{target}_V{version}_{app_variant}_R{revision}"
        for key, (target, _) in PACKAGES.items()
    }


def package_filenames(names: dict) -> dict:
    return {key: names[key] + extension for key, (_, extension) in PACKAGES.items()}


def prepare_packages(dist: Path, names: dict, *, allow_partial: bool = False) -> None:
    expected = set(package_filenames(names).values())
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
    mode.add_argument("--github-env", action="store_true", help="Print version, app display name and artifact stems for GitHub Actions")
    mode.add_argument("--json", action="store_true", help="Print the six filenames including extensions as JSON")
    parser.add_argument("--branch", required=True, help="Source branch")
    parser.add_argument("--sha", required=True, help="Full source commit SHA")
    parser.add_argument("--date", required=True, help="Shared build date (YYYYMMDD)")
    parser.add_argument("--app-variant", required=True, help="Application variant used by CMake, e.g. MCP_Plugin")
    parser.add_argument("--revision", required=True, help="Positive revision for this variant and version, e.g. 1")
    parser.add_argument("--allow-partial", action="store_true", help="Checksum available packages after a failed build")
    args = parser.parse_args()
    try:
        version = read_version()
        names = package_names(version, args.branch, args.sha, args.date, args.app_variant, args.revision)
        if args.github_env:
            print(f"ver=V{version}")
            print(f"SLIC3R_APP_NAME_OVERRIDE={app_display_name(args.app_variant)}")
            for key, name in names.items():
                print(f"{key}={name}")
        elif args.json:
            print(json.dumps(package_filenames(names), separators=(",", ":")))
        else:
            prepare_packages(args.dist, names, allow_partial=args.allow_partial)
            print(version)
    except (OSError, ValueError) as error:
        parser.error(str(error))
