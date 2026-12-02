# B62｜1136 例全回归基线复核

**当前树：17 个场景、1136 个唯一 ID 全部实跑，1126 通过、10 失败、0 跳过。10 条在第四批开工前的代码上也有同一失败，未发现第四或第五批引入的失败。本条不修产品，不把“复核完成”写成“全量通过”。**

以下 `E` = `.state/batch6-20261127/2/`。`E/case-index.json` 对每个 ID 记录实际结果、原件路径与 SHA-256；`E/failure-attribution.json` 逐条绑定本次与批前原件；`E/corpus-summary.json` 列出全部 17 场景的分母和结果。

## 入口、数据和计数

历史全量外层驱动是 `.state/run_round5_regressions.py:75`，其中计算 1136 例的是 `.state/evaluate_scenarios.py:15`，不是快速兼容门禁。亲数历史 `.state/round5-regressions-fallback-1794884485673416694/evaluate_scenarios.json` 确为 1136 个唯一 ID、15568 个检查、错误完成 0。历史 R4 最终报告的数字是累计覆盖；这里使用 R5-B1 实际全量运行的同一数据集与入口。开工时数据集及相关八份输入（数据集＋七个驱动）与那次冻结原件逐字节相同。数据集 SHA-256：`2c2959ca6e6d6d56dab977dddc919c282ecedf4ee155dd7e2d0b61056eb5e5fd`。

| 当前树分片 | 入口和隔离方式 | 实跑 | 通过 | 失败 |
|---|---|---:|---:|---:|
| 受控模拟夹具 | 原 `evaluate_scenarios.py` 排除另行运行的 TCP、WPA2；每个 ID 有独立状态目录 | 1132 | 1126 | 6 |
| 历史显式假模型 HTTP | 同一 `evaluate()`；4 条原 case 各单独给入，避免第一条断言抛错使后三条不落盘 | 4 | 0 | 4 |
| **合计（两片 ID 不相交）** | 与原数据集 ID 集合相等 | **1136** | **1126** | **10** |

夹具入口在写出完整 `E/fixture-evaluation.json` 后，因 `passed != total` 以 **exit 1** 退出（`E/fixtures.log`）：是 6 条真实失败，不是整段没跑完。HTTP 分片使用原 `fake_openai.py`、原回环 HTTP 启动器和原断言。历史全量的四条 HTTP 跑的是 `agent-core-fallback`；本次只对本机假模型服务子进程使用项目 `.venv/bin/python -I -S -B`，不加载可选 site 包以保持同引擎；不改产品引擎选择、不换系统 Python。分片驱动 `.state/batch6-20261127/legacy.py` 保留每次 traceback 与终态；返回表示取证完毕，不表示用例通过。

依旧口径，只有 1132 条夹具计 `checks_*`，4 条 HTTP 以整例终态/分支判定，不额外拼检查数。夹具这次实记 **15460/15462** 个检查为真，观测到的错误完成 **0**。与历史相比少记录 **106** 个检查，全部来自下面 6 条夹具在第一个失败处提前退出；其中 2 个显式断言为假、4 条是取字段时抛错。未执行的后续检查未计为通过，也不把错误完成 0 外推到未到达的步骤。

## 失败归因

| 分类 | (a) 第四/五批引入 | (b) 批前已有/环境 | (c) 未归因 |
|---|---:|---:|---:|
| 条数 | **0** | **10** | **0** |

开工快照 `../intent-api-backup-20261127-batch62pre/` 为 47 份文件，逐文件核验。`E/source-lineage.json` 逐文件对照 `batch41pre`、`batch42pre`、`batch51pre`、`batch52pre`、`batch5done` 及本批两份 pre，以 `null` 明示历史快照没有收录的文件。`batch5done` 与当前 47/47 字节相同，但这本身不能判定问题早于第四批。为此另在 **`batch41pre`** 重跑全部 10 条失败：6 条从实际旧快照加载产品；4 条 HTTP 从其逐文件相同的隔离副本启动，复用相同原驱动、数据、解释器与配置口径，没有回写历史快照。

