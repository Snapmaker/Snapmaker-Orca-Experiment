# Snapmaker Orca Insiders 实验分支打包指南

在 `Snapmaker/Snapmaker-Orca-Experiment` 使用 [Insiders build](../.github/workflows/experiment-build.yml) 打包。主仓 `Snapmaker/OrcaSlicer` 专用的 `Build all` 在实验仓保持禁用。实验构建不使用主仓签名凭据或 SnapLog 密钥。

## 一、在实验分支出包

1. 在实验仓 `main` 的 [branches.json](../.github/experiment/branches.json) 登记分支与变体名，例如 `"feature_plugin-mcp": "MCP_Plugin"`。定时构建与预发布都使用这份登记表。
2. 将实验仓 `main` 的登记表、工作流、打包脚本和应用隔离改动同步到目标分支。
3. 将仓库变量 `EXPERIMENT_CI_ENABLED` 设为 `true` 后才会完整打包。未开启时，Push 和 PR 仍会运行快速检查。
4. 在 **Actions → Insiders build → Run workflow** 选择 `feature_plugin-mcp`，留空 `temporary-variant`。也可以使用 GitHub CLI。

```bash
gh workflow run experiment-build.yml \
  --repo Snapmaker/Snapmaker-Orca-Experiment \
  --ref feature_plugin-mcp
```

| 场景 | 操作或构建来源 |
| --- | --- |
| 已登记的功能分支 | 推送时构建该提交。PR 的目标是功能分支时，构建 PR 的合并结果。 |
| 临时分支 | 手动选择如 `tmp_main-nightly` 的分支，填写独立的 `temporary-variant`，例如 `Dev_Plugin`。 |
| 只构建原生依赖 | 勾选 `build-deps-only`，跳过应用和 Flatpak 打包。 |
| 只构建 Mac | 勾选 `macos-only`，编译两个架构，合并并校验通用 DMG，跳过其他平台和六包校验。 |
| 重新构建 | 勾选 `force-build`，绕过依赖和 Flatpak 缓存。 |

`main` 和标签不能直接作为实验包的源码分支。`feature_` 开头的分支必须先登记，临时名称不能占用已登记的应用身份。依赖缓存按来源、分支、运行环境、架构和构建文件区分。

## 二、Nightly、包名与修订号

[Experiment Nightly](../.github/workflows/nightly-scheduler.yml) 由受保护的 `main` 每天北京时间 04:17 调度，也可以手动运行。将仓库变量 `NIGHTLY_BRANCHES` 设为 JSON 数组，例如 `["feature_plugin-mcp"]`。最多选择三个已登记的实验分支，另可加入 `feature_community`。留空或设为 `[]` 即跳过打包。

Nightly 只上传测试产物，不创建标签或 Release。下列六个文件展示了 `MCP_Plugin` 在 2.5.0 首次预发布前的包名。

```text
Snapmaker_Orca_Insiders_Windows_x64_V2.5.0_MCP_Plugin_R1.exe
Snapmaker_Orca_Insiders_Windows_x64_portable_V2.5.0_MCP_Plugin_R1.zip
Snapmaker_Orca_Insiders_Mac_universal_V2.5.0_MCP_Plugin_R1.dmg
Snapmaker_Orca_Insiders_Linux_ubuntu_2404_x86_64_V2.5.0_MCP_Plugin_R1.AppImage
Snapmaker_Orca_Insiders_Linux_flatpak_x86_64_V2.5.0_MCP_Plugin_R1.flatpak
Snapmaker_Orca_Insiders_Linux_flatpak_aarch64_V2.5.0_MCP_Plugin_R1.flatpak
```

**每个分支、每个基础版本独立从 R1 开始。** CI 和 Nightly 只预览下一个修订号。预发布创建 `v2.5.0-plugin-mcp.1` 后，同一分支的 2.5.0 下一次使用 R2。其他分支和新基础版本分别计数。已经创建的标签即使发布失败也会占号。

