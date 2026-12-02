# 第 7 条：提交门控计数与历史摘要

开工在第 6 条回滚后，`~/workspace/intent-api-backup-20261126-algo7pre/` 的 12/12 文件与产品相同。`.state/chain-20261126/7/before/` 独立记录 34 个轨迹事件、5 个 gate 和完整导出。以下为**改代码前**核实的消费方与保留边界（行号以 algo7pre 为准）：

| 消费方 | 需要什么、据此怎样处理 |
|---|---|
| `server.py:1040–1074` `_submission_gate`、`_finish_task_tool`、agent 最终答复 | 当前 gate 读权威账本与 checklist，不读旧快照；唯一遍历 history 的计算是 `incorrect`（看 allowed、all_completed、check.status）。保留当次判据，计数使用同一公式单次递增。 |
| `server.py:1325` full/current、`GET /v1/state`、checkpoint/restore、`_export_trace_tool` JSON | 携带整个 history，不提取快照的私有字段。保留每次 gate 原字段（id、任务、版本、时间、来源、是否启用、放行、结果、完整 unmet），披露裁剪的历史字段。当前完整账本/checklist、修订存档和历史旧格式记录不改。 |
| `index.html:479,482–503` | 分项依据、证据 ID 读当前账本和 checklist；“提交审计记录”以 `valueText` 显示**完整历史对象**。显示每次历史判断、未过原因与每一项当时的 id/status；不假称裁剪后仍展示过去每个字段。 |
| Markdown 导出、trajectory、replay（`server.py:3132–3153`） | 读步骤记录、证据卡和重试审计，不按 history 生成。输出须逐字节相等。 |
| `.state/validate_round8_ledger.py:151–153,335–340,414,492–505` | 查 outcome、unmet、**历史条目索引 1 的 status**，再核数据库/恢复/导出中的历史一致；仅保留 all_completed 不够。按原顺序保留每个 ledger item 的 id/status。 |
| R8/R9/R11 和 algo2 真模型及交付驱动、R10 失败集 | 读 origin、allowed、outcome、记录数和聚合指标。保留原键、含义和事件顺序。其它代码未发现以旧 verification_snapshot 的完整文本作门控依据。 |

据此只在新记录中保存两类摘要：账本 all_completed、每项 id/status 和未过数；检查清单的 id/status 与未过数。完整 `unmet` 保留当时被拦的原因、条件与证据。旧检查点不迁移，恢复后的 metrics 从已有计数继续累计。导出的逐路径变化如下，不能以“无行为差异”代替载荷披露。

## 等价、体积与导出

`7/after/{trace-diff,export-diff,summary}.json`：34 个轨迹事件，5 次门控依次**拒/拒/放/放/放**，与改前逐个相等；每次返回的完整 gate、metrics、所有工具输入与澄清结果的差异 **0**。在 `7/restore-old-history.json` 单独验证，真实 restore 读入用开工轨迹构造的旧格式检查点：原 5 条完整 history 不动，追加 1 条摘要后 allowed 从 3 增为 4、blocked 仍 2、incorrect 仍 0。

5 条历史记录大小（规范化紧凑 UTF-8 JSON，B）分别 **3511→1742、3208→1376、2745→863、2850→903、3455→889**，合计 **15,769→5,773 B，减少 63.39%**。导出类型/值全路径 diff 共 **333**（323 个删除、10 个新增；无原路径值替换），按 5 次提交分别为 58、60、62、64、89。仅 `json.task.submission_history[*]` 有变化：

- `ledger_snapshot` 移除 `schema_version/task_version/created_at/declared_requirements`；每个 item 移除 `title/step_index/check_index/source/evidence_ids/updated_at`，保留 id/status 与顶层 all_completed。
- `verification_snapshot` 移除 `schema_version/task_version/checked_at/all_passed`；每个 item 移除其中存在的 `title/step_index/reason/condition/source/evidence_ids/actual/evidence_gap`，保留 id/status。
- 每个快照各新增 1 个 `unmet_count`。完整未通过项（含原因）继续保留在同一 gate 的 `unmet`。**所有 333 条具体路径和旧/新值**见 `7/after/export-diff.json`；Markdown、trajectory、replay、JSON 中的权威账本/checklist 与其它公开数据均无变化。

最终收官 `.state/chain-20261126/algo7/closing-1795712874978205078/summary.json`：兼容 **121/16/15/49、工具 32**，R10 `passed=true`、`still_failed=0`（22 通过、5 归档、1 未复现）。R8 **31/33 单元、8/8 HTTP**，其中 `test_full_current_disk_export_preserve_new_records` 通过。真模型 gpt-6.2-astra/max/smolagents、一次真实 HTTP 任务 completed：**17/17、模型 HTTP 10/10**。全树 **99,440 文件、9,313,062,495 B、密钥 0、读错 0**；配置 SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

未验 eNSP/Windows 实机；无 shortcut。R8 与第 6 条、与本条开工树（相同 server SHA）是同一对失败：R7 旧 AST 冻结断言、R11 停止后旧用例仍索取写批准。未拿摘要缩小或 8/8 HTTP 代替专项全绿，未作违反红线的修复。
本条不通过、不写完成标记：已备存 `7/rejected-product/server.py`，从 `algo7pre` 回滚，12/12 与快照逐字节相等，见 `7/rollback-files.json`。
