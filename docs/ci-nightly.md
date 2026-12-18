# Test and publish Snapmaker Orca 2.5.0

Use **Actions → CI and Nightly Build** to build Windows x64, macOS universal and Ubuntu 24.04 x86-64 packages. Leave **Publish a nightly pre-release** unchecked to test safely. Only a dispatch on `Snapmaker/Snapmaker-Orca-Experiment` at `release_2.5.0` can publish.

## Enable the schedule once

1. Merge the CI change into `release_2.5.0`. Review its **CI and Nightly Build** run. For a fork PR, GitHub may ask a maintainer to approve the workflow run.
2. On the default branch `main`, add the contents of [the scheduler](../.github/nightly-scheduler.yml) at **`.github/workflows/nightly.yml`** in a separate PR. The filename must match the release branch workflow. This makes the workflow visible under Actions and registers the daily schedule. GitHub only schedules workflows on the default branch.
3. Check that Actions is enabled and repository policies allow the scheduler to request `actions: write` and the publisher to request `contents: write`. Use the built-in `GITHUB_TOKEN`. Keep the old **Build all** schedule on `main` disabled.
4. Run a dry build before the first scheduled time. Select `main` to test the dispatcher, or select `release_2.5.0` to start the build directly. A run on `main` starts a separate run on the release branch. Check the result of that second run.

The scheduler requests publication daily at 20:17 UTC (04:17 the next day in Beijing). GitHub can delay scheduled runs. Each run builds the selected release commit, even if the branch has not changed since the previous night.

## Test a build

| Trigger | Result |
| --- | --- |
| Push to a branch matching `tmp_*-*` | Widget dependency check, Python packaging and CMake tests, standalone C++ tests |
| PR targeting `release_2.5.0` or push to that branch | Checks, three native builds, package verification and checksums |
| Manual dispatch with publication off | Same as a release branch push |
| Scheduled dispatch or explicit publication on the release branch | Verified packages and checksums published as a GitHub pre-release |

After activation, run the following with GitHub CLI to test without publishing.

```bash
repo=Snapmaker/Snapmaker-Orca-Experiment
gh workflow run nightly.yml -R "$repo" --ref release_2.5.0 -f publish=false
gh run list -R "$repo" --workflow nightly.yml --branch release_2.5.0 --limit 5
```

Select the run for the intended commit. Wait for **Verify release contents** to pass and confirm **Publish nightly pre-release** was skipped. In a fresh directory on Linux, download the four files and their checksums.

```bash
gh run watch RUN_ID -R "$repo" --exit-status
gh run download RUN_ID -R "$repo" -n nightly-Linux -D dist
gh run download RUN_ID -R "$repo" -n nightly-macOS -D dist
gh run download RUN_ID -R "$repo" -n nightly-Windows -D dist
gh run download RUN_ID -R "$repo" -n checksums -D dist
(cd dist && sha256sum -c SHA256SUMS)
```

Expect four `OK` lines. The artifacts expire after seven days. Grant the downloaded AppImage execute permission with `chmod +x dist/*.AppImage`. Test builds use no production SnapLog key or Sentry upload credentials. The macOS DMG is not notarized. For a manual smoke test, start the app on the target OS, import a small STL and slice it with a Snapmaker preset.

## Publish a pre-release

Select `release_2.5.0` and check **Publish a nightly pre-release**, or run the following command. This creates a public release after the checks pass.

```bash
gh workflow run nightly.yml -R Snapmaker/Snapmaker-Orca-Experiment --ref release_2.5.0 -f publish=true
```

In **Releases**, verify the **Pre-release** badge, the tested commit and all five assets (AppImage, DMG, installer EXE, portable ZIP and `SHA256SUMS`). Tags follow `v2.5.0-nightly.YYYYMMDD.RUN_ID.ATTEMPT` using the UTC publication date. A rerun gets a new tag and leaves previous releases and the stable **Latest** selection intact.

## Run the checks locally

Use Python 3.11+, Git, CMake 3.28 and a C++17 compiler from the repository root.

```bash
python3 scripts/check_widgets_deps.py
python3 -m unittest discover -v -s tests/packaging
python3 -m unittest discover -v -s tests/cmake
cmake -S tests/macos -B build/watcher-tests
cmake --build build/watcher-tests --parallel 2
ctest --test-dir build/watcher-tests --output-on-failure --no-tests=error
```

Dependency builds produce a one-day archive for the application job and save a cache for later runs. If a dependency archive expires before a retry, re-run all jobs. If a cache is corrupt, delete the affected entry under **Actions → Caches** and re-run all jobs.
