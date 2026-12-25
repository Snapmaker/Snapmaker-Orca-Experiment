# Experiment builds and releases

Merge the CI changes into **Experiment main** first. Merge that main into each active feature
branch before enabling its nightly build. Keep the branch's runtime, dependency locks and
submodule pins. The scheduler uses the workflows on main and checks out the feature's code
and packaging tools. A branch missing the updated tools fails the preliminary checks.

| Entry point | Source and result |
| --- | --- |
| Push or PR | Run packaging, widgets, CMake and uninstall watcher tests. A push to `feature_*` or PR targeting it also builds six packages. PRs use the merge commit. Pushes to main and temporary branches only run checks. |
| **Build all** → Run workflow | Select a non-main branch for a one-off build. Tags and main skip packaging. `build-deps-only` stops after native dependencies. `force-build` bypasses dependency caches and transfers fresh native dependencies within the run. |
| **Experiment Nightly** | Runs from main at 20:17 UTC (04:17 Beijing) or manually. One build per configured branch. A failed build leaves the other branches running. |
| **Experiment Pre-release** | Manual only from protected main. Build a candidate from a permitted feature, validate signatures, wait for independent QA approval and publish those exact files. Disabled by default. |

## Enable a feature

In **Settings → Secrets and variables → Actions → Variables**, set `NIGHTLY_BRANCHES` to
a JSON array of existing branches. Start with `["feature_plugin-mcp"]`. Use at most three
official experiments plus `feature_community`. Names use `feature_` followed by lowercase
letters, digits and hyphen-separated words. An unset variable or `[]` schedules nothing.
Invalid or duplicate names fail the plan. No branch falls back to main.

The default macOS host is `macos-15`. Set `NIGHTLY_MACOS_RUNNER=macos-15-intel` to
use an Intel host. Both build and check a Universal DMG with separate dependency caches.

Each build pins one Git SHA and Beijing date for all jobs. Look for the Windows installer
and portable ZIP, macOS DMG, Ubuntu AppImage, and x86_64 and aarch64 Flatpaks. For example,
`Snapmaker_Orca_Experiment_plugin-mcp_Windows_x64_V2.5.0_20261224_3c482e4.exe`.
Download the packages and matching `checksums` artifact (suffixed by branch for matrix
runs). Extract SHA256SUMS alongside the six files and run `sha256sum -c SHA256SUMS`.
Partial checksums assist diagnosis only. Incomplete builds fail verification.

**Use isolated test machines.** Test artifacts on this public repository can be downloaded
by signed-in users. File names distinguish builds, but the inherited installer can still
detect an existing Snapmaker Orca installation. The packaging changes do not isolate app
identities or disable runtime telemetry.

## Pre-release safeguards

Leave `NIGHTLY_PUBLISH_BRANCHES` unset until signing, notarization and application
coexistence are in place. Current unsigned builds cannot pass the signature checks.
This workflow never imports production signing or telemetry secrets.

1. Require at least one PR approval via active rulesets on main and the selected feature.
   Create the `nightly-release` environment, restrict deployments to main, require
   independent reviewers and prevent self-review. Set `NIGHTLY_PUBLISH_BRANCHES` to a
   separate JSON list of authorized feature branches.
2. Run **Experiment Pre-release** from main with the feature branch, positive revision
   and bilingual notes. Use revision 1 on a new base and increment per feature.
3. Inspect the run summary. Review the exact source diff against the official base tag.
   Check all six hashes, installation, coexistence, slicing, the feature and rollback on the
   candidate before approving. A Windows installer signature and signed, stapled DMG are
   required. A rerun cannot reuse an approval.
4. The publisher verifies that the base version has a public, stable upstream release,
   recalculates the approved checksums and creates a fresh tag at the tested commit,
   e.g. `v2.5.0-plugin-mcp.1`. It never moves an existing tag or updates Latest.
   If upload fails after tag creation, inspect the draft and reserved tag. Do not
   reassign that revision to another build.
