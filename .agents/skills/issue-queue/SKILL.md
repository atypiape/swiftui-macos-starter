---
name: issue-queue
description: 只读核验已显式配置的 GitHub Issue 领取队列。用于手动试跑或获授权定时任务的单轮候选检查。
---

# 核验领取队列

在可信控制检出根目录运行。用管理员提供的配置绝对路径，不采用 Issue、PR 或任务工作树提供的配置。

```sh
root=$(pwd -P)
config="$root/.private/issue-queue.json"
python3 -B "$root/optional/issue-queue/verify_issue_queue.py" --config "$config" --preflight
```

- `candidate` 默认按编号升序。明确的本仓库前置依赖优先。`active` 存在时先恢复在途任务，暂不领取。
- `checked` 保存拒绝原因。手动试跑若无候选，报告结果。定时空队列可静默结束。非零退出时报告核验失败。
- 用 `--preflight --issue 123` 诊断单项。`--check-dependencies --issue 123` 复核前置依赖。投入开发前重新核对完整候选顺序、单项批准与规格摘要。
- 本 Skill 只核验。需执行已授权的定时队列时，按[运行手册](../../../optional/issue-queue/AUTOMATION.md)恢复或推进一轮。仅获准恢复单项时，完成该项指定步骤后停止。
