#!/usr/bin/env python3
"""Validate nightly packages, write SHA256SUMS, and print the release version."""

import argparse
import hashlib
import re
import stat
from pathlib import Path


def prepare_nightly(dist: Path) -> str:
    source = Path("version.inc").read_text(encoding="utf-8")
    versions = re.findall(r'^\s*set\(Snapmaker_VERSION\s+"([0-9]+\.[0-9]+\.[0-9]+)"\)\s*$', source, re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("Expected a single Snapmaker_VERSION in version.inc (major.minor.patch)")
    version = versions[0]
    expected = {
        f"Snapmaker_Orca_Linux_AppImage_Ubuntu2404_V{version}.AppImage",
        f"Snapmaker_Orca_Mac_universal_V{version}.dmg",
        f"Snapmaker_Orca_Windows_Installer_V{version}.exe",
        f"Snapmaker_Orca_Windows_V{version}_portable.zip",
    }
    if dist.is_symlink():
        raise ValueError(f"Package directory cannot be a symlink: {dist}")
    actual = {path.name for path in dist.iterdir()}
    if actual != expected:
        raise ValueError(f"Missing packages: {sorted(expected - actual)}. Unexpected entries: {sorted(actual - expected)}")

    checksums = []
    for name in sorted(expected):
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
    parser.add_argument("dist", type=Path, help="Directory containing the four nightly packages")
    args = parser.parse_args()
    try:
        print(prepare_nightly(args.dist))
    except (OSError, ValueError) as error:
        parser.error(str(error))