成功构建会同时提供 `SHA256SUMS` 和 `manifest.json`。测试包和 macOS 架构中间包保留 7 天。同名文件用运行链接和清单中的提交 SHA 区分。

CI 和 Nightly 部分失败时，选择 **Re-run failed jobs**。工作流会复用本次运行中锁定源码后已成功上传的包，重建的平台按原文件名覆盖，并重新校验六个包。产物过期或缺失时，选择 **Re-run all jobs** 重新锁定源码并完整构建。Nightly 此时会重新读取分支最新提交。预发布失败后仍需重新发起审批和构建。

## 三、在本地构建

在仓库根目录运行。相同变体的 CI 包和本地包使用相同的数据目录。需要独立调试时选用新的变体名。

### macOS 通用 DMG

准备干净的工作区，选好 Xcode，安装 CMake 3.28、Ninja、Python 3.11+、Git LFS、gettext、automake、texinfo 和 libtool。在已登记的功能分支运行以下命令。

```bash
git fetch --tags origin
git submodule update --init --recursive
git lfs pull
bash scripts/packaging/build_insiders_macos.sh
```

临时分支使用 `bash scripts/packaging/build_insiders_macos.sh Dev_Plugin`。内存紧张时设置 `CMAKE_BUILD_PARALLEL_LEVEL=1`。脚本从本地标签计算修订号，分别编译 arm64 和 x86_64，合并后在 `build/universal/` 生成未签名 DMG。整个过程无需注册 runner，也不会上传产物。

CI 默认使用 `macos-15-intel`，可将 `NIGHTLY_MACOS_RUNNER` 设为 `macos-15` 以使用 Apple Silicon。两个架构分别编译后合并。不建议将个人 Mac 接入公开仓库的 runner 池。自建环境宜使用专用、可重置的机器，只运行可信任务，隔离公开 PR 和签名密钥。

#### 自建 Mac 的本地依赖缓存

手动构建时在 `macos-runner` 填写专用机器的唯一标签。工作流在该用户的 `~/Library/Caches/Snapmaker-Orca/` 自动创建按仓库和分支隔离的缓存。下载的源码包和两个架构的依赖安装包保存在 checkout 目录之外。

- 首次构建会准备两个架构的依赖。只改应用代码时，日志中的 `Local dependency cache hit` 表示复用成功。
- 修改依赖配方、补丁、CMake 配置、OpenCV 钩子、依赖构建脚本，或更换 Xcode、SDK、CMake 版本，都会重新编译依赖。下载包按配方中的哈希校验后复用。
- 缓存被清理、校验失败或无法解包时，自动重建受影响的架构。即使在准备和编译两个任务之间丢失缓存也能恢复。
- 需要主动重建时勾选 `force-build`。勾选 `build-deps-only` 可只刷新两套依赖。每个架构构建成功后才替换对应缓存，已校验的源码包仍可复用。

#### 在同一台 Mac 上交接编译产物

在 `tmp_ci-build` 手动构建时，填写 `temporary-variant=CI_Build`、`macos-runner=orca-probe-523` 并勾选 `macos-only`。该标签须专属于可信的自建 Mac `orca-mac-probe-longterm`，编译和打包任务须使用同一用户。工作流只上传主应用的通用 DMG，调试符号保留在本机，跳过独立的 profile validator 安装包。其他 runner 标签继续通过 GitHub Artifacts 传递中间包。

两个架构的 tar、SHA-256 校验值和可用的 dSYM 保存在 `~/Library/Caches/Snapmaker-Orca/slices/<仓库 ID>/<运行 ID>/<构建计划>/<架构>/`。构建计划包含应用变体、源码提交和最初锁定源码的尝试编号。后续写入时清理上次保存已超过 7 天的其他运行目录。

