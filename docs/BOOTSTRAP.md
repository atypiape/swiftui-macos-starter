# 仓库与项目初始化

## 生成独立产品

从任意目录以绝对路径调用可信模板检出的脚本。目标为独立的本地目录，可尚未存在。`--template-version` 核对当前 HEAD 是否对应标签，`--profile` 核对模板种类。

```sh
python3 -B "$TEMPLATE/scripts/init-project.py" --target "/absolute/path/星轨 Notes" \
  --profile common --template-version v1.0.0 --mode lightweight \
  --name "星轨 Notes" --slug star-notes --visibility private
```

默认预览。核对目标和新建文件后，以相同参数加 `--apply`。接受已有且字节相同的文件。文件、执行位、目标仓库、符号链接、旧 Hook 或已有历史发生冲突时停止，保留文件。中断后用原参数重跑。用 `--verify` 核对初始产物和 Git 状态。

初始化按白名单读取固化的模板提交。新目录建立独立的本地 `main` 和 Hook。提供 `--repo` 时记录目标并匹配或设置本地 `origin`。模板 Git 对象、私有证据与本机配置不迁移。产品身份和来源在 `.project-init.json`，其中的文件摘要描述初始化时的产物。后续产品编辑按正常 Git 流程，原初始化命令会把不同内容视为冲突。

默认 `--mode lightweight`。按产品选择 `--visibility private` 或 `public`，与模板仓库独立。显式值写入初始化回执和本地 Hook 配置，实际远端可见性仍需回读。`--mode gsd` 只生成空状态接续文档，维护者授权后启动 GSD。macOS 模板另支持模块、Bundle ID、最低版本、版本号和中文显示名，见其开发指南。

## 审计

`python3 -B scripts/audit-project.py --root "../星轨 Notes"` 检查候选工作树、暂存区、常见凭据、私有路径、签名材料和私有设计直链。加 `--history` 扫描所有可达提交中的文件，浅克隆须先补齐历史。公开候选还需加 `--public --effective-identity`，并检查实际 PR 派生引用及发布制品。报告位置和规则，保护匹配内容。审计仍需结合 [公开前检查](PUBLIC-RELEASE-AUDIT.md)验证身份、图像和制品。

## 配置已有 GitHub 仓库

```sh
python3 -B scripts/bootstrap-github.py --root "../星轨 Notes" \
  --repo example-owner/star-notes --visibility private --plan
```

1. 目标须为已存在的产品仓库，有匹配的获取和推送 origin、可核对的全名和管理员权限。未指定 `--visibility` 时采用初始化回执，无记录时为 `private`。公开产品须显式记录或指定 `public`。脚本核对实际可见性和保护能力，不转换可见性。通过正常方式授权建立首个远端种子提交后再继续。仅存在一个分支时，以其提交为初始共同基线；均缺失时提供远端已有的 `--seed SHA`。
2. 先预览。若有明确远端写入授权，以相同参数加 `--apply`。脚本先建立分支，再配默认 `main`、仓库设置、Issues、Actions 和标签。初轮未发现试验检查时，报告待办并保留已回读的基础配置。
3. 分别建立针对当前 `main`、`dev` 的试验 PR。提供 `--evidence-main PR` 和 `--evidence-dev PR`。脚本核对当前基线、拟合入提交对应的工作流运行、七天内的结果及 GitHub Actions 来源。仅在两侧所需证据齐备时创建缺失的 Rulesets。`dev` 使用严格检查和 Squash，`main` 使用现行发布分支规则。
4. `--verify` 回读目标配置。保护、标签、环境或选配配置漂移时停止，由管理员审查。脚本保留原规则和更高限制。套餐或权限不足时补齐前置条件，不能降低安全标准。重跑前读现状，不盲目重试远端写入。

[声明配置](../.github/bootstrap.json)管理四个 `task:*` 标签、Actions 最小权限、Checks、Rulesets 与 `release` 环境。Release 环境只允许 `main`。Public 仓库使用同一套保护规则，公开前执行[审计](PUBLIC-RELEASE-AUDIT.md)。Private 须回读所有者套餐并支持 Rulesets 和发布环境，GitHub Free 的 Private 仓库无法配置。支持 Required Reviewers 的仓库可用 `--release-reviewer ID` 设置审核人。共享身份下，仅维护者亲自审批，[人工发布授权](RELEASE-TEMPLATE.md)持续有效。

`--project NUMBER` 可关联同一所有者的 Projects 看板。建议状态为 Backlog、Selected、In Progress、Done；保留看板的现有字段及数据。任务批准由维护者对照 Issue 在 `task:ready` 记录。`--enable-slack`、`--enable-copilot`、`--enable-queue`、`--enable-autopublish` 只声明选配计划。调度器、Secrets 和工作流由产品另行授权配置。

离线回归可运行 `python3 -B -m unittest discover -s scripts/tests -p test_bootstrap_github.py`。
