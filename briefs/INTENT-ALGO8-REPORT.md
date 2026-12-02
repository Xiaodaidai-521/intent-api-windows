# 第 8 条：同判据达成证据去重

`~/workspace/intent-api-backup-20261126-algo8pre/` 是第 7 条回滚后的独立快照，12/12 文件相等。候选只改 `server.py`。以判据完整规范 JSON 的 `guard.digest`、task_id、观测 task_version、batch_id 为键——与第 6 条候选的摘要字节口径相同，不把已回滚的注册表/缓存重新引回。每一组达成 proof 保留首次与最近一次；不合格但有效的反证仍逐份追加；无效/过期观测不凭空建证，跨版本不折叠。只有在复验该键时才处理旧检查点中已存在的重复，不批量迁移已有任务。上限仅指**单键正证据**，不是全任务的绝对上限。

## 哪些读取方依赖证据

| 读取方 | 保持的语义 |
|---|---|
| `verify_criterion`、`recheck_task`、`completion_verification` | 每次真正回读并给新 proof 独立 ID；`get_state.observations` 仍取其实际来源、校验 task/batch，不把首次观测冒充最新观测。替换 aggregate 最新槽的对象，不原地改动旧步骤/卡片里保存的 proof。 |
| `_sync_subgoal_ledger`、`_finish_task_tool` | 原来按精确 evidence ID 查注册表。只在**确实因本次去重被移出**时，给受影响的步骤结果附上一条对首次完整 proof 的引用；当前账本可追溯。保留该步骤独立的原始 ID、原来源和适用性；不为任意丢失的注册凭证寻找替身。 |
| `_revise_intent` 的证据适用性、步骤历史、卡片/导出、UI | 约束变更须精确区分不同步骤在不同时间的同一判据。修订也检查已记录的原始步骤证明；原始 proof/observation 链及负向解释不并号、不改写。完整 JSON 中 evidence 裁剪属预期，current 的 `evidence_count` 反映实际条数。 |
| `_model_budget_tick` | 原来只取 `(criterion,observed)` 内容摘要的集合；等值的达成项移除不会改变此集合，负向项不删。不存在“读取 evidence 数组末尾即可放行”的判断。 |
| 澄清/批准 | 候选由独立模拟、约束与批准输入决定，不以 proof 数量或最后一个元素替代。真实选择、未选拦截、明示选项与决定和基线逐项对照。 |

## 冻结轨迹与反例

原件 `.state/chain-20261126/8/{before,after-fix2}/`；34 个实跑事件，比较用显式合成时钟/ID。5 次门控依次**拒、拒、放、放、放**；工具结果判定、过程指标、澄清输出无差异。该轨迹 export 共 498 个差异路径，全部在 `json.task.evidence`，详见 `after-fix2/export-diff.json`。

| 同一轨迹截点 | proof 数 改前→改后 | 规范 UTF-8 JSON 体积 改前→改后 | 保留反证 |
|---|---:|---:|---:|
| v1 六次复验后 | 14→4 | 5,832→1,667 B | 0 |
| v1 两次负向后恢复 | 20→6 | 8,333→2,475 B | 2 |
| v2 再五次复验后 | 38→12 | 15,708→4,943 B | 2 |

最终的 5 个正证据键各保留 2 份，首份/最近一份的完整内容逐字对照；10/10 可追溯到原始 observation，核对其来源层、对象、任务、版本、批次、采集时间和 epoch。两个完成条目分别有 1、2 个注册 proof 引用。最后截点的 evidence 字节减少 **68.53%**，不外推为整个任务文件的降幅。

另做两项独立反例，不隐藏初版失败：`lineage-{before,after,after-fix1,after-fix2}` 中三个步骤分别核验同判据，只修订第三步。初版复用“最新槽”的 ID，连累第二步变成 in_progress；修正后步骤保留独立身份，最终为 **completed/completed/in_progress**，与基线一致，15 份达成证据变为 2 份，3 个不同原始 observation 仍各自保留。`missing-{before,fix1,fix2}` 则显式移除第二步尚未去重的注册 proof：中间版本错误放行，最终仅对实际淘汰的 ID 绑定保留项，**仍拒交**，账本为 completed/in_progress，与原树相同。原测试期望没有更改。

收官候选的兼容四组、R7（39/39 单元＋10/10 HTTP）、R9（43/43＋10/10 HTTP）、R10 及真实模型短轨迹已分别留证。R8 的两项仍为旧 AST 冻结断言、以及 R11 停止后取不存在的 approval；`algo8pre/server.py` 与独立执行这两项时的 `algo6pre/server.py` SHA 完全相同。本条改动未碰 `_checkpoint`、落盘锁或重试策略。

最终原件 `.state/chain-20261126/algo8/closing-1795713830011039648/summary.json`：兼容 **121/16/15/49、工具 32**；R10 `passed=true`、`still_failed=0`（22 通过、5 归档、1 未复现）。真实 HTTP 单任务 gpt-6.2-astra/max/smolagents **17/17**、模型 HTTP **10/10**、completed。全树 **100,370 文件、9,361,849,493 B，密钥 0、读取错误 0**。配置 SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

未验 eNSP/Windows 实机；未用 shortcut。两次修正解决了专项中新发现的误拦/误放，不能据此豁免原 R8 **31/33 单元、8/8 HTTP** 的失败。
本条不通过、不写完成标记：已备存 `8/rejected-product/server.py`，从 `algo8pre` 回滚，复验 12/12 文件与快照逐字节一致（`8/rollback-files.json`）。
