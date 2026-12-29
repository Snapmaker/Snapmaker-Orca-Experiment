# Snapmaker Orca Experiment

**English** · [简体中文](./README.zh-CN.md)

**Try new [Snapmaker Orca](https://github.com/Snapmaker/OrcaSlicer) features before they reach the stable release and help shape how they work.**

Pick an experiment and try it on a model you've printed before. Did you spend less time adjusting settings? Did the lettering come out sharper? Share side-by-side previews or photos of your prints and tell us what could still be better.

You can also **contribute code** to improve an existing feature or build a new slicing tool with the community.

**[Find an experimental build](#download)** · [Installation guide](#how-to-install) · [Explore plugins and MCP](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/tree/feature_plugin-mcp) · [Build from source](#how-to-compile) · [Feedback and contributions](#feedback-and-contributions)

# Features and branches

**Snapmaker Orca Insiders** is the experimental edition of Snapmaker Orca. You can install it alongside the stable release. Each experiment ships separately, and its source code may be available before the first build. Choose a feature below to explore its branch or find its package identifier in the filename.

| Experiment | Source branch | Package identifier |
| --- | --- | --- |
| **Plugins and MCP**<br>Install, run, and manage plugins locally. Connect an AI client that supports MCP and ask it, “Check my current layer height and infill density, then wait for my confirmation before slicing.” | [`feature_plugin-mcp`](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/tree/feature_plugin-mcp) | `MCP_Plugin` |
| **AI Assistant** (planned)<br>New to slicing and unsure which settings to adjust? Let the assistant tune print settings for your model. You can review and undo the changes. | `feature_ai-assistant` | `AI_Assistant` |
| **Mixed nozzle sizes** (planned)<br>Use different nozzle sizes in one print and set layer height and line width independently for each extruder. For a sign, use a larger nozzle to print the base quickly and a smaller one for crisp lettering. | `feature_mixed-nozzle` | `Mixed_Nozzle` |
| **Community contributions** (planned)<br>Submit a new feature in a pull request (PR) for others to try, or test a feature from another contributor and help improve it. | `feature_community` | `Community` |

The `main` branch tracks [upstream Snapmaker Orca](https://github.com/Snapmaker/OrcaSlicer/tree/main) and maintains the shared packaging tools. Insiders builds come from individual experiment branches.

# Download

### Experimental builds

Insiders and Nightly test builds are currently available only through GitHub Actions. A branch may have source code available before its first downloadable build.

📦 **[Insiders build](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/actions/workflows/experiment-build.yml)** · **[Experiment Nightly](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/actions/workflows/nightly-scheduler.yml)**

1. Sign in to GitHub and open a successful run that produced packages for the feature you want to try.
2. Under **Artifacts**, download the package for your feature and platform within **7 days**. Look for `MCP_Plugin` for plugins and MCP. A package marked `CI_Build` is a separate test build.
3. To verify your download, get the latest complete `checksums-<variant>-<attempt>` artifact for the same run and feature. Use the attempt number from the most recent successful **Verify six application packages** job.
4. Compare the package's SHA-256 hash with its entry in `SHA256SUMS`.

**Re-run failed jobs** can reuse packages from earlier attempts. For example, if the Windows package for `MCP_Plugin` was built on attempt 1 and all six packages passed verification on attempt 2, use `checksums-MCP_Plugin-2` for Windows too. Artifacts starting with `checksums-partial-` are for diagnostics only.

In `Snapmaker_Orca_Insiders_Windows_x64_V2.5.0_MCP_Plugin_R1.exe`, `R1` is the revision for that feature and base version. If packages share a filename, check `manifest.json` in the checksum artifact for the source commit (`source_sha`) and the artifact ID under `files`.

### Pre-releases (planned)

Once code signing and macOS notarization are in place, we plan to publish approved experimental builds as **pre-releases** on [GitHub Releases](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/releases).

### Stable release

📥 **[Download the latest stable version of Snapmaker Orca](https://github.com/Snapmaker/OrcaSlicer/releases/latest)**

# How to install

Insiders builds can run alongside the stable version. Each feature has its own settings directory. On first launch, Insiders may copy compatible settings and user presets from the stable version. Later changes stay separate.

### Windows (x64)

1. Download the `.exe` installer or the `portable` ZIP.
2. Run the installer and follow the prompts. For the portable version, extract the entire ZIP and open the launcher in the `Snapmaker_Orca` folder. For example, the MCP launcher is `snapmaker-orca-mcp-plugin.exe`.

### macOS (Apple silicon and Intel)

1. Open the `Mac_universal` DMG and drag the **Snapmaker Orca Insiders** app for your feature into **Applications**.
2. Open the app from **Applications**. Test builds are unsigned. If macOS blocks the app, verify the source and build before allowing it in **System Settings → Privacy & Security**.

### Linux

- **AppImage** (Ubuntu 24.04, x86_64) — Make the downloaded file executable and run it.
- **Flatpak** (x86_64 or aarch64) — Choose the bundle for your CPU and install it with Flatpak. Open the app from your application menu.

Run the commands for your package, replacing the example filename with the file you downloaded.

```bash
# AppImage
chmod +x ./Insiders.AppImage
./Insiders.AppImage
```

```bash
# Flatpak
flatpak install --user ./Insiders.flatpak
```

# How to compile

Start from the feature branch you want to build. For example, to work on plugins and MCP, run the following commands with Git LFS installed.

```bash
git clone --branch feature_plugin-mcp https://github.com/Snapmaker/Snapmaker-Orca-Experiment.git
cd Snapmaker-Orca-Experiment
git submodule update --init --recursive
git lfs pull
```

Run the commands for your platform from the repository root. Replace `MCP_Plugin` with the package identifier for your branch. Make sure `python` is available on Windows or `python3` on macOS and Linux.

- **First build** — After cloning or when project dependencies change, build the dependencies and the application together. This step builds the bundled Python 3.12.13 runtime required by `feature_plugin-mcp`.
- **Incremental build** — When only the application code has changed, reuse the existing dependencies.

### Windows (Developer PowerShell for Visual Studio 2022)

**First build**

```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
.\build_release_vs2022.bat
```

**Incremental build**

```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
.\build_release_vs2022.bat slicer
```

### macOS (Xcode and Ninja)

**First build**

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin bash build_release_macos.sh -x
```

**Incremental build**

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin bash build_release_macos.sh -sx
```

### Linux (Ubuntu)

**First build** — Run `-u` separately to install system packages with `sudo`. Then use `-dsi` to build the project dependencies, compile the application, and create the AppImage.

```bash
./build_linux.sh -u
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_linux.sh -dsi
```

**Incremental build** — The `-r` flag skips the memory and disk space checks. Use `-si` to keep those checks enabled.

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_linux.sh -isr
```

See the [Insiders build guide (in Chinese)](./docs/experiment-variant-ci-guide.md) for packaging and release instructions. The universal DMG helper requires a branch with the Insiders packaging scripts.

# Feedback and contributions

Share your results and feature suggestions in [Snapmaker Orca Discussions](https://github.com/Snapmaker/OrcaSlicer/discussions). For help using the slicer, ask in the [OrcaSlicer Discord](https://discord.gg/P4VE9UY9gJ).

To help others reproduce your results, include the experiment branch, commit or Actions run link, printer model, nozzle size, and settings you changed. Side-by-side slicing previews or photos of your prints help show the difference.

To contribute code, open a [pull request in this repository](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/pulls).

# License and credits

Snapmaker Orca builds on OrcaSlicer, Bambu Studio, PrusaSlicer, and Slic3r, and incorporates features from SuperSlicer. It is licensed under the [GNU AGPL v3](./LICENSE.txt).

Justin Levine (@freejstnalxndr) designed the OrcaSlicer logo. The pressure advance calibration pattern test adapts Andrew Ellis’s GPL v3 generator, based on work by Sineos for Marlin. The optional Bambu networking plugin uses proprietary Bambu Lab libraries.
