#!/usr/bin/env python3
"""Verify the CMake-generated native app identity against an experimental build plan."""

import argparse
import re
from pathlib import Path

if __package__:
    from .prepare_packages import app_display_name, read_version
else:
    from prepare_packages import app_display_name, read_version


def check_identity(build: Path, variant: str, version: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", variant):
        raise ValueError("Expected a non-empty experimental app variant")
    if not re.fullmatch(r"V?[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a three-component version")

    slug = variant.lower().replace("_", "-")
    name = app_display_name(variant)
    expected = {
        "SLIC3R_APP_KEY": f"Snapmaker_Orca_{variant}",
        "SLIC3R_APP_NAME": name,
        "SLIC3R_APP_CMD": f"snapmaker-orca-{slug}",
        "SNAPMAKER_CONTROL_CLI_PREFIX": "snapmaker_control_" + slug.replace("-", "_"),
        "SNAPMAKER_APP_VARIANT": variant,
        "SNAPMAKER_MACOS_BUNDLE_ID": f"com.snapmaker.snapmaker-orca-{slug}",
        "SNAPMAKER_WATCHER_LABEL": f"com.snapmaker.orca-monitor-{slug}",
        "SNAPMAKER_WATCHER_NAME": f"{name} Monitor",
        "SNAPMAKER_VERSION": version.lstrip("V"),
    }
    # Never evaluate shell code from the build directory.
    env = build / "app_identity.env"
    lines = env.read_text(encoding="utf-8").splitlines()
    if sorted(lines) != sorted(f'{key}="{value}"' for key, value in expected.items()):
        raise ValueError(f"{env} does not match {variant} {version}")

    header = build / "src/common_func/AppIdentity.hpp"
    source = header.read_text(encoding="utf-8")
    defines = {k: f'"{v}"' for k, v in expected.items() if k != "SNAPMAKER_VERSION"}
    defines.update(
        SLIC3R_APP_FULL_NAME=f'"{name}"',
        SLIC3R_LEGACY_APP_KEY='"Snapmaker_Orca"',
        SLIC3R_HTTP_CLIENT_NAME='"Snapmaker Orca"',
        SNAPMAKER_IS_VARIANT_BUILD="1",
        SNAPMAKER_DISABLE_APP_UPDATE_CHECK="1",
    )
    for key, value in defines.items():
        if re.findall(rf"^#define {key} (.*)$", source, re.MULTILINE) != [value]:
            raise ValueError(f"{header} does not define {key} as {value}")
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="CMake binary directory for one architecture")
    parser.add_argument("--app-variant", required=True)
    parser.add_argument("--version", help="Defaults to Snapmaker_VERSION in version.inc")
    parser.add_argument("--github-env", action="store_true", help="Print verified values for GITHUB_ENV")
    args = parser.parse_args()
    try:
        identity = check_identity(args.build, args.app_variant, args.version or read_version())
        if args.github_env:
            for key, value in identity.items():
                print(f"{key}={value}")
    except (OSError, ValueError) as error:
        parser.error(str(error))
