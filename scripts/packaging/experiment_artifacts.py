#!/usr/bin/env python3
"""Select a branch's raw run artifacts and record their identities after verification."""

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path


def select(pages, files, attempt_start):
    expected = set(files.values())
    if len(expected) != len(files):
        raise ValueError("Duplicate filenames in build plan")
    start = datetime.fromisoformat(attempt_start)
    selected = {}
    ids = set()
    for page in pages:
        for artifact in page["artifacts"]:
            name = artifact["name"]
            if name not in expected:
                continue  # Other experiments, debug symbols, dependencies and checksums.
            artifact_id = artifact["id"]
            if type(artifact_id) is not int or artifact_id <= 0 or artifact_id in ids or name in selected:
                raise ValueError(f"Duplicate or invalid artifact: {name}")
            if artifact["expired"] or datetime.fromisoformat(artifact["created_at"]) < start:
                raise ValueError(f"Expired or previous-attempt artifact: {name}")
            ids.add(artifact_id)
            selected[name] = artifact
    if not selected:
        raise ValueError("No artifacts match the requested build plan")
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
                           json.loads(os.environ["FILES"]), os.environ["ATTEMPT_START"])
        if args.mode == "select":
            print("ids=" + ",".join(map(str, sorted(item["id"] for item in artifacts.values()))))
        else:
            receipt(artifacts)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))
