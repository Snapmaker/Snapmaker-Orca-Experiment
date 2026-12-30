"""Prepare persistent native dependencies or restore one slice on a trusted Mac runner."""

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ARCHES = ("x86_64", "arm64")
BUILD = Path("deps/build")
PREFIX = "OrcaSlicer_dep"
DEPLOYMENT_TARGET = "10.15"


def cache_root():
    # A fixed slot per repository and ref bounds disk use across dependency upgrades.
    scope = f"{os.environ['GITHUB_REPOSITORY_ID']}:{os.environ['GITHUB_REF']}"
    return Path.home() / "Library/Caches/Snapmaker-Orca" / hashlib.sha256(scope.encode()).hexdigest()


def fingerprint():
    # Include paths/modes and the OpenCV hook missing from the hosted hashFiles input.
    recipe = subprocess.check_output([
        "git", "ls-tree", "-r", "-z", "HEAD", "--", "deps", "cmake", ".github/opencv-macos",
        "build_release_macos.sh", "scripts/packaging/macos_deps_cache.py", "scripts/packaging/prefetch_opencv.sh",
    ])
    parts = [os.environ["CACHE_KEY"], str(Path.cwd()), DEPLOYMENT_TARGET, os.uname().machine]
    for cmd in (["xcodebuild", "-version"], ["xcrun", "--sdk", "macosx", "--show-sdk-version"],
                ["cmake", "--version"]):
        parts.append(subprocess.check_output(cmd, text=True).strip())
    return hashlib.sha256(recipe + "\0".join(parts).encode()).hexdigest()


def checksum(archive):
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def complete(prefix):
    local = prefix / "usr/local"
    return all((local / d).is_dir() and any((local / d).iterdir()) for d in ("include", "lib"))


def valid(archive, key):
    try:
        stamp = archive.with_suffix(".sha256").read_bytes()
        return stamp.startswith(key.encode() + b" ") and stamp == f"{key} {checksum(archive)}\n".encode()
    except FileNotFoundError:
        return False


def publish(archive, key):
    directory = BUILD / archive.stem
    if not complete(directory / PREFIX):
        raise RuntimeError(f"Incomplete dependency installation for {archive.stem}")
    # Publish only after tar and hashing succeed. An interrupted pair fails validation.
    with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
        staged = Path(tmp) / archive.name
        subprocess.run(["tar", "-cf", staged, "-C", directory, PREFIX], check=True)
        stamp = staged.with_suffix(".sha256")
        stamp.write_text(f"{key} {checksum(staged)}\n", encoding="ascii")
        staged.replace(archive)
        stamp.replace(archive.with_suffix(".sha256"))


def restore(archive):
    directory = BUILD / archive.stem
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        result = subprocess.run(["tar", "-xf", archive, "-C", tmp])
        prefix = Path(tmp) / PREFIX
        if result.returncode or not complete(prefix):
            return False
        prefix.rename(directory / PREFIX)
    return True


def build(root, missing, key, keep_install):
    downloads = root / "downloads"
    downloads.mkdir(exist_ok=True)
    # CMake ExternalProject rechecks the recipe's URL_HASH before reusing an archive.
    link = Path("deps/DL_CACHE")
    link.symlink_to(downloads, target_is_directory=True)
    try:
        subprocess.run(["brew", "install", "automake", "texinfo", "libtool"], check=True)
        subprocess.run(["bash", "scripts/packaging/prefetch_opencv.sh"], check=True)
        env = dict(os.environ, OPENCV_CMAKE_HOOKS_DIR=str(Path.cwd() / ".github/opencv-macos"))
        for archive in missing:
            arch = archive.stem
            directory = BUILD / arch
            # Only remove scratch space we created in this checkout.
            cleanup = not keep_install and not directory.exists()
            print(f"Building local dependencies for {arch}", flush=True)
            subprocess.run(["bash", "build_release_macos.sh", "-dx", "-a", arch, "-t", DEPLOYMENT_TARGET, "-1"],
                           env=env, check=True)
            publish(archive, f"{key}-{arch}")
            print(f"Saved local dependencies for {arch}", flush=True)
            if cleanup:
                shutil.rmtree(directory)
    finally:
        link.unlink()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--arch", choices=ARCHES, help="Restore this slice after checkout, rebuilding on a miss")
    mode.add_argument("--refresh", action="store_true", help="Recompile both dependency trees")
    args = cli.parse_args()

    root = cache_root()
    cache = root / "dependencies"
    cache.mkdir(parents=True, exist_ok=True)
    key = fingerprint()
    print(f"Local Mac dependency key: {key}", flush=True)
    missing = []
    for arch in ((args.arch,) if args.arch else ARCHES):
        archive = cache / f"{arch}.tar"
        if not args.refresh and valid(archive, f"{key}-{arch}") and (not args.arch or restore(archive)):
            print(f"Local dependency cache hit: {arch}", flush=True)
        else:
            print(f"Local dependency cache {'refresh' if args.refresh else 'miss'}: {arch}", flush=True)
            missing.append(archive)
    if missing:
        build(root, missing, key, keep_install=args.arch is not None)


if __name__ == "__main__":
    main()
