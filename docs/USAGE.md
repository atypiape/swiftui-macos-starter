# 使用手册

## 选择模板

| 模板 | 用途 |
| --- | --- |
| `project-template` | 技术栈自选，提供协作规范、Git、Issues、PR、CI 和审计 |
| `swiftui-macos-starter` | 包含同一套 Core，另有 SwiftUI + AppKit 工程、XCTest、Debug Gallery 和 Universal DMG |

将模板检出在本地独立目录，切到可信的固化版本，本手册以 `v1.0.0` 为例。两个模板都可独立生成产品。产品另选 Public 或 Private，与模板的可见性无关。

## 安装与使用 Skill

从可信模板检出安装用户级 `project-init`。`TEMPLATE` 指向该检出的绝对路径。更新时切换到已审查的版本并重复安装。

```sh
mkdir -p "$HOME/.agents/skills/project-init"
install -m 0644 "$TEMPLATE/.agents/skills/project-init/SKILL.md" \
  "$HOME/.agents/skills/project-init/SKILL.md"
```

在 Codex Desktop 的任意工作目录调用 `$project-init`。可直接提供模板路径和版本，也可在用户配置 `~/.config/project-init/templates.json` 中保存常用检出。

```json
{
  "common": {"path": "/absolute/path/project-template", "version": "v1.0.0"},
  "macos": {"path": "/absolute/path/swiftui-macos-starter", "version": "v1.0.0"}
}
```

最简请求示例为“`$project-init` 用通用模板 `v1.0.0` 预览星轨 Notes，slug 为 `star-notes`，目标为 `/absolute/path/星轨 Notes`”。确认预览后授权本地应用，Skill 将核验结果。[安装目录与发现机制](https://learn.chatgpt.com/docs/build-skills)。

## 初始化与开发

1. 默认轻量、Private。按[初始化指南](BOOTSTRAP.md)预览、应用、核验。配置远端需确认目标与权限并单独授权。GitHub Free 的 Private 产品无法采用本模板要求的完整保护，初始化工具会报告缺口并停止。
2. 维护者复核 Issue 规格并使用 `task:ready` 授权。按[开发指南](DEVELOPMENT.md)从 `dev` 建工作分支，测试后向 `dev` 开 PR。`main` 与发布分别授权。Projects 只跟踪进度。队列、GSD、Slack、Copilot 和自动发布按需单独启用。
3. macOS 项目从自身检出运行 `bash scripts/build-debug.sh`、`bash scripts/run.sh`、`bash scripts/verify.sh`、`bash scripts/capture-screenshots.sh` 或 `bash scripts/package-release.sh`。环境、截图与制品参数见 macOS 模板的 `docs/macos/DEVELOPMENT.md`。Core 测试统一用 `bash scripts/test.sh`。

## 维护与公开

- 共享文件由 `project-template` 维护。macOS 模板在 `TEMPLATE-VERSION` 记录 Core 版本和提交，在 `TEMPLATE-CORE-FILES` 列出继承文件。经批准后通过同步 PR 对照 Core 提交逐文件比较，再运行两边测试。已生成产品自行决定是否吸收改动。
- 公开前按[发布审计](PUBLIC-RELEASE-AUDIT.md)检查全部拟公开历史、PR 引用、素材、日志和制品。发布按实际 `main` SHA 授权并记录摘要。[发布流程](RELEASE-TEMPLATE.md)。
- 首次真实发布、重复远端 Tag 和 Draft 恢复需在实际产品中验证。macOS 15 和 Intel 实机、登录项真实注册、Developer ID、公证需另行验收。
