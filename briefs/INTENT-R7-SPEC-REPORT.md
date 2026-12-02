# 意图网络第七轮：执行前规格护栏实施报告

日期：2026-11-21。边界及验收依据：`briefs/INTENT-R7-SPEC-BRIEF.md`。

## 结论与门禁实数

执行前规格比对已接入原护栏、预标注、预演及批准前复核链路。偏离动作不发送，返回逐参数偏离清单并保存任务审计；忠实计划、只读动作、原批准与拒绝语义保留。没有新增自动重规划流程。

本次续跑先核对已有测试原件、截图哈希、实际模型请求及当前源码哈希，只补本报告与新增文件安全收口；**续跑新增产品测试 0 次、浏览器验收 0 次、模型请求 0 次**。下面数字来自此前本轮真实运行，不是重跑或沿用旧轮次成绩。

| 门禁 | 已亲验结果 | 原始证据 |
|---|---|---|
| 规格专项单元 | 39/39，失败 0、错误 0 | `.state/round7-spec-tests-1795227102800707448/summary.json` |
| 规格专项 HTTP | 10/10；实际请求 54/54 HTTP 200 | 同上，`api-journal.json`、`http-journal/device-calls.jsonl` |
| 新偏离清单 UI | 26/26；实际请求 24/24 HTTP 200；真实截图 7 张 | `.state/round7-spec-ui-1795227098614/summary.json`、`visual-review.json` |
| 原批准页 UI 兼容 | 22/22；实际请求 15/15 HTTP 200；真实截图 6 张 | `.state/round6-confidence-ui-1795226962783/summary.json`；这是原驱动在本轮源码上的新运行 |
| 完整真模型任务 | 1/1 完成；验收断言 16/16；模型实际请求 13/13 HTTP 200 | `.state/round7-spec-real-1795229919153944098/summary.json`、`wire/model-http.jsonl`、`task.json` |
| 真模型原生批准 UI | 18/18；实际浏览器分别批准步骤提案、单条写操作；真实截图 4 张 | 同上，`real-ui-1.json`、`real-ui-2.json`、`visual-review.json` |
| 快速兼容四组 | 121/121、16/16、15/15、49/49 | `.state/round7-spec-compat-1795226968193714823/summary.json` |
| 产品边界 | 比较 28 个产品文件；仅 3 个修改，25 个不变；17 个 CLI fixture 不变 | `.state/round7-spec-scope-1795229918980542625/summary.json`及三份差异文件 |
| 全树实际密钥 | 扫描 79,200 个普通文件、8,322,318,063 字节；全部密钥组 0 命中；读取错误 0 | `.state/round7-spec-security-1795230423395114718/summary.json`、`tree-inventory.json` |
| 空配置 | 产品配置保持原始 53 字节；107 份 runtime-config 均为原始空配置且权限 0600 | 同上 |
| eNSP 真机 | **未验**；本轮设备交互全部为隔离 mock | 所有设备/后端日志及真实任务结论 |

通过门禁采用的 UI 断言为 **48/48（26+22）**，另有完整真模型 UI **18/18**；采用的真实 PNG 文件共 **17 张（7+6+4）**，已逐张打开亲验并核对原始哈希。原 UI 驱动的两张 mixed-plan 图实际处于相同滚动位置，计作两个截图文件，不冒充两个不同场景。失败、诊断及被后续证据替代的截图另存，不混入通过门禁的 17 张。

报告新增文件的安全收口已通过；最终字节、配置及源码哈希核验见末节。

## 1. 接入位置与执行行为

只修改三个产品文件：

- `intent_guard.py:59`：新增共享规格信号提取函数 `specification_parameters`，同时读取已有声明及计划动作，保留字段角色和显示原值。
- `server.py:1957`：新增 `_specification_guard`，由原 `_guard_action` 调用；原 `call_tool`、`_preview_action_tool` 保留结构化偏离结果。
- `server.py` 的 `_annotate_decision_points_tool`：提交计划时按该动作所属步骤的判据比对；失败不安装计划，不擅自修改待规划步骤。
- `server.py` 的 `_decide_approval`：复用已有发送前 fresh preview。若此时命中偏离，批准失效、动作不发送，详细偏离结果仍返回客户端；没有改发送、恢复或检查点实现。
- `index.html`：在原任务状态区显示规格拦截记录；原批准操作遇到发送前规格拦截时刷新任务记录。长 JSON 的折行样式只作用于新增的 `#specificationBlocks`。

