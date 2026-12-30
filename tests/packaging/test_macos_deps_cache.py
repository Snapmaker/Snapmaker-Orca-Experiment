"""Exercise the self-hosted Mac cache between clean checkouts without running Xcode."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/packaging/macos_deps_cache.py"
ARCHES = ("arm64", "x86_64")
BUILD = """\
set -eu
while [[ "$1" != -a ]]; do shift; done
arch=$2
echo "$arch" >> "$HOME/builds"
if [[ ! -f deps/DL_CACHE/source ]]; then
    echo download >> "$HOME/downloads"
    echo source > deps/DL_CACHE/source
fi
prefix="deps/build/$arch/OrcaSlicer_dep/usr/local"
mkdir -p "$prefix"/{include/boost,lib,bin}
echo "$arch" > "$prefix/include/boost/version.hpp"
echo "$BUILD_TAG" > "$prefix/lib/libboost_system.a"
ln -s libboost_system.a "$prefix/lib/libboost.a"
echo tool > "$prefix/bin/tool"
chmod +x "$prefix/bin/tool"
test "$BUILD_TAG" != broken
"""


class MacOSDepsCacheTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home / "source checkout"
        self.cache = self.home / "Library/Caches/Snapmaker-Orca"
        tools = self.home / "bin"
        tools.mkdir()
        for tool, output in {
            "brew": "installed", "cmake": "cmake version 3.28.4",
            "xcodebuild": "Xcode $XCODE_VERSION", "xcrun": "$SDK_VERSION",
        }.items():
            path = tools / tool
            path.write_text(f'#!/bin/sh\necho "{output}"\n')
            path.chmod(0o755)
        self.env = dict(HOME=str(self.home), PATH=f"{tools}:{os.environ['PATH']}",
                        GITHUB_REPOSITORY_ID="1234", GITHUB_REF="refs/heads/test",
                        CACHE_KEY="recipe-v1", XCODE_VERSION="16.3", SDK_VERSION="15.4", BUILD_TAG="original")
        for path in ("deps/Boost/Boost.cmake", "cmake/module.cmake", ".github/opencv-macos/hook.cmake",
                     "scripts/packaging/prefetch_opencv.sh", "build_release_macos.sh"):
            file = self.repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(BUILD if path == "build_release_macos.sh" else "# fixture\n")
        (self.repo / ".gitignore").write_text("/deps/build\n/deps/DL_CACHE\n")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, env=self.env, check=True)
        self.commit_fixture()

    def commit_fixture(self):
        subprocess.run(["git", "add", "."], cwd=self.repo, env=self.env, check=True)
        subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.org", "commit", "-qm", "Fixture"],
                       cwd=self.repo, env=self.env, check=True)

    def invoke(self, *args, builds=(), fails=False, **env):
        # Each job starts with a clean workspace. Only files outside it survive.
        build = self.repo / "deps/build"
        if build.exists():
            shutil.rmtree(build)
        (self.repo / "deps/DL_CACHE").unlink(missing_ok=True)
        log = self.home / "builds"
        log.write_text("")
        result = subprocess.run([sys.executable, SCRIPT, *args], cwd=self.repo, env={**self.env, **env},
                                text=True, capture_output=True)
        self.assertEqual(result.returncode != 0, fails, result.stdout + result.stderr)
        if fails:
            self.assertTrue(log.read_text(), "Failure must occur during the build")
        else:
            self.assertCountEqual(log.read_text().splitlines(), builds)

    def test_warm_restore_preserves_architecture_symlinks_and_permissions(self):
        self.invoke(builds=ARCHES)
        for arch in ARCHES:
            self.assertFalse((self.repo / "deps/build" / arch).exists())
        self.invoke()
        for arch in ARCHES:
            self.invoke("--arch", arch)
            prefix = self.repo / "deps/build" / arch / "OrcaSlicer_dep/usr/local"
            self.assertEqual((prefix / "include/boost/version.hpp").read_text().strip(), arch)
            self.assertTrue((prefix / "lib/libboost.a").is_symlink())
            self.assertTrue(os.access(prefix / "bin/tool", os.X_OK))

    def test_rebuild_only_the_missing_or_corrupt_slice(self):
        self.invoke(builds=ARCHES)
        next(self.cache.rglob("arm64.tar")).unlink()
        self.invoke(builds=["arm64"])
        next(self.cache.rglob("x86_64.tar")).write_bytes(b"interrupted transfer")
        self.invoke("--arch", "x86_64", builds=["x86_64"])
        self.assertTrue((self.repo / "deps/build/x86_64/OrcaSlicer_dep/usr/local/lib/libboost.a").is_file())
        self.invoke()

    def test_recipe_and_toolchain_changes_rebuild_but_keep_downloads(self):
        self.invoke(builds=ARCHES)
        for name, value in (("CACHE_KEY", "recipe-v2"), ("XCODE_VERSION", "16.4"), ("SDK_VERSION", "15.5")):
            with self.subTest(name=name):
                self.env[name] = value
                self.invoke(builds=ARCHES)
                self.invoke()
        self.assertEqual((self.home / "downloads").read_text().splitlines(), ["download"])

    def test_recipe_and_hook_changes_invalidate_but_app_change_does_not(self):
        self.invoke(builds=ARCHES)
        (self.repo / "app.cpp").write_text("// App-only change\n")
        self.commit_fixture()
        self.invoke()
        for path in ("deps/Boost/Boost.cmake", ".github/opencv-macos/hook.cmake"):
            with self.subTest(path=path):
                (self.repo / path).write_text("set(FIXTURE_VERSION 2)\n")
                self.commit_fixture()
                self.invoke(builds=ARCHES)
        self.assertEqual((self.home / "downloads").read_text().splitlines(), ["download"])

    def test_branches_and_repositories_do_not_share_cache(self):
        self.invoke(builds=ARCHES)
        self.invoke(builds=ARCHES, GITHUB_REF="refs/heads/other")
        self.invoke(builds=ARCHES, GITHUB_REPOSITORY_ID="5678")
        self.invoke()
        self.assertEqual((self.home / "downloads").read_text().splitlines(), ["download"] * 3)

    def test_failed_refresh_preserves_previous_successful_build(self):
        self.invoke(builds=ARCHES)
        self.invoke("--refresh", builds=ARCHES, BUILD_TAG="fresh")
        self.invoke("--refresh", fails=True, BUILD_TAG="broken")
        for arch in ARCHES:
            self.invoke("--arch", arch)
            library = self.repo / "deps/build" / arch / "OrcaSlicer_dep/usr/local/lib/libboost.a"
            self.assertEqual(library.read_text().strip(), "fresh")
