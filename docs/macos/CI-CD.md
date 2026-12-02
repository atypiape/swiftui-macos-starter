# macOS CI 与分支保护

[通用 CI](../../.github/workflows/ci.yml) 原样继承。新增 [macOS CI](../../.github/workflows/ci-macos.yml)，验证 PR 拟合入提交和 `main` 实际提交。开放 PR 只改标题或正文时可复用同一拟合入提交的校验。关闭 PR 的元数据编辑跳过。构建产物仅作候选。

- Runner 默认 `macos-15`，可用仓库变量 `MACOS_CI_RUNNER` 覆盖。
- `macos-15` 默认使用稳定版 Xcode 26.3。其他 Runner 沿用镜像默认 Xcode。`MACOS_DEVELOPER_DIR` 可覆盖两种默认值。
- GitHub Actions 使用只读仓库权限。远端规则配置须由维护者批准。
- 先验证目标仓库能跑通 `macOS build and test`，再给 `main`、`dev` 加为 GitHub Actions 必需检查。保留 Core 的 `Repository checks` 和 `branch-policy`，可选队列继续由 GitHub Rulesets 执行所有必需检查。

托管环境和 GitHub 写入在后续阶段验收。发布流程见 [macOS 发布](RELEASING.md)。