合并或上传失败时，在原运行中重跑 `assemble`。如果报错指出某个架构的 tar 缺失或校验失败，重跑对应的 `compile` 任务及其下游任务。新运行会重新编译应用，可复用匹配的依赖缓存。

### Windows 与 Linux

已有依赖时，可直接用平台脚本验证应用身份。以下命令在本地复现实验包的显示名，CI 另行统一下载文件名。Windows 示例在新的 PowerShell 会话中运行，关闭会话即可清除两个环境变量。

```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
$env:SLIC3R_APP_NAME_OVERRIDE = "Snapmaker Orca Insiders MCP Plugin"
.\build_release_vs2022.bat slicer
# 需要安装包时运行
Set-Location build
$version = (Select-String '^SNAPMAKER_VERSION="(.+)"' .\app_identity.env).Matches[0].Groups[1].Value
cpack -G NSIS -D "CPACK_NSIS_DISPLAY_NAME=$env:SLIC3R_APP_NAME_OVERRIDE" -D "CPACK_NSIS_PACKAGE_NAME=$env:SLIC3R_APP_NAME_OVERRIDE V$version"
```

```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin SLIC3R_APP_NAME_OVERRIDE="Snapmaker Orca Insiders MCP Plugin" ./build_linux.sh -isr
```

## 四、预发布

**当前工作流只验签，尚未接入独立签名和公证。** 请将 `NIGHTLY_PUBLISH_BRANCHES` 保持未设置，未签名包无法通过发布检查。

完成签名和公证接入后，按以下步骤发布。

1. 要求 `main` 和目标分支的 PR 经过审批。将 `nightly-release` 环境限制为仅允许 `main` 部署，指定独立审核人并禁止自审。
2. 将目标分支加入 `NIGHTLY_PUBLISH_BRANCHES`，格式与 `NIGHTLY_BRANCHES` 相同。仅在受保护的 `main` 手动运行 [Experiment Pre-release](../.github/workflows/pre-release.yml)。
3. 填写 `branch`、经评审的分支最新完整提交 `source-sha`、与 `version.inc` 一致的主仓正式发布标签 `base-tag`（如 `v2.5.0`）、`revision`（如 `1`，不带 `R`）和中英文 `notes`，注明试用限制、回退方法和反馈入口。
4. 审核人核对六个下载包、签名与公证、安装并存、预设隔离和回退结果。审批后，工作流复核产物 ID、哈希和修订号，再创建新标签并发布 Pre-release。

## 五、应用身份与数据隔离

实验打包使用 `Snapmaker Orca Insiders <特性名>` 作为应用显示名，将变体名中的下划线替换为空格。Windows 快捷方式和已安装应用、macOS 的 `.app`、Linux 桌面入口和 Flatpak 应用详情都使用该名称。应用显示名不带版本号和修订号。

打包时通过 `SLIC3R_APP_NAME_OVERRIDE` 设置显示名。只指定 `SNAPMAKER_APP_VARIANT` 的本地构建仍沿用原名，例如 `Snapmaker Orca MCP Plugin`。配置目录、预设迁移、命令和应用 ID 沿用原变体标识。修改已有变体名会创建独立安装和数据目录。

- 登记的功能分支名需符合 `^feature_[a-z0-9]+(?:-[a-z0-9]+)*$`。登记名和临时变体名需符合 `^[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*$`，忽略大小写后仍须唯一。
- 本地 CMake 通过 `SNAPMAKER_APP_VARIANT` 指定变体，支持 `^[A-Za-z0-9_-]+$`，不要使用空格、`&` 或路径分隔符。切换现有构建目录的变体时显式传入 `-DSNAPMAKER_APP_VARIANT=...` 或使用干净的构建目录。
- 禁止在 `version.inc`、`src/common_func/common_func.hpp`、`src/libslic3r/libslic3r.h` 或 `CMakeLists.txt` 中硬编码分支名称。CMake 生成 `src/common_func/AppIdentity.hpp` 和 `app_identity.env`，路径相对于构建目录。

