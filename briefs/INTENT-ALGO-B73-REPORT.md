# B73｜分开验证设备读回与已停任务的回执

**四条都是旧驱动取证缺陷。只改驱动，四条 216/216 个检查通过；历史 154 个检查逐名、按原顺序全部走完，31 个拒交反例一个未少。** 本条没有修产品、没有改期望，也没有为已停任务补造 `state` 或 `_valid_evidence`。

## 根因与契约

旧驱动先在正确基线把步骤推进到 `ready_to_finish`，再注入一个业务反例，调用 `finish_task`。它确实进行了收尾独立回读并发现目标不符。R11 将 `finish_task` 定为宽动作，首次实际失败即交人（`server.py:1575`、`server.py:2746`、`intent_retry.py:183–197`）；停止后普通 `read_lab_state` 在执行前就返回（`server.py:872–882`）。不能把停止回执当作设备观测。**具体写批准也不等于恢复已停止任务**，本批没有恢复任何一个已停任务（裁决见 `briefs/INTENT-R11-RETRY-REPORT.md:195–204`）。

`E=.state/batch7-20261127/3/`。本条修前四份 `E/pre-fixtures/<ID>/summary.json` 中，`finish_task` 均为实际拒交，下一次读回均有 `ok=false, stopped=true, retry_blocked=true, stop_reason, handoff`。R11 原 HTTP 原件 `.state/round11-retry-tests-1795578073445225521/http.missing_field_b_record/api-journal.json:2205` 有同型回执；`http.preexecution_gates/api-journal.json` 的普通非重试停止也不提供设备观测，但不带 `retry_blocked`。不是产品缺字段。

| 原 ID | 第一个故障与旧异常 | 原检查＋新增检查 | 独立拒交 | 终验实际观测 / 与目标不符 |
|---|---|---:|---:|---:|
| `route-import-probe-readonly` | 过滤未绑定，业务通但泄漏前缀；下一读取 `_valid_evidence` 抛错 | 52＋24 = 76 | 12 | 192 / 72 |
| `acl-probe-readonly` | 前置宽规则遮蔽拒绝，业务通但策略不成立；下一读取 `_valid_evidence` 抛错 | 32＋12 = 44 | 6 | 60 / 32 |
| `nat-probe-readonly` | 宽选择器翻译了范围外流量；下一读取 `_valid_evidence` 抛错 | 36＋12 = 48 | 6 | 78 / 39 |
| `ps-probe-readonly` | `protect` 丢弃违规帧但未按目标关口；下一读取 `state` 抛错 | 34＋14 = 48 | 7 | 70 / 37 |

修复在 `.state/evaluate_fixture_cases.py:53`。主读回矩阵仍走原正式工具和全部业务断言；每个负向终验另建独立本地 mock 任务，实际开工、取得基线证明、复制该反例的**模拟设备输入**（不复制任务、证明或重试状态），再从 `ready_to_finish` 走正式终验。逐字段比较终验原始观测和主探针刚取得的值、原模板目标、证据归属和非匹配项。随后再向该已停任务发一次 `read_lab_state`，断言确切停止回执、同一交接及适配器实际调用数 **0**。

`E/verified-fixtures/<ID>/counterexamples/<反例名>/` 有 **31** 个不同任务的检查点；共 **400** 项新鲜目标观测，其中 **180** 项与目标不符，均非缺字段。每个任务都是 `finish_task / wide` 首次尝试 1、自动重试 0、盲重放 0、交人 1。新增 **62** 个检查分别绑定真实负向终验和停止回执；四个原矩阵仍执行保护字段前后字节比较、未完成不得导出等尾检。`E/targeted.json` 绑定各案例原件与计数。独立快照 `../intent-api-backup-20261127-batch73pre/` **47/47**，候选只改 `.state/evaluate_fixture_cases.py`。

### 防御自查

| 项 | 核验 |
|---|---|
| 不放宽断言 | 未用 `.get(..., 默认值)` 吞掉异常。比较各反例终验的完整目标路径和值，保留原读回、业务、保护字段和未完成轨迹断言。 |
| 不绕过停止 | 独立任务自己开工并取得有效步骤证明；不清除 `halted`、不重放旧批准，不调用产品内部执行函数来伪造停止后的观测。 |
| 复杂度 | 复用原 `call`、`record`、`blocked_completion` 及模块装载方式；无产品改动或新依赖，停止后的执行计数来自标准库调用探针。 |
| `shortcut:` | 无。31 个任务是原反例的取证单位，不拆成新 ID，不扩大全量分母。 |

测试账：项目 `.venv/bin/python`；4 条修前各跑 1 次，候选专项跑 2 遍。第一遍不是绿：驱动局部变量 `patch` 遮蔽了新增探针的同名导入，4 条在第一份负向终验证据后报 `NameError`，原件保留在 `E/post-fixtures/`。只改为显式 `mock.patch` 后复验，`E/verified-fixtures/` 四条通过；未重跑不相关单测。1 个只读子智能体（`general-purpose` 默认通道、`effort=max`，未指定 `astra-om`）查契约；主会话从修前响应、原停止路径、31 份新检查点及历史检查名独立核实。

跳过：未对已停任务做恢复或重新发配置，这不是通过条件。未验：eNSP 真机、真实报文或设备计数器。风险：这些是受控适配器的确定性业务观测，不能当作真实设备的验收。

## 收官

本条独立运行兼容、R8、R10、真模型及全树扫描各 1 次，逐份核验见 `E/gates.json`。兼容 **121/16/15/49**、32 工具；R8 参照 `r8baseline` **33/33＋HTTP 8/8**；R10 `passed=true`，22 通过、5 归档、1 未复现，`still_failed=0`。

真模型 `task-1795790658509746598` **17/17**，`completed`；已授权旧网关原生 `/v1/messages`、`gpt-6.2-astra`、max，**11 次请求、11 个 HTTP 200**、0 传输重试。与 B71、B72 均非同一任务。全回归结束后全树实扫 **132914 文件、13918826928 字节**，三类配置密钥命中 **0**、读错 **0**。`llm_config.json` 保持 53 字节，SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

最终树另按 R5 同口径实跑 **1136/1136**，没有把专项四例另加到分母：实测索引 `E/case-index.json`，复数 `E/corpus-summary.json`，总览 `briefs/INTENT-ALGO-BATCH7-REPORT.md`。

只读探针四条修复完成
