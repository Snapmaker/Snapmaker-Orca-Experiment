# Snapmaker Orca Experiment

**简体中文** · [English](./README.md)

**抢先体验 [Snapmaker Orca](https://github.com/Snapmaker/OrcaSlicer) 正式版尚未推出的新功能，和我们一起把它们做得更好。**

选一个你打印过的模型，试试这里的实验功能。调参时省了哪些步骤？模型上的小字打得更清楚了吗？欢迎分享切片预览或打印成品的对比图，告诉我们哪里还能改进。

你也可以**直接参与开发**，和社区一起完善已有功能，或把自己的创意做成新的切片工具。

**[查找实验版](#下载)** · [安装指南](#如何安装) · [探索插件与 MCP](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/tree/feature_plugin-mcp) · [从源码编译](#如何编译) · [反馈与贡献](#反馈与贡献)

# 实验功能与分支

**Snapmaker Orca Insiders** 是 Snapmaker Orca 的实验版，可以和正式版同时安装。各项实验独立发布，源码可能先于安装包开放。选择感兴趣的功能后，你可以查看对应分支的源码，或按下表中的标识查找安装包。

| 实验功能 | 开发分支 | 安装包标识 |
| --- | --- | --- |
| **插件与 MCP**<br>在本地安装、运行和管理插件。连接支持 MCP 的 AI 客户端后，你可以试试“帮我核对当前的层高和填充密度，等我确认后再切片”这样的指令。 | [`feature_plugin-mcp`](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/tree/feature_plugin-mcp) | `MCP_Plugin` |
| **AI 助手**（规划中）<br>第一次切片，不确定该调哪些参数？AI 助手会根据模型特点帮你调优工艺参数。你可以查看每项调整，也可以撤销改动。 | `feature_ai-assistant` | `AI_Assistant` |
| **混口径打印**（规划中）<br>在同一次打印中搭配不同口径的喷嘴，并为每个挤出机单独设置层高、线宽等参数。比如打印门牌时，用大口径喷嘴快速打印底板，用小口径喷嘴打出清晰的文字。 | `feature_mixed-nozzle` | `Mixed_Nozzle` |
| **社区贡献**（规划中）<br>通过 Pull Request（PR）提交你开发的新功能，邀请其他用户试用。也欢迎你参与测试，帮助其他贡献者改进他们的功能。 | `feature_community` | `Community` |

`main` 分支跟进 [Snapmaker Orca 主仓](https://github.com/Snapmaker/OrcaSlicer/tree/main) 的开发进度，并维护共用的打包工具。实验版从各实验分支单独构建。

# 下载

### 实验版

目前，Insiders 和 Nightly 测试包仅通过 GitHub Actions 提供。部分分支已开放源码，可能暂时没有可下载的安装包。

📦 **[Insiders 构建](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/actions/workflows/experiment-build.yml)** · **[Nightly 每日构建](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/actions/workflows/nightly-scheduler.yml)**

1. 登录 GitHub，打开一条成功生成目标功能安装包的构建记录。
2. 在页面底部的 **Artifacts** 中，按功能标识和操作系统下载测试包。测试包保留 **7 天**。例如，体验插件与 MCP 请找文件名带 `MCP_Plugin` 的包。`CI_Build` 是另一套独立的测试包。
3. 如需校验，请在同一条构建记录中下载该功能最新的完整校验包 `checksums-<安装包标识>-<尝试序号>`。尝试序号以 **Verify six application packages** 任务最近一次成功时的序号为准。
4. 将安装包的 SHA-256 值与 `SHA256SUMS` 中的对应记录比对。

选择 **Re-run failed jobs** 时，工作流会复用此前已成功生成的安装包。例如，`MCP_Plugin` 的 Windows 包在第 1 次尝试时就已生成，全部 6 个包在第 2 次尝试时才通过校验。这时，Windows 包也应使用 `checksums-MCP_Plugin-2` 校验。以 `checksums-partial-` 开头的产物仅供排查问题。

以 `Snapmaker_Orca_Insiders_Windows_x64_V2.5.0_MCP_Plugin_R1.exe` 为例，`R1` 是该功能在这个基础版本下的修订号。遇到同名安装包时，可在校验包的 `manifest.json` 中核对源码提交号（`source_sha`）和 `files` 下对应文件的产物 ID。

### 预发布版（计划中）

接入代码签名和 macOS 公证后，我们计划在 [GitHub Releases](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/releases) 发布通过审核的实验版，并标记为 **Pre-release**。

### 正式版

📥 **[下载 Snapmaker Orca 最新正式版](https://github.com/Snapmaker/OrcaSlicer/releases/latest)**

# 如何安装

实验版可与正式版并存，各实验功能使用独立的配置目录。首次启动时，实验版可能会从正式版复制兼容的配置和用户预设。之后各版本的修改互不影响。

### Windows（x64）

1. 下载 `.exe` 安装包或文件名带 `portable` 的便携版 ZIP。
2. 安装版按提示完成安装。便携版请完整解压，再打开 `Snapmaker_Orca` 文件夹中的启动程序。例如，插件与 MCP 版的启动程序为 `snapmaker-orca-mcp-plugin.exe`。

### macOS（Apple 芯片和 Intel 芯片）

1. 打开文件名带 `Mac_universal` 的 DMG，将对应功能的 **Snapmaker Orca Insiders** 应用拖入“应用程序”文件夹。
2. 从“应用程序”启动。测试包未经签名。如果 macOS 阻止打开，请先核实下载来源和构建记录，确认可信后再前往“系统设置 → 隐私与安全性”允许打开。

### Linux

- **AppImage**（Ubuntu 24.04，x86_64）：为下载的文件添加执行权限，然后运行。
- **Flatpak**（x86_64 或 aarch64）：选择与处理器架构匹配的包，用 Flatpak 安装后从应用菜单启动。

按包格式选择下面一组命令，将示例文件名替换为实际下载的文件名。

```bash
# AppImage
chmod +x ./Insiders.AppImage
./Insiders.AppImage
```

```bash
# Flatpak
flatpak install --user ./Insiders.flatpak
```

# 如何编译

请从目标功能分支构建。以插件与 MCP 为例，安装 Git LFS 后运行以下命令。

```bash
git clone --branch feature_plugin-mcp https://github.com/Snapmaker/Snapmaker-Orca-Experiment.git
cd Snapmaker-Orca-Experiment
git submodule update --init --recursive
git lfs pull
```

请在仓库根目录执行对应平台的命令。构建其他功能时，将 `MCP_Plugin` 替换为目标分支的安装包标识。请确保在 Windows 上可以运行 `python`，在 macOS 和 Linux 上可以运行 `python3`。

- **首次构建**适用于刚克隆仓库或项目依赖有变化的情况。脚本会先构建项目依赖，包括 `feature_plugin-mcp` 所需的内置 Python 3.12.13，再编译应用。
- **增量构建**适用于仅修改应用代码的情况。脚本会复用已有依赖。

### Windows（Visual Studio 2022 开发者 PowerShell）

**首次构建**

```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
.\build_release_vs2022.bat
```

**增量构建**

```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
.\build_release_vs2022.bat slicer
```

### macOS（Xcode 和 Ninja）

**首次构建**

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin bash build_release_macos.sh -x
```

**增量构建**

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin bash build_release_macos.sh -sx
```

### Linux（Ubuntu）

**首次构建**时，先单独运行 `-u`，脚本会通过 `sudo` 安装系统软件包。再用 `-dsi` 构建项目依赖、编译应用并生成 AppImage。

```bash
./build_linux.sh -u
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_linux.sh -dsi
```

**增量构建**命令中的 `-r` 会跳过内存和磁盘空间检查。如需保留检查，请将 `-isr` 改为 `-si`。

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_linux.sh -isr
```

打包与发布流程见[实验版打包指南](./docs/experiment-variant-ci-guide.md)。使用通用 DMG 打包脚本前，请确认当前分支已包含 Insiders 打包工具。

# 反馈与贡献

欢迎在 [Snapmaker Orca Discussions](https://github.com/Snapmaker/OrcaSlicer/discussions) 分享试用反馈和功能建议。使用切片软件时遇到操作问题，也可以在 [OrcaSlicer Discord](https://discord.gg/P4VE9UY9gJ) 提问。

请附上实验分支、提交号或 Actions 构建链接，并注明打印机型号、喷嘴口径和调整过的参数，方便其他人复现。切片预览或打印成品的对比图能让大家更直观地看到变化。

贡献代码请向[本仓库提交 Pull Request](https://github.com/Snapmaker/Snapmaker-Orca-Experiment/pulls)。

# 许可与致谢

Snapmaker Orca 源自 OrcaSlicer、Bambu Studio、PrusaSlicer 和 Slic3r，也沿用了 SuperSlicer 的部分功能。项目采用 [GNU AGPL v3](./LICENSE.txt) 许可。

OrcaSlicer 标志由 Justin Levine（@freejstnalxndr）设计。压力提前校准图案测试改编自 Andrew Ellis 以 GPL v3 发布的生成器，其原型由 Sineos 为 Marlin 开发。可选的 Bambu 网络插件使用 Bambu Lab 的专有库。
