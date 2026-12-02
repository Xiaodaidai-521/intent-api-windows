# B81｜R5 一键回归入口

**入口退出码 0，全回归 1136/1136。** 修的是测试取证和三处旧回放期望，不是产品。只完成第一项诊断的反例会在 `diagnosis-completes` 断言报红；R8 冻结面和 `r8baseline` 未动。

## 根因：旧驱动把停止回执当成最后一次诊断

原 R2 驱动在空拓扑、没有本任务 TCP 会话观测时进入 B 支线。`topology` 读不到 `topologies.-1.scenario`，结果是 `found=false`、`evidence_id=null`、`evidence_gaps=["缺少观测字段"]`。旧检查只看 `outcome=命中`，漏看同一回执的 `ok=false, stopped=true, complete=false`。实际诊断动作第一次采证失败，窄动作重试开关关闭，产品已交人：尝试 **1**、自动重试 **0**。随后 `session` 在执行前被拒，返回 `retry_blocked=true` 和交接，不是一个缺字段的成功响应。旧驱动在这个回执上索取 `complete`，才有 `KeyError: 'complete'`。

这是**旧驱动取证缺陷**，不是 `session` 的产品返回结构不一致。`server.py:1150` 的成功诊断有 `complete`；证据缺口由 `server.py:1001` 生成，诊断失败判定在 `server.py:2740`，已停任务的拦截在 `server.py:872`。R11 区分“采到不符合目标的值”与“没采到可用证据”；成功记录未验证 B 并不免除后续诊断的取证要求（`briefs/INTENT-R11-RETRY-REPORT.md:210`）。没有恢复已停任务或打开重试开关。开工树失败原件见 `.state/round5-regressions-fallback-1795792911973475906/validate_round2.log`；本批逐调用复现与停止检查点见 `E/pre-unit-trace.json`、`E/pre-unit-states/`，其中 `E=.state/batch8-20261128/`。

## 修复和期望变更逐条账

| 检查 | 分类、依据及本批处理 |
|---|---|
| R2 首项、`diagnosis-completes` 和诊断落盘 | **期望不变，补取证。** 在同一任务通过原工具生成与目标不符的 `wpa2` 拓扑、发 1 条真实回环 TCP 消息。首项必须 `ok`、确实读到 `wpa2`、命中、未完成、下一项是 `session`；末项必须 `ok`、`complete is True`、无下一项，且 `session` 独立验证成功。两项落盘后才修拓扑、推进和收尾。原伪造变量、错序、禁止抢修、漂移、批准、AP 替身等检查保留。见 `.state/validate_round2.py:46`。 |
| R5 进行中任务崩溃恢复 | **期望不变，补取证。** 此夹具原已有错误拓扑，却没有本任务会话观测。实测末项甚至同时返回 `complete=true`（游标走完）与 `ok=false`（无证据已停），不能只数游标。现于进 B 前真实发 1 条消息；恢复后仍须发 **2** 条才能达原第二步判据，不用预置数据偷过。保留杀掉独立测试进程、重启先 idle、完整任务相等、续做完成。见 `E/pre-restore-diagnosis.json`、`.state/run_round5_regressions.py:123`。 |
| 独立流式 TCP：原期望 completed、C→A | **旧期望冲突。** 原目标与回放不变，3 步都缺执行前预标注；期望第一步拒绝、负向停止，不能声称走过 C。C→A 正向状态转换另在有独立会话读回的 HTTP 恢复任务实测。 |
| 独立流式 WPA2：原期望 completed、未验证 B、B→A、D→A、合计 ABCD | **旧期望冲突。** 原回放 5 步未标注，不能补写批准、分支或成功记录。原流式目标须明确交人、0 分支；有证据的未验证 B→A 和加固 D→A 分开在真实回环 HTTP 恢复夹具中验，模型停止本身不计入正向分支覆盖。 |
| 同步 `/v1/agent/run`：原期望边运行边批准、最终 completed | **旧期望冲突。** 同一缺标注的 5 步回放，原同步请求不变；现在验证同步返回的实际 trace、停止答复和任务账本，批准数必须 **0**。不再轮询代批。正向批准仍由待批准恢复及 R2 一次性批准检查覆盖；它不是这个同步模型请求的成功轨迹。 |

