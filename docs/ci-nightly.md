# Build Snapmaker Orca on any compatible branch

Use **Actions → CI and Nightly Build → Run workflow**, select the branch containing the workflow and leave **Request approval** unchecked. The run title identifies the ref and commit. The workflow builds the selected source, reads `Snapmaker_VERSION` from its `version.inc` and uploads four packages plus `SHA256SUMS` for seven days. No production key or publication permission is needed to build.

The Actions menu and scheduled dispatcher become available after the workflow files reach the default branch. Until then, use a PR or branch push. Keep the legacy **Build all** schedule disabled.

## What runs

| Event | Result |
| --- | --- |
| Push to a branch matching `tmp_*-*` | Fast checks only. Opening or updating a PR from it also runs the full build. |
| Other branch push, or PR targeting any branch | Checks, three builds and package verification. A push with an open PR can trigger both the branch and merge-ref builds. |
| Manual run on a branch | Same build. Publication is off by default. |
| Schedule nightly builds | Dispatches one artifact-only run per configured branch. The scheduler itself never requests publication. |
| Tag push or branch deletion | No package build. |

| Runner | Verified deliverable | Scope |
| --- | --- | --- |
| Ubuntu 24.04 x86-64 | AppImage | Extracts the image and checks AppRun and the slicer executable |
| Windows Server 2022 x64 | Installer EXE and portable ZIP | Checks the staged executable, ZIP integrity and presence of both packages |
| macOS 15 | Universal DMG | Checks arm64 and x86_64 on the app binary and verifies the disk image. No Apple notarization. |

The default Nightly macOS host is `macos-15-intel`. If Intel capacity is unavailable, set the repository variable `NIGHTLY_MACOS_RUNNER` to `macos-15` for Apple Silicon and start a fresh build. Removing the variable restores Intel. Each host uses a separate cache. Both build the same universal application.

The verifier requires exactly four nonempty regular files matching the version. Filenames follow the same convention on each branch. Download each run to its own directory. Actions artifacts in a public repository are accessible to signed-in readers.

**Flatpak is outside this four-package workflow.** The separate manual `build_all.yml` retains x86_64 and aarch64 Flatpak jobs and their SnapLog key requirement. These jobs are not part of the nightly checksums, tests or pre-release. Do not add production credentials to experimental builds. Plugin loading, MCP requests and real slicing also need application-level tests.

## Sync to another branch

Merge the release branch normally when bringing the application back to the default branch. Keep **both** `.github/workflows/nightly.yml` (builder) and `.github/workflows/nightly-scheduler.yml` (dispatcher). Do not replace the builder with an old scheduler template. Resolve application conflicts in the integration PR and check the resulting `version.inc`.

For a CI-only sync, create a clean topic branch from the destination. Cherry-pick the single CI commit if the workflows have the same base. If the destination uses older workflows, compare and import the ten paths together. The example below uses Bash and reads the reviewed CI revision from PR #2. After merging, use the reviewed merge SHA as the source instead.

```bash
git fetch origin refs/pull/2/head
source_sha=$(git rev-parse FETCH_HEAD)
paths=(
  .github/workflows/{ci,nightly,nightly-scheduler}.yml
  .github/workflows/{build_all,build_check_cache,build_deps,build_orca}.yml
  scripts/packaging/prepare_nightly.py
  tests/packaging/test_prepare_nightly.py
  docs/ci-nightly.md
)
git diff HEAD "$source_sha" -- "${paths[@]}"
```

Review local workflow customizations first. The next command replaces those paths on the topic branch. Reconcile branch-specific steps before committing and opening the PR.

```bash
git restore --source="$source_sha" --staged --worktree -- "${paths[@]}"
git diff --cached --check
git diff --cached --stat
```

Keep the destination's dependencies, submodule pins, version, resources and native packaging scripts. The branch must supply `build_linux.sh`, `build_release_vs2022.bat`, `build_release_macos.sh`, the existing Windows installer/ZIP tooling and the reusable `sentry_cli.yml` used by the legacy workflow. Check the expected names and locations in [build_orca.yml](../.github/workflows/build_orca.yml) and [prepare_nightly.py](../scripts/packaging/prepare_nightly.py). If a branch changes the packaging contract, update both files and their tests together.

### Branch differences at the sync rehearsal

| Snapshot | Result of applying the CI files | Remaining work |
| --- | --- | --- |
| `release_2.5.0` at `41b41b3` | 2.5.0, all fast checks available | Review the full PR build before merging |
| `main` at `06ffba4` | 2.4.3 before backflow. Old `build_all.yml` and `build_orca.yml` conflict on a CI-only cherry-pick. Importing the file set works. Only packaging tests exist here. | For normal 2.5.0 backflow, the same 18 non-CI files conflict with and without this change. Resolve them separately, including `version.inc`, the Connect lock, wxWidgets and G-code changes. All ten CI paths merge cleanly. |
| `feature_plugin-mcp` at `3c482e4` | 2.5.0, clean CI patch and all fast checks available. Its own source already restores `is_closing()`, stages Python and uv in the AppImage and updates the macOS Python build. | Rebuild with its own dependencies. Check bundled Python and uv, load a plugin, exercise `--mcp-stdio` and slice on each OS. An offline MCP handshake alone cannot prove plugin loading. |
| Other branches | No branch name or version edits required for the same package layout | Verify native scripts, package names and any additional runtime requirements |

