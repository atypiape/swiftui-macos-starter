# macOS 原生设计规范

使用 SwiftUI 原生窗口、Settings、MenuBarExtra、表单和列表。AppKit 用于系统外观或确实需要的窗口行为。使用系统字体、语义色和 SF Symbols。保留系统标题栏、按钮、焦点环和键盘行为。原生界面与外部稿件出现差异时，记录偏差及实测证据。

| 表面 | 验收 |
| --- | --- |
| 主窗口 | 首次启动显示单一入口。设置从主窗口和标准菜单进入。 |
| 设置 | 语言与外观默认跟随系统。切换英文和简体中文、浅色和深色后，新旧窗口显示统一。偏好在重启后保留。菜单栏图标可关闭和重开。登录项仅在用户主动开启后注册。 |
| 关于 | 版本与构建号从真实 Bundle 读取。保留标题栏和关闭按钮。 |
| 菜单栏 | 使用原生面板。验证打开主窗和设置、关闭面板和重新打开。 |
| Debug UI Gallery | 通过顶栏「界面示例」或 UI Gallery 菜单打开两种原生布局。检查水平与垂直表单、常用控件、四种状态、Alert／Sheet／确认对话框，以及 Toolbar、List、Table 和菜单。 |

Gallery 使用隔离示例状态，独立源文件只参与 Debug。Release 校验同时检查编译配置、二进制标记与随包资源。Figma 文件和可见性由产品单独维护。

## Gallery 源码索引

界面示例在 [Gallery.swift](../../StarterApp/Gallery.swift)。按需复用以下原生写法。

| 示例 | 定位 |
| --- | --- |
| 有侧栏与无侧栏、Toolbar 与菜单 | `GalleryView.body` 与 [StarterApp.swift](../../StarterApp/StarterApp.swift) 中的 Debug 窗口声明 |
| 水平与垂直表单 | `forms` |
| 选择器、开关、步进、滑杆和进度 | `controls` |
| 空、加载、成功、错误与重试 | `states` |
| Alert、Sheet 与确认 | `dialogs` |
| List 与 Table | `collections` |

## 应用图标

[AppIcon.appiconset](../../StarterApp/Assets.xcassets/AppIcon.appiconset/Contents.json) 含中性占位图。将 1024 × 1024 的主图替换为产品图标，按 catalog 中各尺寸与倍率更新对应 PNG。保留 AppIcon 集合名与 `ASSETCATALOG_COMPILER_APPICON_NAME`；重建并核对 Finder、Dock 和包内图标。菜单栏继续使用系统符号，可独立替换。
