#!/usr/bin/env python3
"""Select a branch's raw run artifacts and record their identities after verification."""

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path


def select(pages, files, attempt_start, plan_start=None):
    expected = set(files.values())
    if len(expected) != len(files):
        raise ValueError("Duplicate filenames in build plan")
    start = datetime.fromisoformat(attempt_start)
    # A partial rerun inherits the checks job's pinned source. A full rerun
    # resolves it again (Nightly may now point to a different commit).
    earliest = datetime.fromisoformat(plan_start) if plan_start is not None else start
    if earliest > start:
        raise ValueError("Build plan starts after the current attempt")
    selected = {}
    ids = set()
    current = set()
    for page in pages:
        for artifact in page["artifacts"]:
            name = artifact["name"]
            if name not in expected:
                continue  # Other experiments, debug symbols, dependencies and checksums.
            created = datetime.fromisoformat(artifact["created_at"])
            if created < earliest:
                if plan_start is None:
                    raise ValueError(f"Previous-attempt artifact: {name}")
                continue
            artifact_id = artifact["id"]
            if type(artifact_id) is not int or artifact_id <= 0 or artifact_id in ids:
                raise ValueError(f"Duplicate or invalid artifact: {name}")
            ids.add(artifact_id)
            if created >= start:
                if name in current:
                    raise ValueError(f"Duplicate artifact in this attempt: {name}")
                current.add(name)
            # Match download-artifact's latest-per-name rule across attempts.
            if name not in selected or artifact_id > selected[name]["id"]:
                selected[name] = artifact
    if not selected:
        raise ValueError("No artifacts match the requested build plan")
    for name, artifact in selected.items():
        if artifact["expired"]:
            raise ValueError(f"Expired artifact: {name}")
    return selected


def receipt(selected):
    keys = ("SOURCE_SHA", "SOURCE_BRANCH", "BUILD_DATE", "VARIANT", "VERSION", "REVISION",
            "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA", "ATTEMPT_START")
    manifest = {key.lower(): os.environ[key] for key in keys}
    files = {}
    # prepare_packages.py has already hashed the files and checked the directory.
    for line in Path("dist/SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        if name in files or name not in selected or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Unexpected checksum entry: {name}")
        artifact = selected[name]
        if artifact.get("digest") is not None and artifact["digest"] != f"sha256:{digest}":
            raise ValueError(f"GitHub digest mismatch: {name}")
        files[name] = {"id": artifact["id"], "sha256": digest}
    if files.keys() != selected.keys():
        raise ValueError("Checksums do not cover every selected artifact")
    manifest["files"] = files
    Path("manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("select", "receipt"))
    parser.add_argument("pages", type=Path, help="Run artifacts from gh api --paginate --slurp")
    args = parser.parse_args()
    try:
        artifacts = select(json.loads(args.pages.read_text(encoding="utf-8")),
                           json.loads(os.environ["FILES"]), os.environ["ATTEMPT_START"], os.environ.get("PLAN_START"))
        if args.mode == "select":
            print("ids=" + ",".join(map(str, sorted(item["id"] for item in artifacts.values()))))
        else:
            receipt(artifacts)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))
