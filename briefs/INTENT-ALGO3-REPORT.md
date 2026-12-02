# 第 3 条：命令描述索引与调用内复用

**专项未达标：描述与索引命中完全等价，实算次数 4 → 1，但冻结回放的五次中位未达到“不升”。** 基线、候选原件在 `.state/chain-20261126/3/`；这不是一个通过的交付。

## 基线与复测

开工核对 `algo3pre` 与现树：lab `1d84c4f6…`、server `0a7c86ba…`、配置 `80ca5c18…`。候选只改 `lab_backend.py` 与 `server.py`。按 `(device, command)` 保留第一条精确命中，设备内按 fixture 顺序尝试预编译 `fullmatch`；任何精确命中始终优先于 pattern。描述仅在当前工具或直接预演/决定的动态作用域内共享，退出（含异常）即释放；作用域不是设备级持久缓存，port-security 的描述依赖 state 版本。

- 原注册工具入口 `_tools_call → call_tool`，已开工 campus，连续两次读 `R1/display current-configuration`：每次分别计 `MockEnspAdapter.describe` 函数进入数（基类委派不是第二次计算）。**[4,4] → [1,1]**。这组计数不是 HTTP 压测。
- 17 场景，**1,527/1,527** 完整描述和完整命中条目逐字节相同（797,602 B、SHA `713390dbde2b7819ca62f6db5cc8c483a2b43ef529791afccdc77c1d55d26e2d`）。含跨设备同名、同设备重复与重叠 pattern 的 4 例合成优先级测试、非法输入和静态 MAC 槽不同状态。fixture 测试不是实机记录。
- 原 `campus-layered-probe`，每次新目录、55/55 检查、32 条调用。改前五次 **578.797、651.989、609.512、549.232、591.217 ms**，中位 **591.217 ms**。初次候选 1,007.488 ms；修正空 patch 的不必要深拷并统一解释器参数后 790.062 ms；最后收窄状态相关键、去掉重复 entry 取值后，五次 **751.135、722.773、799.241、712.491、740.125 ms**，中位 **740.125 ms**。这些是整条回放耗时，不把差额归因于单次 describe，也不以最小值或微基准代替验收。三次候选均保留：`after`、`after-fix1`、`after-fix2`。

## 调用点核查（行号以 algo3pre 为准）

| 调用处 | 用途、复用范围与原地写核查 |
|---|---|
| server:1034 | 过程指标仅读 `read_only`，不改描述；与同一工具的护栏和执行复用。 |
| server:1199 | guided 建任务逐条验证练习命令，只读 `ok`；不借用建任务前适配器结果。 |
| server:1286 | 对每个计划 action 读只读标志，与 1283 护栏共用；澄清的试算副本不是同一状态。 |
| server:2140 | query_state 子读的只读门槛，与 2139 护栏、直接/重试分发共用；不改返回值。 |
| server:2274 | 护栏读 `ok/error/device/interface/fields/patch`；规格参数提取另建列表，未写描述或 patch。 |
| server:2392 | 逐 action 批准评估读 patch/interface，计算自己的 facts/rules。非 CLI 替换的是局部 patch，不改描述。 |
| server:2504 | preview 读 description 并把 patch 作为 effect；合并前置状态用新 dict，不改 patch。同次预演的评估共用。 |
| server:2806 | 只读 query 门槛，与同一次 `call_tool` 的护栏/执行复用。 |
| server:2832 | 正常工具读只读标志，作为重试分类输入，不写描述。 |
| server:2853 | 收敛 no-change 比对只遍历 patch，未写。 |
| server:2922 | 人工选择读取每个 action 的 patch，更新独立 `selected_patch`；批准是新请求，不能复用发起批准前的描述。 |
| server:3105、3106 | 学生输入和练习目标是两个查询；相同命令局部复用，不同命令各算，两个结果都只作比较。之后新工具调用需重新取值。 |
| lab:427、552–560 | 基类从 entry 构造独立返回 dict/patch；mock 的静态 MAC 槽检查**会写**本次新结果的 `ok/error`，在共享前完成，不改 fixture；不同状态不混用。 |
| lab:1401、1606 | mock/console execute 只读描述；写命令更新 lab state 而非 patch。独立调用仍能直接执行。控制台本轮未连真机。 |
| clarify:71、99、143 | trial/baseline 分别取描述。写的是 trial.state、baseline.state 或新的局部 patch/targets，不是 description。次序可能改变模拟状态，不同 trial 不借用 live 描述。 |
| retry:61；server:2656、3073 | 是 `retry_policy.describe`，读取目标、参数与只读标志，返回自己的 action，不委派 LAB.describe。未修改重试策略。 |

`intent_retry.py`、失败集/驱动 SHA 未变。`3/audit-files.json` 对照开工快照复核了 `_checkpoint`、`_persist_environment`、`PERSIST_LOCK`、`_LabState`、`_values` 与 relay 常驻路径。未用 shortcut；未改测试或期望。

## 收官与回滚

候选通用收官 `.state/chain-20261126/algo3/closing-1795708105721113036/summary.json`：兼容 **121/16/15/49**、工具 **32**；R7 **39/39 + 10/10**，R9 **43/43 + 10/10**。R10 `passed=true`，22 通过、5 只归档、1 未复现，`still_failed=0`。真实 HTTP 的 gpt-6.2-astra / max / smolagents 已完成一次，17/17、模型 HTTP 200 **10/10**；全树 **96,353 文件、9,111,863,535 B，命中 0、读错 0**。配置 SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7` 不变。

未验 eNSP/Windows 实机；共用收官通过不抵消性能门槛。未继续调参或用新基线替换第一份实测。
同一计时门槛两次修正后仍不过；已先留存 `3/rejected-product/` 再由 `algo3pre` 回滚两份产品文件，复验 12/12 与快照逐字节一致（`3/rollback-files.json`）。不写完成标记。
