# 公开与发布审计

公开仓库、文档、日志、截图或制品前，先确定审计范围。原始证据、签名材料和账号邮箱只留在受控位置。审计记录保存候选 SHA、范围、检查环境、产物 SHA-256、待办与签核人。

## 身份与引用

1. 维护者在 GitHub 邮件设置核对 **Keep my email addresses private** 和 **Block command line pushes that expose your personal email**。核对登录账号、GitHub 提供的 noreply 和当前检出的有效 `git var GIT_AUTHOR_IDENT`、`git var GIT_COMMITTER_IDENT`。API 用户非公开邮箱只作为辅助证据。GitHub 的 CLI 推送邮箱保护检查范围有限。[GitHub 邮箱设置](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/blocking-command-line-pushes-that-expose-your-personal-email-address)。
2. 推送或开 PR 前扫描全部拟公开可达引用和祖先。逐项检查 author、committer、`Co-authored-by` 和 annotated Tag 的 tagger。手工创建 PR 与网页合并同样先核对实际登录身份和 PR 文案。队列使用显式 API noreply 作者。共享 GitHub 身份时，维护者亲自完成要求人工授权的合并与发布审批。
3. 开 PR 后，回读实际 head 和 GitHub 生成的拟合入提交，目标或内容变化后复验。将获准检查的 `refs/pull/<编号>/head` 和 `refs/pull/<编号>/merge` 取至本地审计引用，用 `--ref` 检查其可达历史。引用暂未生成时暂停合并。Public PR 的 CI 使用目标基线的审计脚本检查拟合入身份。合并后核对实际目标提交及其身份，失败时先回读，再按原审查记录恢复。

```sh
python3 -B scripts/audit-project.py --public --history --effective-identity
python3 -B scripts/audit-project.py --identities-only --ref <已获取的PR引用>
```

完整审计在独立工作树运行。浅克隆先补齐历史。Hook 对 Public 目标验证待推送引用的身份。新产品的预期可见性使用检出本地 `template.visibility` 记录，先核对 GitHub 实际可见性再推送。未登记时，常见 GitHub 地址按 Public 检查。Hook 与 CI 检查是人工验收的补充。

## 文件、日志与制品

| 范围 | 检查项 |
| --- | --- |
| 工作树、暂存区、历史文件和协作记录 | 白名单、文件名、凭据、私人路径、生产业务、内网、真实身份、私有设计链接、许可、PR/Issue 文案与附件 |
| Actions 与发布日志 | 先下载到私有目录，检查命令回显、构建路径、令牌、错误输出及残留文件；检查通过后才可公开选定的证据 |
| 截图与设计 | 隔离业务数据，检查窗框、桌面、指针、录制状态、OCR、元数据、引用及设计文件分享范围 |
| 分发产物 | 关联实际 `main` SHA，检查版本和摘要，解包核对内容、签名、架构、二进制路径与上传结果 |

用 `--evidence` 扫描选定日志或已解包目录。图片、二进制、压缩包和 GitHub 端留存另行检查。失败或范围不清时暂停公开。报告保留规则和位置，涉及私人内容时先遮盖。

## 隐私事件

本地受影响内容从已审查的干净基线重建。已公开的内容先限定访问，再保留私有记录、检查分支、标签、PR 派生引用、Actions、发布、Fork 及其他留存。远端处置按授权执行。匿名返回 404 只说明该访问路径当时不可用，缓存和外部副本仍可能存在。