The rehearsal used isolated Git trees and synthetic package files for version checks. Passing those checks alone does not certify runnable installers.

## Daily targets

The separate [scheduler](../.github/workflows/nightly-scheduler.yml) runs on the default branch of `Snapmaker/Snapmaker-Orca-Experiment` at 20:17 UTC (04:17 the next day in Beijing). It runs even if the source has not changed. GitHub may delay scheduled jobs.

- With **no** `NIGHTLY_BRANCHES` variable, it builds the repository default branch.
- To select other branches, set **Settings → Secrets and variables → Actions → Variables → New repository variable**. Set `NIGHTLY_BRANCHES` to a JSON array of distinct, exact branch names, for example `["main","feature_plugin-mcp","release_2.5.0"]`. This replaces the default list. Each target must already contain the builder. Slashes are supported. Use only trusted branches.
- To test the list, run **Schedule nightly builds** on the default branch. Check each downstream **CI and Nightly Build** run. Dispatch success only confirms acceptance. One missing branch does not cancel sibling jobs.
- Remove a branch from the list to stop its daily builds. To pause all daily runs, disable **Schedule nightly builds**. Removing the variable restores the default target.

## Verify an artifact-only run

After activating the workflows, run the following from Bash with an authenticated GitHub CLI. Choose the desired branch.

```bash
repo=Snapmaker/Snapmaker-Orca-Experiment
branch=feature_plugin-mcp
gh workflow run nightly.yml -R "$repo" --ref "$branch" -f publish=false
gh run list -R "$repo" --workflow nightly.yml --branch "$branch" --limit 5 \
  --json databaseId,headSha,status,conclusion,url
```

Match the run ID to the expected commit. Confirm **Verify release contents** succeeded and both publication jobs were skipped. On Linux, download and verify the files.

```bash
set -e
read -r -p "Run ID: " run_id
gh run watch "$run_id" -R "$repo" --exit-status
dist=$(mktemp -d "$PWD/nightly-$run_id.XXXXXX")
for artifact in nightly-Linux nightly-macOS nightly-Windows checksums
do
  gh run download "$run_id" -R "$repo" -n "$artifact" -D "$dist"
done
(cd "$dist" && sha256sum -c SHA256SUMS)
```

Expect four `OK` lines. Restore execute permission with `chmod +x "$dist"/*.AppImage`. Install or extract each package on its target OS, import a small model and slice with a Snapmaker preset. Check for extrusion moves in the G-code. Cold builds prefetch the branch’s pinned OpenCV tarball with bounded retries for rate limiting, then check the recipe’s SHA-256. Dependency archives expire after one day. Re-run all jobs if a retry needs an expired archive.

## Publication safeguards for administrators

**Leave `NIGHTLY_PUBLISH_BRANCH` unset to block public releases.** The schedule list never authorizes publication. Changing the default branch or merging the workflow into it grants no publication rights.

1. Create an **Active** branch ruleset under **Settings → Rules → Rulesets** for the intended publication branch. Require a PR and at least one approval, dismiss stale approvals, block force pushes and keep bypasses empty. Classic protection alone does not satisfy the active rules API check.
2. Under **Settings → Environments**, create `nightly-release`. Set **Required reviewers**, enable **Prevent self-review**, disable administrator bypass and restrict deployment to that one branch under **Selected branches and tags**. Protect the workflow files from direct edits.
3. Confirm that the dispatcher can use `actions: write` and only the environment-gated publisher needs `contents: write` in the nightly workflow. After approving the branch for public distribution, set the repository variable `NIGHTLY_PUBLISH_BRANCH` to its exact name. This is a single case-sensitive value, without a ref prefix or wildcard. Remove it to disable new publication requests and cancel any pending deployments when revoking access.
4. To request a pre-release, a human starts **CI and Nightly Build** directly on that branch and checks **Request approval**. A separate reviewer checks the tested SHA and packages in **Review deployments**. Reject the deployment to test without publishing. A new request requires a fresh run. Missing configuration or failed policy checks block publication.

An approved release uses the tested commit and tag `v<version>-nightly.YYYYMMDD.RUN_ID.ATTEMPT`. It contains the four packages and checksum manifest and keeps the previous stable Latest selection.

## Local checks

Use Python 3.11+, Git, Bash, CMake 3.28, a C++17 compiler and actionlint. Packaging tests are mandatory. Run each branch-specific suite when its entry point exists. A failing suite stops CI.

```bash
set -e
actionlint .github/workflows/{ci,nightly,nightly-scheduler,build_all,build_check_cache,build_deps,build_orca}.yml
python3 -m unittest discover -v -s tests/packaging
if test -f scripts/check_widgets_deps.py; then python3 scripts/check_widgets_deps.py; fi
if compgen -G 'tests/cmake/test_*.py' >/dev/null; then python3 -m unittest discover -v -s tests/cmake; fi
if test -f tests/macos/CMakeLists.txt; then
  cmake -S tests/macos -B build/watcher-tests
  cmake --build build/watcher-tests --parallel 2
  ctest --test-dir build/watcher-tests --output-on-failure --no-tests=error
fi
```
