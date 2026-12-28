#!/usr/bin/env python3
"""Resolve the app identity and preview the next per-version, per-feature revision."""

import argparse
import json
import re
from pathlib import Path

from prepare_packages import package_filenames, package_names, read_version

REGISTRY = Path(__file__).resolve().parents[2] / ".github/experiment/branches.json"


def slug(value):
    # CMake builds command names and bundle IDs from this normalized suffix.
    return value.lower().replace("_", "-")


def registry(path=REGISTRY):
    def load(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate branch")
        return result

    entries = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=load)
    if not isinstance(entries, dict) or not entries:
        raise ValueError("Expected a branch-to-variant object")
    seen = set()
    for branch, variant in entries.items():
        if not re.fullmatch(r"feature_[a-z0-9]+(?:-[a-z0-9]+)*", branch):
            raise ValueError(f"Invalid feature branch: {branch}")
        if not isinstance(variant, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*", variant):
            raise ValueError(f"Invalid app variant for {branch}")
        if slug(variant) in seen:
            raise ValueError(f"Duplicate app identity for {branch}")
        seen.add(slug(variant))
    return entries


def resolve(entries, branch, temporary=""):
    if branch in entries:
        if temporary and temporary != entries[branch]:
            raise ValueError("A registered branch cannot override its identity")
        return entries[branch]
    if branch == "main" or branch.startswith(("refs/", "feature_")):
        raise ValueError(f"Not a registered feature: {branch}")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*", temporary):
        raise ValueError("Set a distinct temporary variant such as Dev_Plugin")
    if slug(temporary) in map(slug, entries.values()):
        raise ValueError("Temporary variant conflicts with a registered app")
    return temporary


def next_revision(branch, version, tags):
    prefix = f"v{version}-{branch.removeprefix('feature_')}."
    used = [int(tag[len(prefix):]) for tag in tags
            if tag.startswith(prefix) and re.fullmatch(r"[1-9][0-9]*", tag[len(prefix):])]
    return str(max(used, default=0) + 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--branch", required=True)
    cli.add_argument("--temporary", default="")
    cli.add_argument("--sha", required=True)
    cli.add_argument("--date", required=True)
    cli.add_argument("--tags", type=Path, required=True, help="One reserved or published tag per line")
    cli.add_argument("--revision", default="", help="Requested pre-release revision")
    cli.add_argument("--base-tag", default="")
    args = cli.parse_args()
    entries = registry()
    variant = resolve(entries, args.branch, args.temporary)
    version = read_version()
    tags = args.tags.read_text(encoding="utf-8").splitlines()
    revision = next_revision(args.branch, version, tags) if args.branch in entries else "1"
    if args.revision or args.base_tag:
        if args.branch not in entries or args.revision != revision or args.base_tag != "v" + version:
            cli.error(f"Expected a registered branch, base v{version} and next revision {revision}")
    names = package_names(version, args.branch, args.sha, args.date, variant, revision)
    print(f"variant={variant}")
    print(f"revision={revision}")
    print(f"version={version}")
    print("files=" + json.dumps(package_filenames(names), separators=(",", ":")))


if __name__ == "__main__":
    main()