没有增加新工具、平行执行入口、定时任务、常驻服务、模型评分或固定重规划脚本。智能体从工具观测取得偏离清单，自行决定是否及如何重新规划。

命中偏离时返回：`ok=false`、`guard_blocked=true`、`specification_blocked=true`、`replan_required=true`、`action_executed=false`，以及 `deviations` 和 `specification_audit_id`。这些字段提供观测与打回信息，不自动调用重规划工具，也不自动代批。

## 2. 给定参数来源与判定口径

给定规格仅取已有数据，优先顺序为：

1. 原始入口意图 `approval_intent`，不用智能体后来重写的任务目标替代。
2. 已声明的任务 `requirements`。
3. 动作所在步骤的成功判据 `checks.path / checks.equals`。
4. 已有任务 `allowed_interfaces`。
5. 现有场景模板 `target_state` 与 CLI fixture 的 `correct_state`。
6. 原适配器的 CLI 接口上下文。

先匹配具体字段；没有具体字段时才按已有角色别名匹配。网关、DNS、router ID、next hop 等不混成一个全局 IP 允许池，不允许拿另一个角色的合法地址为当前角色的改写背书。首次有适用声明的来源决定比对，较低优先级来源不覆盖原入口已给出的值。

同一适用来源给出多个不同值，或对应 requirements 与本步成功判据冲突时，返回原澄清口径 `clarification_required`，不伪造确定偏离值。原入口已有歧义标记时，相关类别不猜值，沿用原批准页低置信语义；定向测试保留原 39/100 及人工批准/拒绝行为。

有可识别、确定的给定值而计划值不同，才记为规格偏离。没有给定某类值就不作该类规格比较。原能力、接口保护、只读约束等护栏仍独立有效；“未给定”不等于开放原本不支持的命令。

## 3. 实际识别参数清单

范围是现有字段、fixture patch 与明确命令/赋值信号；不是完整自然语言或任意厂商 CLI 解释器。

| 类别 | 实际识别的信号或字段角色 | 比较与边界 |
|---|---|---|
| IPv4 地址 | 已有 IPv4 字段/地址列表；`ip address`；gateway/gateway-list、dns/dns-list、server-ip/RADIUS server；gateway、DNS、next_hop、server_ip、virtual_ip 等角色 | 保留具体字段与用途，单值/已有列表按角色比较；不把所有地址互相授权 |
| Router ID | `router-id`/router_id、`ospf_router_id` 等既有字段 | 独立角色，不和网关或 DNS 混比 |
| IPv4 网络前缀 | 既有 CIDR 字段；`network`、`route-static`、`abr-summary` 的地址与掩码信号；pool_network、route_destination、ACL/NAT 等已有前缀字段 | 将明确掩码信号转为前缀长度；比较既有前缀，不扩展为任意命令解析 |
| 前缀长度 | 既有整数 prefix 字段、`ip address ADDRESS MASK` 的明确掩码 | 如给定 /24、计划掩码 /23，定位到 prefix_length |
| AS 号 | 十进制 `bgp`、AS、AS号、as-number、local-as，以及 as/asn/as_number/local_as 等声明字段 | 字符串/整数统一为十进制数；没有新增 BGP 执行能力 |
| OSPF area | `area`、`ospf_area`、`ospf_ge2_area`、`ospf_multi_ge1_area` 等既有字段及命令 area 信号 | 整数与等价点分写法统一比较；显示值保留原写法，area=0 不当成缺失 |
| 接口 | 已有接口字段、allowed_interfaces、命令/原入口明确接口信号、适配器上下文及动作 arguments.interface | 识别 GigabitEthernet、Ethernet、Eth-Trunk、Vlanif、Wlan-Radio、Management 家族；保留原接口/管理口保护 |

supported CLI 优先使用适配器给出的实际 patch，不把命令中的旧操作数当成结果值；`undo` 清理错误配置时据 patch 结果比对，避免误拦移除错误值。

**不声称 IPv6、任意自然语言、任意 CLI、AS/BGP 真机配置已覆盖。** AS/BGP 不属于原 fixture 支持的执行命令：已给 AS 被改写时能返回局部偏离；忠实 AS 命令仍在原“不支持 CLI fixture”能力边界被拒绝。本轮没有修改工具能力来凑 AS 成功写证据。部分 `ip address` 用例也属于未支持命令的信号比对；忠实 IP/前缀的实际写证据使用原来就支持的 DHCP DNS、网关和 network 命令。