三处停止期望的依据相同：R5-B2 要求智能体执行前自行标注，不许后台代标（`briefs/INTENT-ROUND5-B2-BRIEF.md:6`）；R3 无新证据预算及交接（`briefs/INTENT-ROUND3-REPORT.md:53`）；B71 已裁定该假模型的未标注输入不能判业务成功（`briefs/INTENT-ALGO-B71-REPORT.md:7`）。三个原请求均在改相应期望前单独取证：`E/post-r2-probe/` 有流事件、同步响应和任务原件。不是观察到 stopped 就通过：共用检查要求 `parse_intent` 的精确拒绝、所有待标步骤、8 个无证据轮、非 R11 停止、0 执行/记录/批准/证据/分支、未证交接及未完成答复。R5 显式指定旧回放模式；通用状态机驱动未指定时仍走原成功和分支断言（`.state/validate_state_machine.py:18`、`.state/validate_state_machine.py:76`）。四条正式场景的输入、期望、假模型与评测器均未改。

## 反例，可独立复跑

`E/check_incomplete.py` 明确注入**测试故障**：扣住最后一次 `session`，用产品刚返回的真实首项回执测试原断言，不造一个假的完成标志。实际权威记录只有 `topology` **1/2**，`complete=false`，失败的正是 `AssertionError: diagnosis-completes`；不是靠别处报错假装检出。原件 `E/replayed-counterexample/summary.json`。复跑：`.venv/bin/python -IB .state/batch8-20261128/check_incomplete.py <新的取证目录>`。没有捕获产品 `KeyError` 作为通过条件。

## 基线及独立门禁