| 变体 | `SLIC3R_APP_KEY` | 应用名 | macOS `CFBundleIdentifier` |
| --- | --- | --- | --- |
| 空（正式版） | `Snapmaker_Orca` | Snapmaker Orca | `com.snapmaker.snapmaker-orca` |
| `MCP_Plugin` | `Snapmaker_Orca_MCP_Plugin` | Snapmaker Orca Insiders MCP Plugin | `com.snapmaker.snapmaker-orca-mcp-plugin` |

### 配置与预设

原生安装的默认目录如下，Flatpak 另受沙箱目录限制。

- Windows 使用 `%APPDATA%\Snapmaker_Orca_<variant>\` 和 `%LOCALAPPDATA%\Snapmaker_Orca_<variant>\`，包括隔离的 Sentry / Crashpad 数据。
- macOS 使用 `~/Library/Application Support/Snapmaker_Orca_<variant>/`。
- Linux 使用 `${XDG_CONFIG_HOME:-~/.config}/Snapmaker_Orca_<variant>/`。

首次启动时，目标 `<NEW_KEY>.conf` 和 `.migrated_from_snapmaker_orca` 均不存在才会尝试单向迁移。自定义 `--datadir` 和便携 `data_dir/` 模式跳过迁移。

迁移只读同级正式版目录，复制 `Snapmaker_Orca/user/` 下的默认及已登录用户预设和清洗后的配置。配置损坏时回退到 `.conf.bak`，去除 Windows 尾部校验注释、`app.slicer_uuid`、`app.last_backup_path` 等实例相关字段。迁移完成后写入标记。`system/`、`ota/`、`log/`、`hms/`、`web/`、`python/`、`snapmaker_control/`、`mcp/`、`orca_plugins/` 均不复制。

翻译沿用 `SLIC3R_I18N_DOMAIN="Snapmaker_Orca"` 和原有 `.mo` 文件。`User-Agent` 与 `X-BBL-Client-Name` 默认沿用 `SLIC3R_HTTP_CLIENT_NAME="Snapmaker Orca"`。变体默认设置 `SNAPMAKER_DISABLE_APP_UPDATE_CHECK=1`，跳过启动更新检查并隐藏更新菜单，保留系统预设同步。

### 新功能并存检查

- [ ] 数据、缓存、配置与日志路径基于 `data_dir()` 或 `SLIC3R_APP_KEY`。在 `src/libslic3r/LegacyConfigMigration.cpp` 中过滤不应继承的实例 ID、端口及协议关联设置。
- [ ] 子进程、后台服务、监听端口、锁文件和命名管道与正式版互不冲突。差异化默认值用 `SNAPMAKER_IS_VARIANT_BUILD` 隔离。
- [ ] Windows 检查 NSIS 安装目录、卸载键、快捷方式、启动器和 Connect CLI 名称。卸载只清理本变体数据，保留正式版进程和 `snapmaker-orca://` 协议。
- [ ] macOS 检查 `.app`、Bundle ID、`UninstallWatcher` 的 `<NAME> Monitor` 和 launchd label，移除实验版时保留正式版数据。
- [ ] Linux 检查 AppImage 图标及桌面入口，Flatpak 检查应用 ID、命令、`.desktop` 与 `.metainfo.xml`。与正式版并行启动并验证独立卸载。

### 本地调试可选的 CMake 参数

- `-DSLIC3R_APP_NAME_OVERRIDE="Snapmaker Orca Custom Name"` 自定义窗口与 `.app` 展示名，允许 `^[A-Za-z0-9 _.-]+$`。
- `-DSLIC3R_HTTP_CLIENT_NAME="Snapmaker Orca"` 覆盖 HTTP 客户端名称。
- `-DSNAPMAKER_DISABLE_APP_UPDATE_CHECK=0` 用于调试升级弹窗。
