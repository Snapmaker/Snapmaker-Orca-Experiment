"""Exchange the two bundles between jobs on a dedicated, trusted Mac."""

import argparse
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from macos_deps_cache import ARCHES, checksum


def location():
    repo, run, plan = (os.environ[name] for name in ("GITHUB_REPOSITORY_ID", "GITHUB_RUN_ID", "SLICE"))
    if not (repo.isdecimal() and run.isdecimal() and re.fullmatch(r"mac-[A-Za-z0-9_-]+-[0-9a-f]{40}-[0-9]+", plan)):
        raise SystemExit("Invalid Mac package identity")
    # SLICE uses the original plan attempt. A failed-job retry keeps its successful sibling.
    return Path.home() / "Library/Caches/Snapmaker-Orca/slices" / repo / run / plan


def save(folder, arch):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder / arch
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / arch
        staged.mkdir(mode=0o700)
        archive = staged / f"{arch}.tar"
        shutil.move(archive.name, str(archive))
        (staged / "sha256").write_text(checksum(archive), encoding="ascii")
        symbols = Path("build") / arch / "Snapmaker_Orca/dSYM"
        if symbols.is_dir():
            shutil.move(str(symbols), str(staged / "dSYM"))
        if target.exists():
            target.rename(Path(tmp) / "previous")
        staged.rename(target)
    print(f"Saved local Mac bundle: {target}")

    # Retain other runs for seven days after their last save. Never prune the current run.
    run = folder.parent
    os.utime(run, None)
    cutoff = time.time() - 7 * 86400
    for old in run.parent.iterdir():
        if old != run and old.name.isdecimal() and not old.is_symlink() and old.is_dir() and old.stat().st_mtime < cutoff:
            shutil.rmtree(old)


def restore(folder):
    for arch in ARCHES:
        archive = folder / arch / f"{arch}.tar"
        stamp = archive.with_name("sha256")
        if not archive.is_file() or not stamp.is_file() or stamp.read_bytes() != checksum(archive).encode("ascii"):
            raise SystemExit(f"::error::Missing or corrupt {arch} bundle. Re-run compile ({arch}) on the original Mac.")
        # The existing merge step unlinks this workspace link, preserving the original for retries.
        Path(archive.name).symlink_to(archive)
        print(f"Verified local Mac bundle: {archive}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save", choices=ARCHES)
    mode.add_argument("--restore", action="store_true")
    args = cli.parse_args()
    if args.save:
        save(location(), args.save)
    else:
        restore(location())