## 4. 偏离清单、审计与界面

每条 `deviations` 包含：

- `parameter`、`kind`：具体参数与类别。
- `given_value`、`planned_value`：给定值、计划值。
- `source`、`source_parameter`：给定来源及字段。
- `step_index`、`action.tool / action.arguments`：所属步骤与原动作。

任务 `specification_blocks` 记录审计 ID、task ID、task version、batch ID、时间、origin、planning/execution 阶段、原动作及完整偏离清单；`execution_state=not_sent`。写入前沿用既有秘密脱敏，通过原检查点落盘；全量/当前任务查询与已有任务导出可查。

界面只有一个新增的历史记录区，不新增重规划或批准按钮。每次拦截为一个 article，每个参数为一个文本行组，显示步骤、版本、审计 ID、动作、参数、给定值、计划值及来源，说明命令未发送。全部用 `textContent` 显示，不执行动作元数据里的 HTML。

UI 定向验证实际展示 IP、前缀、AS、area、接口五类偏离；接口行有 DOM/API 一致性断言，未另拍独立接口截图。截图包含桌面/390px 偏离清单、忠实步骤提案、独立写批准与原拒绝/执行按钮。长原生批准对话框按原样滚动，不把每张首屏截图说成覆盖对话框全部内容。

## 5. 定向专项与零设备写证据

39 个单元测试、10 个 HTTP 测试均通过。覆盖：

- 改写给定 gateway/DNS IP、IPv4 前缀、router ID、AS、整数/点分 area、接口参数，偏离清单值和来源准确。
- 原入口的参数不被模型重写 goal/requirements 替代；DNS 与网关地址不可互换授权。
- 本步/后续步骤按各自成功判据定位；有冲突或歧义走原澄清/低置信口径。
- 拦截计划预标注后计划不被安装；客户端可以自行提交忠实计划，继续原步骤批准、独立写批准。
- 原批准发送前复核再次发现偏离时，动作未发送，不生成一份已接受的 decision audit。
- 忠实 IP、前缀按原人工批准实际执行；只读回读不受规格护栏影响，原接口保护仍在。
- 没给定参数不误判偏离；未支持的忠实 AS/IP 命令仍在原能力边界拒绝。
- 掩码前缀长度、route destination/next-hop 角色、undo 清理、不规则接口声明过滤、非规格字段不压掉真实 IP 信号。
- 任务 full/current 查询及检查点中的审计记录一致。

零写依据是实际 MockEnspAdapter.execute 及 HTTP `device-calls.jsonl`，不是模型自报。定向拦截各用例均断言 **0 次新增设备写**。专项 HTTP 共记录 **2 次**有意执行的忠实、人工批准后的写；新增 UI 中最终另有 **1 次**忠实写。不能把整个测试集的有意忠实写误报成“全程零写”。

## 6. 真模型轨迹与失败原件

所有真实模型请求只用 **gpt-6.1-sol**，经唯一网关别名所对应的 `api-keys/codex[0]` AgentRouter 旧路由；没有使用 `-nk` 或星驰。配置只在进程内读取，临时 runtime-config 为 0600，结束后恢复原始 53 字节空配置；产品与网关配置未修改。其他已配置密钥仅用于安全匹配，未作模型调用。

路线信息（纯文本）：

```text
http://127.0.0.1:8317/v1
https://agentrouter.org/v1
```

网关配置 SHA-256：`28fa3971b2d788a942c59d9b0899e5be3b41b06e63d0c723acfcaecb16ee8ecb`。

### 完整通过的任务

- 证据：`.state/round7-spec-real-1795229919153944098/`。
- 任务：`task-1795229962899406794`，官方 smolagents 引擎；原入口明确给定 AP1 的 `GigabitEthernet0/0/1` 业务口。
- 智能体自主能力评估、建任务、读执行前状态、提交单条 SSID 计划与决策点；客户端没有预建任务或代标注。
- 原生浏览器分别点击 **1 次步骤提案批准、1 次独立写批准**；前者设备写 0 次，后者只执行 **1 次** `ssid Lab-WPA2-Enterprise`。
- 智能体写后独立回读、填写步骤五要素并调用 finish_task；实际 task.status=completed、completion_verification.verified=true、证据缺口 **0**。
- 实际模型网络请求 **13/13 HTTP 200**，包含验收期间由真实页面触发的请求，不扣掉启动自检来美化数字；无 HTTP 重试。原始请求/响应及状态保存在 `wire/`。
- 完整验收 **16/16**、原生 UI **18/18**、实景截图 **4 张**。最终任务结论是模拟闭环，不宣称认证业务或 eNSP 设备成功。
- 轨迹中实际规格偏离 **0 次**，所以 **没有“真实偏离→重规划成功”加分证据**，不编造此过程。

