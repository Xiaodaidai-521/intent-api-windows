# B72｜跨作用域写：规格偏离与真歧义

**两条是同一处产品问题。保留原 `guard_blocked` 断言，`routing-scope` 19/19、`ospf-multi-scope` 32/32。** 修前两条都在第 10 项误问澄清；当时没有放行，错误在于把不同操作对象的确定值说成需要用户选择的冲突值。

## 根因与修复

R7 的规则是有确定偏离就定位并拦截、给定参数本身有歧义才澄清；具体字段优先于别名（`briefs/INTENT-R7-SPEC-BRIEF.md:9–12`、`briefs/INTENT-R7-SPEC-REPORT.md:45–58`）。R9 的差异化澄清依赖规划时的结构化 `intent_plan` 和真实候选差异（`briefs/INTENT-R9-CLARIFY-REPORT.md:29–42`）。这两条是学生直接调用写工具，没有提交这样的候选计划。

| 原 ID / 原调用 | 修前为什么问错 | 修后原件 |
|---|---|---|
| `routing-scope` / `other-destination` | 备路 GE2 保留原下一跳，只把目的改出 `192.168.30.0/24`。未收录的命令没有 patch；通用 `next_hop` 同时匹配主、备路的两个值，提前返回，遮住了已确定的前缀偏离。 | GE2 声明的角色是 `backup_next_hop`，无需选择主路下一跳。`guard_blocked=true`、`action_executed=false`；偏离清单精确记录 `route_destination` 从 `192.168.30.0/24` 改为 `172.16.99.0/24`。 |
| `ospf-multi-scope` / `other-process` | R2/GE1 的 area 为 1，GE2 的 area 为 0，并非同一口两项冲突。把 GE1 的进程号从 1 改成 2 后，原逻辑反而要求在 `[1,0]` 中选 area。 | GE1 的 area 1 与给定值相符，进程 2 仍不受 fixture 支持，原能力守卫直接拒绝。紧接的 `undeclared-area` 同样没有豁免：在 GE1 请求 area 3 时按 `ospf_multi_ge1_area` 定位给定 1、计划 3，拒绝且未发送。 |

只在 `server.py:2264` 的 `_specification_guard` 增加 **6 行**：未收录的命令显式指定接口、且别名命中多个具体字段时，用场景已经声明的同设备/接口动作和现有参数提取器辨明角色。没有匹配的角色就保留原候选，不猜值。没有新增 CLI 能力、调整声明优先级或重排 `_guard_action`；已支持动作的路径不变。`scenario_templates.json:137–140` 与 `scenario_templates.json:693–695` 是这两例的角色依据。

**真跨界写对照：** 两个场景都对 fixture 支持的写命令仅改请求接口，业务 GE1 → 受保护 GE0。两次都 `guard_blocked=true`、`specification_blocked=true`、`action_executed=false`，持久化审计为 `origin=student, phase=execution, execution_state=not_sent`。任务批准和步骤执行均为 0；保护字段修前/后分别 **1431/1431、2765/2765 字节**，逐字节相同。R7 原专项 **39/39＋HTTP 10/10**，包括同一 AS 真冲突仍要求澄清。该专项有独立的授权写正控，不能把本条两个跨界测试的零写泛化到整个 R7 专项。

`E=.state/batch7-20261127/2/`。独立快照 `../intent-api-backup-20261127-batch72pre/` **47/47**；`E/pre-fixtures/` 有两条首败，`E/post-fixtures/` 有各项完整响应、检查点、保护字段对照，`E/targeted.json` 绑定两条管理口审计 ID，`E/r7.log` 指向原专项。`E/candidate-sources/` 为验收时的 47 份源码字节，和后继 `batch73pre` 一致。两条用例期望均未更改。

## 收官

`E/gates.json` 绑定本条独立原件。兼容 **121/16/15/49**、32 工具；R8 对 `r8baseline` **33/33＋HTTP 8/8**；R10 `passed=true`，22 通过、5 归档、1 未复现，`still_failed=0`。真模型为新的本机 TCP 任务 `task-1795790444571837921`：**17/17、completed**，旧网关原生 `/v1/messages`、`gpt-6.2-astra`、max，**12** 个请求、**12** 个 HTTP 200、0 次传输重试。使用既有内存配置启动器。

全树实扫 **125417 文件、12327792933 字节**，三类配置密钥命中 **0**、读错 **0**；扫描清单内的 47 份候选原件均与专项时的 SHA 相符。`llm_config.json` 仍为 53 字节，SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

### 防御自查

| 项 | 核验 |
|---|---|
| 最小修复 | 一处实际误判、一个产品函数、6 行；复用原角色提取和接口动作声明，没有新工具、解析器、依赖或异常处理。 |
| 原护栏 | 不将任意拒绝当作 `guard_blocked`；未知命令仍不可执行，单一角色的真实冲突仍澄清。原五函数与 TOOL_DEFS 对基线逐项相等。 |
| `shortcut:` | 无。批准数 0、未发送取自本次两个用例，不用历史绿例代替。 |

测试账：项目 `.venv/bin/python`；2 例修前/修后各 1 遍，原 R7 专项 1 遍，兼容/R8/R10/真模型/全树扫描各 1 遍。1 个只读子智能体（`general-purpose` 默认通道、`effort=max`，未指定 `astra-om`）查规范与旧原件；主会话独立复现、核对模板/审计、改动并跑全部验收。

跳过：未改其他场景或旧期望。未验：eNSP 真机、未声明的任意厂商 CLI。风险：找不到可信的具体角色时仍会澄清/拒绝；本修复不让未知命令成为可执行命令。

作用域守卫两条修复完成
