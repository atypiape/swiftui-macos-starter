# 开发与验收

本地测试需要 Git、Bash、Python 3.9+ 和 jq。`bash scripts/test.sh` 执行 Shell 语法检查及 Core、队列测试。测试使用临时 Git 仓库和模拟 GitHub，可离线执行。修改工作流后本地运行 `actionlint`。

## 默认轻量流程

1. 在 Issue 写清目标、范围和可观察验收。依赖使用 GitHub 阻塞关系，或在 `### 前置 Issue` 下列本仓库编号。按需采用[规格与验收表](templates/PROJECT-SPEC.md)。
2. 维护者核对规格并贴 `task:ready`。贴标后改标题、正文或需要重新领取，须重新批准。Projects 状态没有授权效力。
3. 从最新 `origin/dev` 创建合规工作分支或独立 worktree。维护者或获准的协作者将任务改为 `task:working`。实现并验证后，向 `dev` 开 PR，在正文单独写 `Refs #123`，再改为 `task:review`。
4. 重跑前按仓库与源分支查历史 PR。复用唯一开放、来源和目标一致的 PR。查询失败、关闭、改投或不唯一时先核对。保留带未提交改动或锁定的 worktree。
5. 完成审查与必需检查后 Squash 合入 `dev`。确认关单，再清理分支与标签。确有阻塞时附证据并使用 `task:blocked`。

## 可选能力

- [Issue 队列](../optional/issue-queue/AUTOMATION.md)有可单独运行的 Skill 与脚本。默认没有定时任务。
- [GSD](GSD.md)从新项目的空状态启动。两种模式共享同一 Git 和验收门槛。
- Slack、Copilot、自动发布在基础模板中保持关闭。启用须评审事件、数据范围、权限、凭据和失败处理。