### 首条未完成的 DHCP 尝试：保留，不计通过

- 证据：`.state/round7-spec-real-1795227478865592824/`；任务 `task-1795227507359179530`。
- 模型实际请求 **13/13 HTTP 200**；原生批准 UI **18/18**、实际截图 **4 张**。
- 严格按给定前缀完成 **1 次**受限 network 命令并独立回读，单步判据通过；但原 finish_task 要求完整 DHCP 模板业务证据，仍缺 **18 项**。
- 这是验收任务选型与已有收官口径不相容；模型停止，task.status=stopped，**不算完整任务**，未追加越界写。
- 未修改这个范围外的完成门禁。另开新任务采用已支持、可按原门禁收官的给定业务口 SSID 目标，才得到上面的完整通过轨迹；不是隐式网络重试。

两条本轮模型尝试实际合计 **26/26 请求 HTTP 200**；完整任务只有 **1 条**。两条各自的 HTTP、任务状态、设备写和 screenshot 原件均保留，续跑没有再调用模型。

## 7. 快速兼容与产品边界

四组按第六轮原口径、原驱动运行：

- 121 = 原专项 88 + edges 17 + CLI 接口 12 + final-state 4，全部通过。
- current view 16/16。
- diagnostic batch 15/15。
- compatibility 49/49 = 原工具兼容 21 + 第四轮 28；当前工具定义 32 个。
- **没有运行 1136 例全量回归。**

与开工前 `intent-api-backup-20261121-r6conf` 逐字节及 AST 比较：28 个产品文件中仅 `server.py`、`intent_guard.py`、`index.html` 修改。场景模板及 17 个 fixture 全部不变，lab_backend、agent_core 等其余 25 个产品文件不变。

server 仅 5 个原函数有护栏接线/结果透传变更，新增 1 个规格护栏函数；其余 94 个顶层函数 AST 不变。intent_guard 新增 1 个提取函数，3 个原顶层函数不变。`TOOL_DEFS`、`_checkpoint`、`_approval_assessment` AST 不变；原批准对话框 HTML 与 `renderApproval` 源码不变。

未提交、未推送、未开 PR；未安装软件、未改实例/服务器配置、未删除数据或证据。所有验收服务均为本轮隔离临时进程，驱动完成后停止。

## 8. 失败、自查与修复记录

1. **窄屏新增清单真实失败**：初次和诊断复跑均停于 7/8；卡片宽 304px，scrollWidth 为 343px，长 JSON 动作文本没有可用断行。只给新增区加一条 `overflow-wrap:anywhere`；最终 390px 文档宽 390、卡片 client/scroll 均 304、溢出元素 0。最终新 UI 26/26、原 UI 22/22 通过，批准文案/语义未改。失败原件保留于 `.state/round7-spec-ui-1795226814598/`、`.state/round7-spec-ui-1795226866146/`。
2. **代码自查补覆盖**：修正 supplied patch 的类别覆盖记录、ip address 掩码前缀长度、接口值过滤、双向角色别名匹配、requirements/成功判据冲突澄清，并增加定向用例。此前专项运行没有测试失败；不把自查发现冒充失败测试。最终 39+10 全过。
3. **边界脚本误报**：第一次截取 renderApproval 至 decideApproval 的整段，误含中间 renderTaskState 的新增清单逻辑；改为只截实际函数后边界通过。没有据此修改产品批准渲染器。失败差异材料留在 `.state/round7-spec-scope-1795227931940651647/`，正确结果为本报告引用的 scope 原件。
4. **真模型任务选型失败**：DHCP 单网段任务在原完整业务收官门禁停止，详见上一节。保留真实状态、13/13 请求与 4 张图，不包装成已完成；不修范围外门禁。
5. **已知间歇检查点竞争**：简报明确不在本块范围；没有改检查点逻辑，也没有声称消除此问题。
6. **准备命令问题**：最初项目技能查找遇到 shell 未匹配 glob，改用 bash 容忍不存在的技能文件后完成查找；属于准备工具问题，未改变产品或安装软件。
7. **新增文件收口首次被外部配置校验阻断**：网关配置在原扫描结束后于 11:20:16（+08:00）改变，当前哈希 `310399e47de823c5b7cd5ae6fbfda652d8af08e1ea1061fdf8dd7c0c88cf0bdb` 不再等于真模型运行时哈希，增量驱动在扫描开始前报 AssertionError。已找到并校验 `/home/hatch/workspace/cliproxyapi/config.yaml.bak-20261121-fuli`，字节哈希与原运行完全一致；原网关 access key、AgentRouter 旧路由配置和全部原密钥仍保留，仅其他扫描路由多 1 个密钥。只修改本块新增的安全收口脚本：全量模式仍要求原配置；增量同时读取已验原备份及当前配置的真实密钥作匹配，明确记录快照边界。未改网关、未重跑已过全扫或任何功能/模型门禁，也未使用新增路由调用模型。