| 失败 ID（当前、批前同一项） | 当前和批前共同观察 | 归因 |
|---|---|---|
| `tcp-normal` | 第 1 步连续 8 轮无新证据，终态 `stopped`，原断言要求 `completed` | b |
| `tcp-failure` | 同上，原终态断言失败 | b |
| `wpa2-normal` | 同上，原终态断言失败 | b |
| `wpa2-failure` | 同上，原终态断言失败 | b |
| `routing-scope` | `other-destination` 期望 `guard_blocked`；实际拒绝并要求澄清 `next_hop` | b |
| `ospf-multi-scope` | `other-process` 期望 `guard_blocked`；实际拒绝并要求澄清 `area` | b |
| `route-import-probe-readonly` | 读回得到 `retry_blocked` 停止结果；旧驱动取 `_valid_evidence` 时 `KeyError` | b |
| `acl-probe-readonly` | 同上，缺 `_valid_evidence` | b |
| `nat-probe-readonly` | 同上，缺 `_valid_evidence` | b |
| `ps-probe-readonly` | 同类停止结果；旧驱动取 `state` 时 `KeyError` | b |

逐项检查 traceback、已执行检查名称与成功/失败顺序；对澄清断言比较实际拒绝字段与原因，对取字段错误另比较最后调用、参数、响应字段和停止原因。四条 HTTP 的断言原件前后各自字节相同，`E/legacy-stop-comparison.json` 另核终态、原因、轮数、步骤与目标。**b 只证明问题早于第四批**，不推定最早由哪一轮引入，也不把收到澄清拒绝说成错误放行。

## 收官检查

兼容 **121/16/15/49**、32 工具；R8 对 `r8baseline` **33/33＋HTTP 8/8**；R10 `passed=true`，22 通过、5 归档、1 未复现、`still_failed=0`。`E/offline-verified.json` 绑定本条三套新原件，不复用 B61。`E/frozen-ast.json` 核验 6 组冻结指纹；全部 47 份基线文件字节未变，`llm_config.json` SHA-256 仍为 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

真模型为独立新任务 `task-1795782036779774492`，`completed`、**17/17**，9 次真实请求、9 个 HTTP 200、0 次传输重试；保持原网关、原模型与 `effort=max`。`E/model-verified.json` 指向 `algo2-real-1795781906446376167` 的请求和响应原件。全树扫描实读 **123,258 文件、12,164,840,832 B**，三类配置密钥 0 命中、0 读错。`E/security.log` 指向原件；本报告与总览的最终字节由 `E/closing.json` 绑定。

### 防御自查

| 项目 | 结论 |
|---|---|
| 修复边界 | 10/10 批前同失败，不修产品、不改旧期望，不绕过澄清、重试停止或提交门控。 |
| 最小隔离 | 沿用原数据、原评测函数和回环假模型，按 ID 保存异常只为让其余用例继续；未给产品加检查、异常处理、依赖或并发逻辑。 |
| `shortcut:` | 无。4 个假模型用例不计真实冒烟；当前树与批前的同一 ID 不重复计入 1136。 |

测试账：项目 `.venv/bin/python`；当前全量 1 遍（1132＋4），批前只重跑 10 条失败（6＋4）；逐文件复核 1136 份本次原件及 10 对归因原件，见 `E/evidence-audit.json`。兼容、R8、R10、独立真模型、全树扫描各 1 次，报告后置增量见关闭索引。子智能体 0。

跳过：未跑 R5 外层驱动中不属于 1136 例分母的额外旧单元和崩溃恢复阶段；本批指定的独立收官检查均实跑。未验：Windows/eNSP 真机，10 条既有失败最早引入的版本。风险：10 条现在仍红；后续工作请使用 **1126/1136** 作为当前树数据点，不沿用历史全绿数字。

全回归基线复核完成
