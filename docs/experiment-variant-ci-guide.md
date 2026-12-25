# Experiment 分支独立应用变体与 CI 出包指南（面向开发者 & AI Agent）

> **给 AI Agent 的核心规则 / Rule for AI Agents**
>
> 在 `Snapmaker/Snapmaker-Orca-Experiment` 的任意实验分支上需要打出**独立包名、独立配置目录、不与正式版互相覆盖**的安装包时：
> - **禁止**修改 `version.inc`、`src/common_func/common_func.hpp`、`src/libslic3r/libslic3r.h` 或 `CMakeLists.txt` 来硬编码分支专属名称。
> - **唯一正确做法**：触发 CI 时传入 `app-variant` 参数，或本地构建时设置环境变量 / CMake 参数 `SNAPMAKER_APP_VARIANT`。

---

## 一、`app-variant` 命名规范

- **字符白名单**：严格只允许 `^[A-Za-z0-9_-]+$`（英文字母、数字、下划线、连字符）。
- **严禁字符**：`&`、空格、`/`、`\`、`<`、`>`、`"`、`'`（CMake 和 CI 入口均会直接报错拦截）。
  - 原因：`&` 会破坏 macOS `Info.plist` / `launchd.plist` XML、被 Win32/wxWidgets/NSIS 当作菜单助记符吞掉、并在 shell/cmd 脚本中截断命令。

| 分支示例 | 推荐 `app-variant` | 自动派生的 `SLIC3R_APP_KEY` | 自动派生的 `SLIC3R_APP_NAME` | macOS `CFBundleIdentifier` |
| --- | --- | --- | --- | --- |
| `release_2.5.0` / `main`（正式版） | *(留空 `""`)* | `Snapmaker_Orca` | `Snapmaker Orca` | `com.snapmaker.snapmaker-orca` |
| `feature_plugin-mcp` | `MCP_Plugin` | `Snapmaker_Orca_MCP_Plugin` | `Snapmaker Orca MCP Plugin` | `com.snapmaker.snapmaker-orca-mcp-plugin` |
| `feature_auto-support` | `Auto_Support` | `Snapmaker_Orca_Auto_Support` | `Snapmaker Orca Auto Support` | `com.snapmaker.snapmaker-orca-auto-support` |

---

## 二、传入 `app-variant` 后系统会自动完成什么

只要传入非空的 `app-variant`，所有平台均自动启用以下能力（**无需任何分支代码修改**）：

1. **单一真相源生成**：CMake 根据 `version.inc` + `SNAPMAKER_APP_VARIANT` 通过 `configure_file` 生成 `build/src/common_func/AppIdentity.hpp` 和 `build/app_identity.env`。
2. **独立配置目录与缓存隔离**：
   - Windows：`%APPDATA%\Snapmaker_Orca_<variant>\`、`%LOCALAPPDATA%\Snapmaker_Orca_<variant>\`（Sentry / Crashpad 数据库同样隔离）
   - macOS：`~/Library/Application Support/Snapmaker_Orca_<variant>/`
   - Linux：`${XDG_CONFIG_HOME:-~/.config}/Snapmaker_Orca_<variant>/`
   - 依赖缓存复用：CI 的 `deps` 缓存 key **不包含** `app-variant`，所有变体分支共享同一份依赖缓存。
3. **首次启动自动单向迁移正式版用户预设**：
   - 仅当目标 `<NEW_KEY>.conf` 与 `.migrated_from_snapmaker_orca` 标记均不存在，且非 `--datadir` / 便携 `data_dir/` 模式时执行一次。
   - **只读**复制同级 `Snapmaker_Orca/user/`（含 `default/{machine,filament,process,filament/base}` 及已登录 `user/<uid>/`），并复制清洗后的 `.conf`（损坏时回退 `.conf.bak`、剥离 Windows 尾部 `# MD5 checksum`、清除 `app.slicer_uuid` 与 `app.last_backup_path`）。
   - **不复制** `system/`、`ota/`、`log/`、`hms/`、`web/`、`python/`、`snapmaker_control/`、`mcp/`、`orca_plugins/`。
   - 绝不修改正式版目录，完成后写入 `.migrated_from_snapmaker_orca` 标记确保幂等。
4. **翻译、网络头与更新弹窗**：
   - 多语言固定使用 `SLIC3R_I18N_DOMAIN="Snapmaker_Orca"`，不改 `.mo` 文件名。
   - 全局 HTTP 请求头（`User-Agent` / `X-BBL-Client-Name`）固定保持 `SLIC3R_HTTP_CLIENT_NAME="Snapmaker Orca"`，确保在线预设同步与云端接口兼容。
   - 变体构建默认开启 `SNAPMAKER_DISABLE_APP_UPDATE_CHECK=1`：跳过启动自动版本检查并隐藏菜单 `Check for Update`（保留系统预设同步）。
5. **三平台安装包并存与卸载防误删**：
   - Windows NSIS：独立安装目录、独立注册表卸载键、独立桌面快捷方式、独立主程序名（`snapmaker-orca-<slug>.exe`）与独立 Connect CLI 子进程名（`snapmaker_control_<slug>_windows_*.exe`，宏隔离仅在变体构建生效，正式版零影响），实现与正式版的双向独立安装/卸载/双开；卸载勾选「删除个人数据」只删 `%APPDATA%\<NEW_KEY>` 与 `%LOCALAPPDATA%\<NEW_KEY>`，且不抢占/移除 `snapmaker-orca://` URL 协议。
   - macOS：独立 `.app` 名、独立 `CFBundleIdentifier`、独立 `UninstallWatcher`（`<NAME> Monitor` 与 launchd label），拖删实验版 `.app` 绝不误删正式版数据。
   - Linux AppImage：自动产出 `<KEY>_Linux_*.AppImage`，缺失专属图标时自动回退到 `resources/images/Snapmaker_Orca_192px.png`。

