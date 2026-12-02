---
name: project-init
description: 从已固化的通用或 macOS 模板预览、初始化和核验独立产品，可选预览已有 GitHub 仓库的治理配置。
---

# 初始化产品

1. 确认模板种类 `common` 或 `macos`、可信本地检出的绝对路径和固化标签。用户提供的值优先，其余可读取 `~/.config/project-init/templates.json` 的对应 `path` 和 `version`。缺少必要值时询问。发现检出与标签不一致时报告。保持检出和模板历史原样。
2. 读取该模板 `docs/BOOTSTRAP.md`，macOS 参数见 `docs/macos/DEVELOPMENT.md`。收集独立目标绝对路径、显示名、slug，按需记录仓库全名及 macOS 参数。模式默认 `lightweight`，可见性默认 `private`，独立于模板仓库。显式传入 `--profile`、`--template-version`、`--mode` 和 `--visibility`。从当前工作目录以绝对路径运行模板的 `scripts/init-project.py`，先预览。
3. 核对预览后，仅在用户授权本地写入时用原参数加 `--apply`。中断后用原参数重试。出现路径、身份、文件或 Hook 冲突时保留现状并报告。应用后用原参数加 `--verify`，再执行 `scripts/audit-project.py --root <产品目录>`。Public 产品加 `--public --history`，首次提交前还须核对有效 Git 和 GitHub 身份。报告路径、模板版本、核验结果和待办。
4. 用户要求核对已有 GitHub 仓库时，按指南核对 origin、实际可见性、套餐和权限，再运行 `bootstrap-github.py --plan`。GitHub Free 的 Private 仓库无法采用完整治理，报告缺口。只有单独授权远端写入后才执行 `--apply`，然后 `--verify`。

GSD 模式只生成空状态接续说明。保持 GSD、Slack、Copilot、无人值守队列及自动发布关闭，直到用户明确启用。创建远端、推送、合入 `main` 和发布分别取得授权。
