# SwiftUI macOS Starter

本仓库可独立创建新项目。通用工作流见[项目模板入口](../../README.md)，继承版本与范围记录在 [TEMPLATE-VERSION](../../TEMPLATE-VERSION) 和 [TEMPLATE-FILES](../../TEMPLATE-FILES)。共享规范在 project-template 维护，由维护者批准同步 PR。

## 开发入口

准备稳定版 Xcode、Git、Bash、Python 3.9+ 和 jq。用 [共享工程](../../StarterApp.xcodeproj/project.pbxproj)的 StarterApp scheme 运行，或从仓库根目录执行：

| 命令 | 行为 |
| --- | --- |
| `scripts/build-debug.sh` | 构建本机架构 Debug 并输出 App 路径。可传工作树目录。 |
| `scripts/run.sh` | 构建并打开 App。`--wait` 等待退出，`--stop` 只请求此检出的 App 退出。 |
| `scripts/test.sh` | 原样继承的 Core 离线测试。 |
| `scripts/verify.sh` | Core、工程格式、XCTest、Universal Release DMG、签名和校验。`--stack-only` 仅运行 macOS 验证。 |
| `scripts/capture-screenshots.sh` | 本机 GUI 取证。使用隔离偏好，可选择语言、外观、窗口和 Gallery 页面。 |
| `scripts/package-release.sh` | 构建、挂载和校验 ad hoc Universal DMG，输出唯一候选路径。 |

最低版本、Bundle ID、版本和构建号集中在 [App.xcconfig](../../Config/App.xcconfig)，模板默认最低 macOS 15.0，生成项目以其配置值为准。环境变量 `DEVELOPER_DIR` 选择本机 Xcode。生成产品时应指定自己的 Bundle ID。未批准登录项时应用只读取系统状态。

原始截图、测试结果、构建和发布候选放在 `.private/`。定位问题时以同次窗口证据、XCTest 结果和 DMG 校验为准。

## 截图与设计验收

`scripts/capture-screenshots.sh --language zh-Hans --appearance light` 默认采集主窗口、设置、关于、菜单栏和 Gallery 两种布局。另用 `--language en --appearance dark` 和 `--appearance system` 验证切换。`--scene gallery --page dialogs` 可定位特定示例。脚本需要解锁的 macOS 桌面，以及当前终端或宿主的屏幕录制、辅助功能和 System Events 自动化权限。菜单栏操作按当前截图进程匹配。

检查窗框四角、系统标题栏、菜单栏容器、按钮状态与文案。限制图像范围为目标窗口，排除指针、桌面、分享和录屏标记。公开图像须复核 OCR、元数据及引用，按[发布审计](../PUBLIC-RELEASE-AUDIT.md)处理。设计约定与人工验收见 [macOS 设计规范](DESIGN-SYSTEM.md)。

## 从模板生成独立应用

从包含初始化脚本的固化版本运行。目标路径可含空格，显示名可为非 ASCII。模块、目录、Scheme、Target 和制品名使用合法的 ASCII 模块标识符。双语显示名分别经 String Catalog 和 Bundle 本地化。

```sh
python3 -B scripts/init-project.py --target "../星轨 Notes" \
  --name "Orbit Notes" --name-zh "星轨笔记" --slug orbit-notes \
  --app-module OrbitNotes --bundle-id org.example.OrbitNotes \
  --min-macos 15.0 --version 1.2.0
```

核对后以相同参数加 `--apply`，再用 `--verify` 回读。可选 `--name-zh` 默认沿用显示名。AppIcon 随目录迁移，替换方式见[设计规范](DESIGN-SYSTEM.md#应用图标)。进入生成目录后，用 `scripts/run.sh` 启动，`scripts/verify.sh` 构建测试与打包。