---

## 三、构建前开发者自查清单（面向其他实验分支）

在基于 `Snapmaker/Snapmaker-Orca-Experiment` 的任意新分支触发本地打包或 CI 出包前，请逐项确认：

### 1. 基线与命名
- [ ] 已合入通用变体隔离基线（包含 `src/common_func/AppIdentity.hpp.in`、`src/libslic3r/LegacyConfigMigration.{hpp,cpp}`、以及 `.github/workflows/build_all.yml` 的 `app-variant` 透传）。
- [ ] 未手动修改 `version.inc`、`src/common_func/common_func.hpp`、`src/libslic3r/libslic3r.h` 或 `CMakeLists.txt` 硬编码分支专属名称。
- [ ] 已选定唯一且满足 `^[A-Za-z0-9_-]+$` 的 `app-variant`（不含 `&`、空格或路径分隔符，且不与其他并发实验分支重名）。

### 2. 新增功能并存与防劫持自查
- [ ] 本地数据、缓存、配置与日志路径均基于 `data_dir()` / `SLIC3R_APP_KEY`，禁止硬编码 `Snapmaker_Orca`。
- [ ] 新增子进程、后台服务、本地监听端口、锁文件或命名管道不得与正式版冲突；涉及差异化默认值时，必须用 `#if defined(SNAPMAKER_IS_VARIANT_BUILD) && SNAPMAKER_IS_VARIANT_BUILD` 宏隔离以保证正式版零影响。
- [ ] 新增文件关联、URL 协议（如 `snapmaker-orca://`）、桌面快捷方式、AppStream 元数据（`.desktop` / `.metainfo.xml`）或卸载清理逻辑，在变体构建下不得抢占正式版关联、不得误删正式版目录或终止正式版进程。
- [ ] 若新增不应从正式版继承的配置项（实例 ID、监听端口、文件/协议关联开关等），确认已在 `src/libslic3r/LegacyConfigMigration.cpp` 中剥离。

### 3. 提交与 CI 出包前
- [ ] 确认工作区干净，未误提交构建期自动更新的文件（如 `resources/web/flutter_web/`）或本地临时配置。
- [ ] 目标分支已推送到 `Snapmaker/Snapmaker-Orca-Experiment`；若 `build_all.yml`（ID `457420480`）当前处于禁用状态，按下方「enable → 带 `-f app-variant=<变体>` 触发 → 立即 disable」流程执行。
- [ ] 首次出包后，确认三端产物命名（`<KEY>_Windows_*`、`<KEY>_Mac_universal_*`、`<KEY>_Linux_*`）正确，并与正式版验证可双开运行、独立卸载互不影响。

---

## 四、通过 GitHub Actions 出包（CI）

### 方式 1：GitHub 网页触发
打开 `Actions` → `Build all` → `Run workflow`：
1. **Branch**：选择你的功能分支（例如 `feature_plugin-mcp`）。
2. **`app-variant`**：填写你的变体后缀（例如 `MCP_Plugin`；留空则出正式版包）。
3. 点击 `Run workflow`。

### 方式 2：使用 `gh` CLI 触发（AI Agent 推荐）

```bash
# 直接触发（当 build_all.yml 处于启用状态时）
gh workflow run build_all.yml \
  --repo Snapmaker/Snapmaker-Orca-Experiment \
  --ref <你的分支名> \
  -f app-variant=<变体后缀>
```

示例（`feature_plugin-mcp` 分支）：

```bash
gh workflow run build_all.yml \
  --repo Snapmaker/Snapmaker-Orca-Experiment \
  --ref feature_plugin-mcp \
  -f app-variant=MCP_Plugin
```

> **提示**：如果仓库当前为避免每日定时构建而把 `build_all.yml`（ID `457420480`）设为 `disabled_manually`，可以按以下安全流程触发一次并立即恢复禁用：
>
> ```bash
> gh workflow enable 457420480 --repo Snapmaker/Snapmaker-Orca-Experiment
> gh workflow run build_all.yml \
>   --repo Snapmaker/Snapmaker-Orca-Experiment \
>   --ref <你的分支名> \
>   -f app-variant=<变体后缀>
> sleep 5
> gh workflow disable 457420480 --repo Snapmaker/Snapmaker-Orca-Experiment
> ```

---

## 五、本地构建独立变体包

所有平台构建脚本均直接读取环境变量 `SNAPMAKER_APP_VARIANT`，不需要改任何代码：

### Windows（PowerShell）
```powershell
$env:SNAPMAKER_APP_VARIANT = "MCP_Plugin"
.\build_release_vs2022.bat slicer
```
如需同时生成安装包：
```powershell
cd build
cpack -G NSIS
```

### macOS
```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_release_macos.sh -s -n -x -a universal -t 10.15 -1
```

### Linux
```bash
SNAPMAKER_APP_VARIANT=MCP_Plugin ./build_linux.sh -isr
```

### 可选进阶 CMake 覆写参数
- `-DSLIC3R_APP_NAME_OVERRIDE="Snapmaker Orca Custom Name"`：自定义窗口与 `.app` 展示名（仍不允许 `& < > " '`）。
- `-DSLIC3R_HTTP_CLIENT_NAME="Snapmaker Orca"`：覆盖 `User-Agent` / `X-BBL-Client-Name`（默认保持 `"Snapmaker Orca"`）。
- `-DSNAPMAKER_DISABLE_APP_UPDATE_CHECK=0`：若确需在变体构建里调试软件升级弹窗，可显式设为 `0`。