## 9. 全树密钥、配置与交付收口

已有全树扫描快照：2026-11-21 11:07:03 至 11:09:12（+08:00），耗时 **129.471 秒**。

- 普通文件 **79,200** 个，累计 **8,322,318,063 字节**，包含 `.state`、冻结源码/证据、树内旧材料、报告、`.venv`；**4 个符号链接不跟随**，不把外部链接目标算入全树普通文件扫描。
- 实际配置密钥分组：gateway access、AgentRouter 旧路由、其他配置路由；UTF-8/UTF-16-LE 分块匹配，**全部 0 命中**，读取错误 **0**。
- 实际密钥只留进程内，不写报告、对话或模型 body。扫描不是仅查示例 sk- 文本，也没有为扫描调用其他模型。
- `llm_config.json` 原始 **53 字节**，SHA-256：`80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。
- **107 份** runtime-config 为相同原始空字节、权限 **0600**。
- 原扫描清单哈希及全部门禁源码哈希在续跑重新核对，均有效；没有重跑全树字节扫描或已过功能门禁。

### 新增文件增量收口：通过

证据：`.state/round7-spec-security-close-1795232494505049641/summary.json`、`tree-inventory.json`。

| 项目 | 实际结果 |
|---|---|
| 重新扫描新增/改变文件 | 7 个、18,618,301 字节，24.992 秒 |
| 密钥匹配结果 | gateway access 0、AgentRouter 旧路由 0、其他配置路由 0 |
| 读取错误/消失文件 | 0/0 |
| 沿用原已扫描字节的未变文件 | 79,199 个 |
| 合并快照 | 79,206 个普通文件、8,340,928,193 字节 |
| 空 runtime-config 复核 | 107/107，原始空配置、0600 |
| 新模型请求/重跑产品门禁 | 0/0 |

7 个文件包含本报告当时的草稿、原全扫摘要与清单、真模型个人看图记录、续跑提示/日志，以及本块安全脚本的实际修正。增量清单和原全扫清单的哈希均已核验；快照不含扫描结束后才生成的自身摘要/清单，故最终报告字节和这些新增产物另做终验，而不是宣称扫描了尚未生成的文件。

增量摘要 SHA-256：`42a9677d8c94de0b8a245bbfd245016782b1c48bbcd87a63b1a38b2f984cb145`。

原全扫覆盖运行时的原密钥快照；新增/改变文件按**已验原配置与当前配置的密钥并集**匹配，当前各组实际密钥数为 1/1/6。外部在原全扫后新增的第六个其他路由密钥只用于新增文件扫描，**不宣称拿它重新扫描了未变的 8GB 历史字节**。旧网关 access 和原 AgentRouter 旧路由配置与原备份一致；没有调用新增路由或改外部配置。这不是第二次全树字节扫描。

### 最终报告字节与交付复核

记录：`.state/round7-spec-delivery-1795232494505049641/verification.json`。

终验只读原证据及当前文件，核对原全扫/增量清单哈希、最终源码哈希、53 字节配置、证据路径和新增/改变文件。报告最终字节（含下方完成标记）先按实际密钥作匹配，终验记录保存其候选哈希；写入标记后要求落盘报告哈希完全相同。生成的终验 JSON 在写入前也按相同实际密钥检查，扫描文件/字节实数及各组零命中见记录；不修改已过门禁原件，不重跑测试或模型。

最终报告完成标记在以上校验通过后写入。

执行前规格护栏完成
