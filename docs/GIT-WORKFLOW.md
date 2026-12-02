# Git 工作流与推送安全

本文件是 [PR 来源检查](../.github/workflows/branch-policy.yml)和[本地推送 Hook](../.githooks/pre-push)的依据。修改规则时同步核对三处，验证允许和拒绝场景。

## 分支与 PR

- `main` 为默认和稳定发布分支。`dev` 为开发集成分支。日常从 `dev` 创建 `feat/`、`fix/`、`docs/`、`refactor/`、`perf/`、`test/` 或 `chore/` 分支并向 `dev` 开 PR。紧急修复从 `main` 创建 `hotfix/`。
- `main` 只接受同仓库的 `dev` 发布 PR 或 `hotfix/*`。热修复须包含当时 `main` 顶端提交，且不得带入 `dev` 独有的提交。热修复合入后通过 PR 同步回 `dev`。
- `dev` 使用 Squash Merge。`dev → main` 使用 Merge Commit。`hotfix/* → main` 使用 Squash Merge。合入后按规则清理远端工作分支。
- 每个 PR 聚焦一项变更并写明验证。Commit 和 PR 标题用简体中文 Conventional Commits。提交身份使用获准公开的配置。
- Agent 在授权范围内可提交、推送合规工作分支及创建 PR。通过代码审查、安全审查及必要检查后方可按授权合入 `dev`。外部贡献同样需要人工或独立代码审查。**合入 `main` 和发布须分别获得明确授权。**
- 推送失败时报告原因。禁止强推、改写远端历史或绕过 Hook 和保护规则。

## GitHub Rulesets

- `main` 与 `dev` 要求 PR，禁止直接更新、强推和删除，无豁免。检查来源指定 GitHub Actions。
- `dev` 必需 `branch-policy (dev)` 和 `Repository checks`，要求源分支同步当前基线，仅允许 Squash。`main` 必需 `branch-policy (main)` 和 `Repository checks`，允许 Merge Commit 和 Squash。技术栈按需增加检查。
- 两个目标分支先分别跑通试验 PR，再启用相应必需检查。合并队列和其他组织级规则需审查兼容性。
- CI 验证 PR 拟合入提交。Public PR 的身份检查使用目标基线脚本。仅编辑开放 PR 的标题或正文，可沿用同一拟合入提交的检验结果。改目标后重验。关闭 PR 的纯元数据编辑跳过。
- 合入 `main` 后，CI 再验证实际发布提交。发布授权与制品证据按 [Release 模板](RELEASE-TEMPLATE.md)保存。

## 本地 Codex 分支

`codex/*` 仅限本地。禁止推送、开 PR，或通过改名、复制、Merge、Rebase、Cherry-pick 携带原提交。迁移时从已更新的可信 `dev` 创建干净工作分支，在本地 Squash 迁移最终内容，只保留授权改动。检查暂存内容、文件名和附件元数据，并核对待推送的全部新增历史与提交身份。发现敏感内容或来源不明时停止并报告。

## Hook 启用

在远端建立可信 `main/dev` 基线。首次 Git 写入前检查 `core.hooksPath`、现有 Hooks 与执行位。安全整合已有行为后，在本次检出设置 `git config --local core.hooksPath .githooks`，复核生效值并验证拒绝场景。无法安全整合时报告。

`pre-push` 检查实际源与目标引用、`HEAD`、refspec、标签和待推送历史。Public 推送检查实际引用可达历史的身份。推送和开 PR 前按[公开审计](PUBLIC-RELEASE-AUDIT.md)复核有效身份、Tag、凭据、私人路径和拟合入引用。Hook 与服务器保护各自独立。