- 开工备份 `../intent-api-backup-20261128-batch8pre/` **362** 份与开工树逐字节相同。另存 `../intent-api-backup-20261128-batch81pre/` **372** 份并回读核验（根文件 14、驱动及其输入/清单 130、简报 209、fixture 17、regressions 2）。`E/baseline.json` 保存逐文件指纹；`E/candidate.json` 的既有文件差异只有上列 **3** 个驱动，产品 **0** 改动。R8 的 5 函数和整个 `TOOL_DEFS` 赋值 AST **6/6** 相同，冻结备份文件 SHA 未变。
- 兼容 **121/16/15/49**，32 个工具。逐份核验七个原始 summary 的 SHA 和计数：88＋17＋12＋4＝121，另 16、15、49。R8 **33/33 单元＋8/8 HTTP**，两份 unittest 日志均为 `OK`；R10 **`passed=true`、`still_failed=0`**，28 份案例原件为 22 通过、5 仅归档、1 个间歇问题未复现。见 `E/verified-gates.json`。
- 真模型为本批新任务 `task-1795798646662030525`，已授权旧网关、`gpt-6.2-astra`、max、官方 smolagents。逐份核对请求/响应原件：**9 次请求、9 个 HTTP 200、0 传输重试**；本机 TCP **3** 条完整回显，任务 `completed`，**17/17**。0 个批准、未动设备；运行时配置已清空，网关未改。见 `E/verified-model.json` 及其指向的 `task.json`、`wire/model-http.jsonl`。
- 全树安全扫描实读 **148523** 个普通文件、**17150433207** 字节，网关 access、原旧路由、其他配置密钥三类均 **0 命中、0 读错**；2070 份运行时配置均为空原件、0600。`llm_config.json` **53** 字节，SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7` 与开工值相同。`E/security.log` 指向本次全扫原件，报告后的增量扫描另见 `E/security-delta.log`。

## 一键全程及与前批的对表

从项目根运行：

```sh
.venv/bin/python -IB .state/run_round5_regressions.py --python "$PWD/.venv/bin/python" --label smolagents --port 19483
```

未用 `--legacy-only`、未排除场景。**退出码 0**（`E/r5.exit`），五个子脚本全为 0，运行 **433.671 秒**，一键入口使用本地假模型、真实模型请求 0；上面的 17 项是真模型另一条独立轨迹。原件目录 `R=.state/round5-regressions-smolagents-1795798373153915953/`。

| 阶段 | 实测及比较 |
|---|---|
| 规则／旧工具／R2 | 规则拒绝未验证 A，5 条记录 `B,C,D,A,A` 并完成；旧工具 **13/13**。R2 **42/42**：保留原 40 个名称，其中 38 个检查表达式 AST 不变、2 个加强，另加 2 个观测前提。 |
| 独立状态机 | 原 TCP/WPA2 目标分别建立 3/5 步，均 `stopped`，8 轮、0 记录、0 批准。原通用成功模式 **7** 条分支断言的 AST 未变。这里验的是拒绝，不当成正向模型完成。 |
| `evaluate_scenarios` | 单次实跑 **17 场景、1136 个唯一 ID、1136/1136**，未跳过。**1132** 个夹具＋**4** 个回环 HTTP 正式用例；逐个对照 B7 原件，**15630/15630** 个夹具检查名称和顺序不变，**1137** 个夹具反例中错误完成 **0**。4 个 HTTP 的终态谓词和拒绝复查结果均与 B71 一致，不把停止算作业务成功。复数脚本及指纹 `E/recount_r5.py`、`E/verified-r5.json`。 |
| 恢复和同步 | TCP 在步骤 2 前杀掉自己的临时服务（退出 −9），重启后先 idle，恢复任务与杀前逐字段相等；真发 2 条后 `completed`，两步实际记录分别 `B→A`、`C→A`。另一次重启恢复待批策略，批准前未部署，批准后 `preparing→sent→effect_confirmed`、`D→A`。同步旧回放 `stopped`，0 批准。原件 `R/restore-before.json`、`R/restore-after.json`、`R/states/`、`R/summary.json`。 |

### 防御自查

| 项 | 核对结果 |
|---|---|
| 范围、入口、复用 | 无产品修改、无新增依赖或重试，不更改冻结面、模型、预算、数据集或成功判据。流式和同步复用同一组停止契约断言；没有针对 `KeyError` 补默认值。 |
| 正反证据 | 正例走公共工具与真实回环；负例只持有未完成回执。3 个未标注请求均未代标、未代批、未恢复停掉的任务。 |
| `shortcut:` | 无。分母、历史绿色检查和原始红例均可复核；没有把假模型、AP 单元替身或归档案例报成真机成功。 |

测试账：全程项目 `.venv/bin/python`。R2 原故障复现 1 次、修后专项正例 1 次，未完成反例现场及留档复跑各 1 次；恢复夹具缺观测专项 1 次、流式/同步原目标取证 1 组；最终一键全量 1 次（已含 R2 和 1136，不重复计分）。兼容、R8、R10、真模型和全树密钥扫描各 1 次，报告后另做增量扫描。沿用 B7 解释器包装器让兼容及 R10 的基础解释器对照也用项目 venv 加 `-S`。子智能体 0，主会话执行并亲核。

跳过／未验／风险：未另跑 fallback 整套、Windows 或 eNSP 真机；本批官方引擎跑的是全部用例。未预标注的同步目标不证明正向同步批准成功；R10 的 `r5-checkpoint-fixed-tmp-race` 本次未复现，不宣称消除竞争。无推送、PR、对外消息、新购买或订阅、部署或服务器配置变更；仅按授权使用原模型网关，未触及 CTF／小镇／countercase 仓库。

R5 一键回归入口修复完成
