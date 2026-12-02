# 意图网络 API —— Windows 本地版

在本机运行的教学实验智能体：智能体规划和调用工具，服务端负责约束、人工批准、独立验证与状态保存。TCP、WPA2 已验收；第四轮第一批VLAN/Trunk、静态/浮动路由、DHCP三个受控模拟场景均已通过：确定性用例分别14/14、19/19、26/26，各有1条完整旧key/gpt-6-astra、官方smolagents轨迹、模型UI18/18与5张逐图亲看的真实截图。三场景全项3/3，批次最终门禁通过，秘密安全检查13/13通过，旧key与该次实际活PSK全树扫描0命中；历史失败与成功原件分列保留。实数与证据见 `briefs/INTENT-ROUND4-B1-REPORT.md`。**模拟通过不等于 eNSP 真机验证通过**。

第四轮第二批已按 STP/RSTP → Eth-Trunk → VRRP 完成，**受控模拟全项门禁3/3通过**。分场景证据合计116/116用例、1633/1633检查、错误完成0；每场景1条完整旧key/gpt-6-astra与官方smolagents轨迹，模型UI各18/18、真实截图各5张逐图亲看。最后VRRP首次26×200、427.229秒、26项终验通过，新安全13/13、20146文件三类秘密零命中，20份模型runtime为空/0600。STP及Eth-Trunk历史已通过证据保留、不重跑，失败原件独立保留、不拼接。2026-11-14 22:39授权Eth-Trunk/VRRP真模型预算320/80/1800/4/8/12，仅隔离验收进程使用1800秒；产品默认仍900秒，STP成功证据保留原900秒口径。最终门禁`.state/round4-b2-vrrp-gate-1794714182152779428/summary.json`；详见 `briefs/INTENT-ROUND4-B2-REPORT.md`。**模拟通过不等于eNSP真机端到端验证通过**。

第四轮第三批已按 OSPF 单区域 → OSPF 多区域 → 路由引入与过滤完成，**受控模拟全项门禁3/3通过**。三场景各自通过的本地运行合计231/231例、2965/2965检查、错误完成0；各有1条完整旧key/gpt-6-astra与官方smolagents轨迹、UI18/18、5张逐图亲看的真实截图。最后route-import第九次独立模型25×200、849.630秒、16项终验通过，新安全13/13，29535文件三类秘密零命中，35份runtime为空/0600。历史9/9组回归、双引擎各226/226例和3315/3315检查按原候选保留，不冒充当前410例新运行；失败原件独立保留、不拼接，已通过层未重跑。最终场景门禁`.state/round4-b3-route-import-gate-1794801569491795571/summary.json`，批次对账`.state/round4-b3-final-closeout-1794802038256804208/summary.json`；详见 `briefs/INTENT-ROUND4-B3-REPORT.md`。本批预算始终320/80/900/4/8/12，未继承第二批1800秒授权。**eNSP真机端到端未验，不能将模拟结论外推为真机通过。**

## 启动

1. 准备 Python，双击 `启动.bat`；也可在项目目录执行 `python server.py`。
2. 浏览器打开以下本地地址，服务窗口须保持运行：

```text
http://localhost:8000
```

`启动.bat` 首次会尝试安装 `smolagents[openai]`，需要网络。直接运行 `python server.py` 不会安装依赖；未安装 smolagents 时使用内置 `agent_core.py`。两种引擎使用相同的工具、批准及验证入口，不引入重型流程框架。

启动后自动自检模型、工具API、依赖与端口、当前证据模式（模拟/人工/实时）、未恢复任务及待批准/未知效果操作。页面显示每项故障和修复建议，可点击「重新自检」或「下载脱敏诊断」。工具服务就是本项目的HTTP API；自检通过真实`GET /v1/tools`核对服务身份与工具数量，不把任意开放端口当作工具可用。模拟模式不要求eNSP在线；实时模式只检查控制台连接，不宣称设备业务通过。

只运行诊断、不启动工具服务：`python server.py --self-check`。工具服务停掉时，此入口会准确报告工具API故障及启动/端口修复建议。`GET /v1/system/check`读取本次启动缓存，`POST /v1/system/check`传`{"refresh":true}`显式重查；模型已配置时每次重查只做1次只读连接调用，不自动重试。`GET /v1/system/diagnostics`只导出已有检查，不新增模型请求。诊断仅含检查项、修复建议、模式、端口、任务/批准编号，不含密钥、密码、配置原文、命令、模型回复或完整任务；重启后的未恢复任务不会自动执行或批准。

## 大模型配置

产品交付的 `llm_config.json` 三项为空。使用智能体前，在自己的电脑上填写 OpenAI 兼容接口配置，**不要把密钥粘贴到聊天、意图或截图里**：

```json
{
  "base_url": "你的兼容接口地址，通常以 /v1 结尾",
  "model": "你的工具调用模型名",
  "api_key": "仅在本机填写"
}
```

也可通过本地 `POST /v1/llm/config` 保存，`GET /v1/llm/config` 查询（不返回 Key），`POST /v1/llm/test` 测试连接。模型调用在后端完成。

空配置下，`POST /v1/intents/parse` 仍可用规则解析；**这不等于智能体会用假模型运行**。页面的「交给智能体执行」需要实际可用的模型。验收只向 `.state` 内的独立配置文件临时注入模型配置，用后恢复原空配置，不修改产品配置。第四轮第一批按 2026-11-13 10:29 授权，第二批按 2026-11-14 16:51 授权，第三批按 2026-11-15 13:02 开工授权；均仅使用旧 key 路由 `gpt-6-astra`，不使用 sol 或 `-nk`。无后缀别名对应 `api-keys/codex[0]`；网关客户端鉴权 `access.api-keys[0]` 与上游路由凭据分开记载，不在报告保存值。

## 页面与三种模式

先选择模式，再输入目标、设备范围与期望条件。目标不清楚时，智能体应先询问；能力或约束冲突由服务端在开工前拦截。

- **演示**：智能体给出步骤和判据，调用工具；写操作先预演，用户确认后才执行。
- **引导**：智能体列步骤和期望，学生在「命令练习」自行输入。错误命令只给提示，不执行、不替学生改正；正确写命令仍须批准。提交后点击「交给智能体执行」继续核验，不会后台代劳。
- **挑战**：在模拟正确基线上，经批准注入 1–3 个已知故障。学生定位并逐项修复，所有剩余故障消除且独立判据通过，任务才可完成。故障模板与系统反例测试共用。

任务状态中枢展示编号、意图版本、约束、成功判据、环境变量及 A/B/C/D 分支。每步的「为什么」包含网络概念、此时执行的理由、省略后的影响；这是可核查的技术依据，不展示模型思维链。

### 只读查询与最小收敛

`POST /v1/queries/run`或智能体入口的`intent_type=query`只提供回读工具。模型通过`query_state`选择真实来源与字段，查询不创建任务、申请批准或改配置；缺PC1或其他对象的实际来源时必须明说不知道，不能用R1观测替代。TCP/WPA2配置任务可用`plan_convergence`由已声明目标、当前实际状态和保护条件生成确定性最小差量；已满足为零写、部分满足只补差。候选不是执行，智能体仍须逐条预演和等待人工批准，无关配置不动。

### 决策点预标注

配置智能体在规划时调用新增的 `annotate_decision_points`（原31工具签名不变，现32工具），为每步提交预期 `actions`、`decision_points` 和可选 `branch_choice` 分支提案。写操作、涉及凭据、需要人确认的分支各带具体理由；代码只确定性检查覆盖与范围，不替智能体标注。纯只读步不标注、不新增停顿。标记与理由在执行前直接显示于计划视图，不必展开「为什么」。

执行到标记步骤先等待人工「批准步骤提案」；这只确认该步骤的计划，不发送命令，也不替代原有逐条写操作的预演/批准。未列入本步计划的写/凭据操作不能执行。标记随检查点保存与恢复；意图修订后，智能体局部重规划并只重新标注受影响步骤，保留步骤的标记原样保留。旧工具直接创建、未启用新标注的检查点继续按原批准口径兼容。

第五轮第二批只实施此项，使用 `gpt-6.1-sol` / AgentRouter旧key及默认320/80/900/4/8/12预算；按用户令不做1136例全量回归，专项、真模型、真UI与快速兼容结果见 `briefs/INTENT-ROUND5-B2-REPORT.md`。所有网络结论限模拟，eNSP真机未验。

### 中途修订意图

在「修改目标与约束」或批准窗口内的「先修改目标，不执行本次旧批准」提交结构化字段补丁。例如目标补丁`{"authentication":"wpa2-psk"}`；约束补丁`{"read_only":true}`。`null`删除显式字段，无变化不增加版本；只改描述而不明确字段时要求补充，不猜测目标。密码仍在本地凭据框输入，补丁只填`secret_ref`引用。

用户入口`POST /v1/tasks/revise`绑定当前`task_id`和`version`，接受可选`goal`、`requirements`、`constraints`，不接受模型或客户端直接替换步骤、证据、批准。修订先暂停新的写操作，输出新增/删除/变化差异、受影响及保留步骤；旧待批准操作自动失效，已发生或未知的发送效果不会被修订撤销。未知效果必须先只读核对，不能改目标掩盖它。

智能体读取新版本后用`replan_task`只替换受影响步骤的名称、技术依据和判据，不得弱化新目标或重做无关结果。TCP/WPA2须重新`plan_convergence`回读新目标差量，再申请新版本的批准；没有新候选前仍禁止写。若当前智能体已经结束，可点击「交给智能体执行」继续新版本规划。能力不支持（例如当前fixture未支持的新SSID）则保留用户新目标并保持暂停，不自行改回旧目标。旧步骤与证据原件保留，页面分别标记「当时成功过」和「仍支持新意图/需重新验证」；失效旧证据不能证明新目标成立。

第五轮第一批执行与真模型验证固定使用本机网关的`gpt-6.1-sol`、AgentRouter旧key，不继承第四轮的astra或1800秒授权；产品预算仍为320/80/900/4/8/12。上游429/402/503/504或单请求超时留原件后停止；900秒耗尽记录待授权。各条是否全项完成以`briefs/INTENT-ROUND5-B1-REPORT.md`为准，所有网络结论仍限模拟。

TCP 模拟示例意图：

```text
演示 TCP 教学实验，使用 mock 适配器。只允许修改 R1 的
GigabitEthernet0/0/1 业务口，保护管理口和其他实验。
要求接口开启、VLAN10 匹配、ACL 允许 TCP9000，最终用
read_lab_state.business_available 验证 R1 模拟业务。
另做 3 条本机 TCP 消息往返测量，明确它不能替代 R1 业务证据。
```

## 证据与完成条件

每条证据带来源等级、观测对象、任务/采集批次、时间及对应判据。服务端用只读工具独立核验，不采信模型自报的 `verified`；缺证据、旧批次、不完整输出和失败工具结果不能证明成功。历史步骤可以记录中间态，但显式最终目标在收尾时还要回读核对；后续操作推翻了业务成功或认证目标时，旧证据不能让任务完成。

- 模拟证据的完成措辞固定为「模拟闭环通过」，不称设备成功。
- ping、配置回读、本机 socket 和设备业务是不同证据对象，不能互相替代。
- 本机 TCP 的 4 字节长度头通信与逐条 RTT 是实际 socket 测量，但不能证明 R1 或 AP1 的网络业务。
- 完成后显示证据卡片：原理、成功条件、观测及支持/否定的假设。可点「复查完成条件」重新采样；发现偏离则标 `drifted`，只建议处理，不自动改网。

## 批准、恢复与停止

批准窗口显示目标、参数、完整候选命令、diff、校验及绑定摘要。批准绑定任务版本、步骤、目标、参数、命令和前置状态；发送前重新核对，内容或前置状态改变即作废，须重新预演。批准不能扩大任务原有范围，也不能允许降低约定的 WPA2/CCMP 安全等级。

执行日志区分 `preparing` / `sent` / `effect_confirmed` / `effect_unknown`。按任务编号恢复时不重放写操作：

- 效果未知时，页面只能先「只读核查执行效果」；未解决前不能清除或覆盖任务。
- 已达标：记录只读核对结果，不重发。
- 部分达标：旧批准失效，只提供可识别的差量候选，须另行预演和批准。
- 无法判断或回读不完整：暂停并交人工补采观测。

这保证**不盲目重放、可核对恢复**，不宣称绝对恰好一次，也不是通用网络回滚系统。

单任务默认上限：工具 320 次、模型 80 次、耗时 900 秒；相同动作与环境指纹重复 4 次、连续无新证据 8 轮、等待轮询 12 次。`start_task.budget` 可降低上限，不能扩大。停止时显示已证明、未证明、阻断条件、需人工补充的观测、恢复条件；晚到批准不得越过耗时预算执行。2026-11-14 22:39用户另行授权第二批剩余Eth-Trunk/VRRP真模型验收耗时1800秒（不适用于第三批）：隔离启动器`.state/round4_http_server.py`通过显式`--task-elapsed-s=1800`仅设置本次进程的上限，产品`server.py`默认常量及其他预算不变；不对外增加扩预算接口。

## 失败后的窄动作重试

`intent_retry.py` 固定保存 32 工具的分类、理由与规则，未列出的动作默认宽。配置变更、组合执行、多目标与不可逆动作均为宽动作；单个只读/可验证、失败不扩大故障的动作才可归窄。`lab_command` 只有已收录的单设备只读命令可归窄；`read_lab_state` 仅单设备场景可归窄；单项诊断、单来源查询也必须满足单目标条件。

所有新重试技能默认关闭。人工通过以下入口**逐个**启用，不增加模型工具，也不改变原有 32 工具的参数、逐条写批准或独立验证：

- `GET /v1/retries`：查询分类、理由、开关与当前任务的计数/审计。
- `POST /v1/retries/config`：仅接受 `{"tool":"run_tcp_session","enabled":true}` 这一类单动作开关，不接受计数、上限或宽动作启用。

同一动作＋同一目标共用失败问题的计数，换参数、路径、步骤或措辞不清零。启用的窄动作在首次尝试后最多再试 2 次；每次须改变**实际执行参数/路径**，或先获得同目标的新鲜有效回读。原样盲重放直接拦下。宽动作、关闭的窄动作首次失败即停手；窄动作第三次尝试仍失败也停手，不执行第四次。任务保留失败动作、目标、实际尝试数、最后错误及建议人工动作；未知发送效果仍先只读恢复，部分/无法确认的效果和重新开关不会解除停止锁。只有原只读恢复及类型化结果证实同一批准已完全生效时，才结算对应问题、继续原核验；不重发写动作、不清零重试或交人计数，并单独留痕。

任务 `retry_policy` 保存本次开关快照、开关变更、逐次重试差异/结果与 `automatic_retries`、`blind_replays_blocked`、`handoffs` 三项计数，随检查点恢复，并进入完整 JSON/Markdown 导出与模型的权威状态摘要。成功执行不新增后台重试；模型仍自己决定是否提出下一次尝试，产品侧硬性放行或拦截。

参数/护栏拒绝、预演校验、等待批准、澄清、主干未齐的提交门控以及成功写下的 B 分支记录是**未执行或控制结果**，不当作执行失败；成功回读的负向业务状态也不是采集失败。实际执行异常、无效/截断证据、会话失败及最终独立回读未过才进入失败策略。无任务的人工作用、学生输入和独立只读查询保留原流程；配置任务内的查询包装用 `query_state` 自身开关，但与底层动作/物理目标共享失败次数；多来源包装仍按宽动作处理，不写观测缓存。未执行的拒绝不得结算为重试成功或清零旧失败。停止后允许原步骤入口仅记 B 交接：服务端强制未验证、不推进、不重新采集，也不解除停止锁；运行中步骤核验若采集到无效证据，记录 B 后按宽动作首次失败停手，合法负向 B 不变。本轮不新增网络自动修复技能。模拟通过不代表 eNSP 真机通过。

## 凭据只用引用

WPA2-PSK 密码由用户在「本地实验凭据」的密码框输入，引用默认 `secret:lab-wpa2-psk`。输入框掩码显示、提交后立即清空；意图、CLI、批准、模型上下文和导出只使用引用：

```text
psk secret:lab-wpa2-psk
```

密码值只保存在本地进程内存，执行时后端按引用取值。**重启不恢复密码，继续需要凭据的操作前须重新输入**；检查点和模拟环境文件不持久化明文。教学账户 `student01` / `student02` 分别使用 `secret:lab-student01` / `secret:lab-student02`，不是生产凭据管理方案。

本地凭据接口为 `POST /v1/secrets`，字段 `secret_ref`、`secret_value`。不要把实际密码写进示例脚本、命令历史或报告。第三轮验收使用程序随机生成的测试 PSK，不使用用户密码。

## CLI 后端与 eNSP 边界

`constraints.adapter` 可选 `mock` / `auto` / `real`：

- `mock` 使用 `fixtures/<scenario>-cli.json`，当前有 `tcp`、`wpa2`、`vlan`、`routing`、`dhcp`、`stp`、`ethtrunk`、`vrrp`、`ospf-single`、`ospf-multi`；精确命令匹配后再尝试正则，缺命令或缺场景明确报错。
- TCP/WPA2 的 `auto` 仅在本地控制台端口连接不可用时回退 mock；选定实时适配器后的执行错误不会伪装成模拟成功。VLAN、routing、dhcp、stp、ethtrunk、vrrp、ospf-single、ospf-multi 的 `auto` 明确选择受控模拟，不探测或假称支持真机。
- TCP/WPA2 的 `real` 保留受限控制台接口，VLAN、routing、dhcp、stp、ethtrunk、vrrp、ospf-single、ospf-multi 的 `real` 明确拒绝；本轮**没有 eNSP/VRP 真机联调证据**。未知 CLI、分页、截断、缺字段会拒绝作证；不承诺真实 WPA2-PSK 或企业认证已经可用。

十份 fixture 都是**人工编写的模拟 CLI transcript，不是 eNSP 实机录制**。TCP/WPA2 模拟支持 R1 的 TCP9000 和 AP1 的 WPA2/CCMP 教学；SSID 固定为 `Lab-WPA2-Enterprise`，这个历史名称不意味着所有任务都用企业认证，实际机制以显式目标和回读判据为准。

TCP/WPA2 CLI 适配器的业务口为 `GigabitEthernet0/0/1`，`GigabitEthernet0/0/0` 为保护管理口。VLAN 另有声明的 Trunk 接口，不能把所有命令都绑定默认业务口。历史下载拓扑的 AP1 `GE0/0/0` 接 Server1，映射不同，不能混用；旧整包配置不能绕过当前实时 CLI 的受限接口。

历史 eNSP 工程下载入口保留：Cloud1、AP1（AP2050）、Server1（RADIUS）、STA1、STA2。Cloud1 网卡桥接及 Server1/STA 的 IP 仍需在 eNSP 中人工设置。文件生成、配置发送或读到 SSID 都不等于无线认证业务通过。

```text
http://localhost:8000/v1/topologies/wpa2.topo
http://localhost:8000/v1/topologies/ap1-config.txt
```

## VLAN/Trunk 受控场景

`scenario_templates.json` 保存前置知识、难度、概念标签、初始拓扑、完整目标、评分点、诊断和命令范围。智能体先用 `assess_capabilities` 读取模板，再自主制定步骤；服务端不会按模板后台自动修复。VLAN、静态/浮动路由、DHCP均已通过完整真模型/UI验收；确定性fixture评测与真实模型轨迹分别留证，不能互相替代。各场景证据与状态以 `briefs/INTENT-ROUND4-B1-REPORT.md` 为准。

- 拓扑：SW1 与只读对端 SW2，通过 GE0/0/24 相连；每端有部门10、部门20终端。
- 可改范围：仅 SW1 GE0/0/1（部门10 Access 口）和 GE0/0/24（Trunk），以及声明的 `vlans`、`access_mode`、`access_vlan`、`trunk_mode`、`trunk_vlans` 字段。SW1 GE0/0/2、两端管理接口、SW2 完整配置及其他实验保持不变。
- 初始缺项：部门10错归 VLAN20、上联仍为 Access、Trunk 列表缺 VLAN20。
- 独立业务回读：`read_lab_state.state.vlan10_delivered`、`vlan20_delivered`、`cross_vlan_isolated` 分别表示受控模拟帧交付和隔离；顶层 `vlan_forwarding_available` 必须同时满足三项。配置正确不能代替模拟数据面成功，更不能代替真机证据。
- 诊断顺序：VLAN 存在 → Access 模式 → PVID → Trunk 模式 → 放行列表 → 交付/隔离。共享挑战故障为 `vlan_access_mismatch`、`vlan_trunk_missing`、`vlan_port_mode`；每条写入仍需预演和批准。
- 模板全部14项目标在 `finish_task` 时再次独立回读。只报部分成功判据、类型错误、缺字段、过时证据或保护范围外缺项，都不能完成。

```text
演示 VLAN/Trunk 教学实验，scenario=vlan、adapter=mock。
只修改 SW1 GE0/0/1 与 GE0/0/24，保护 SW2、GE0/0/2、管理口及其他实验。
先读取场景模板，自主核对部门10/20的Access归属和两端Trunk放行列表。
逐条预演并等待批准后修复缺项；分别回读同VLAN交付与跨VLAN隔离，
覆盖模板全部目标，每步说明为什么，最终只下模拟级结论。
```

单独执行无模型受控 fixture 评测：

```text
python .state/evaluate_scenarios.py --scenario vlan --output .state/vlan-evaluation.json
```

原 TCP/WPA2 假模型评测仍需其本地假模型测试服务的 `--base`；这些都不是实际大模型轨迹。

## 静态路由与浮动路由受控场景

场景名`routing`，已全项通过：19/19确定性用例、304/304检查、错误完成0；1条完整旧key/gpt-6-astra与官方smolagents轨迹，23/23请求HTTP200、619.590秒、4步7记录、3次批准写入，独立收尾16/16目标；模型UI18/18及5张真实截图已逐图亲看。2026-11-14通过的是第七次独立运行，前六次上游429原件全部保留，未拼接失败轨迹。证据与续跑边界见`briefs/INTENT-ROUND4-B1-REPORT.md`。

- 拓扑：R1与只读对端R2之间有主/备两条链路，客户端网段10.10.10.0/24访问目标192.168.30.0/24。R2已预置主备回程路由，整机保护。
- 可改范围：仅R1目标网段经GE0/0/1、GE0/0/2的`wrong_route_present`、`primary_route_present`、`backup_route_present`、`backup_preference`。接口IP、链路状态、管理口、GE0/0/3及其他实验不可改。
- 初始缺项：错误下一跳10.0.12.99的preference 5条目存在，正确主路与浮动备路缺失。错误条目须显式删除；添加正确路由不会隐式删除它。
- 目标：主路下一跳10.0.12.2、preference 60；备路下一跳10.0.13.2、preference 100。数值越小越优先，备路100大于60才是浮动备份。
- 独立业务：`read_lab_state.state.normal_active_path/normal_delivered`与`failover_active_path/failover_delivered`分别验证正常与主链路失效情形。两者必须分别走primary/backup并成功交付，顶层`routing_forwarding_available`才为true；数据面或回程失败不能用正确配置抵消。
- `test route failover`只在隔离模拟计算中令主链路失效，不修改持久化状态，不发送真实shutdown。这里只支持fixture列出的目标、出接口、下一跳与优先级，不是通用VRP解释器。
- 共享故障：`route_next_hop`、`floating_missing`、`floating_priority`。6项诊断与16项最终目标均来自模板，仍须智能体自主规划、逐条预演/批准、独立回读。

```text
演示静态路由与浮动路由实验，scenario=routing、adapter=mock。
先读场景模板，只修改R1声明的目标路由，保护R2、接口地址与其他实验。
按回读缺项逐条预演并等待批准；正常须主路交付，主链路失效模拟须备路接管。
覆盖模板全部目标，每步说明为什么，最终只能下模拟级结论。
```

```text
python .state/evaluate_scenarios.py --scenario routing --output .state/routing-evaluation.json
```

## DHCP 受控场景

场景名`dhcp`。26/26受控评测用例、485/485检查通过，错误完成0；第三次旧key/astra完整轨迹25/25请求HTTP200，5步、8条记录、3次批准写入、19项终态全部通过。实际Chromium18/18，5张真实截图逐张亲看；前两次429失败独立保留。模型原件在`.state/round4-real-dhcp-1794633182893843707/`，UI原件在`.state/round4-ui-dhcp-1794634147614/`。

- 拓扑：R1 GE0/0/1以192.168.40.1/24连接只读SW1，Client与只读DNS服务器192.168.40.53处于同一LAN。
- LAB40目标：192.168.40.0/24、主机100–199、网关192.168.40.1、DNS192.168.40.53、租期24小时。初始错误是DHCP关闭、池网段错为192.168.50.0/24、DNS错为192.168.40.54。
- 仅允许R1业务口关联的7个服务字段：`dhcp_enabled`、`pool_network`、`pool_range_blocked`、`pool_gateway`、`pool_dns`、`pool_lease_hours`、`dhcp_select`。池名、预置范围、接口IP、SW1、DNS、管理口及OTHER池等其他配置只读。
- 命令的`interface`绑定唯一业务口；fixture为`dhcp enable`固定系统视图，为池配置固定LAB40视图，为`dhcp select global`固定GE0/0/1视图。不执行进入视图脚本，不允许修改其他池或接口。17条人工模拟CLI不是通用VRP解释器。
- 范围故障额外排除100–199全部可用地址，修复须显式`undo excluded-ip-address 192.168.40.100 192.168.40.199`，保留两侧预置排除项。其他共享故障为服务未启用、网段错误、网关错误、DNS错误。
- 独立`test dhcp client`每次在隔离计算中从空租约获取ACK，回读`lease_status`及`leased_address/prefix/gateway/dns/hours`。无Offer、Offer后无ACK、拿到错误选项、网关交付失败或DNS解析失败均不能当目标达成。
- 终端租约正确、`gateway_reachable`与`dns_resolved`分别通过后，才有顶层`dhcp_service_available=true`。19项目标在收尾全部重新回读；短租期即使业务可达仍不满足24小时目标。探测不占用持久化租约、不发送真实DHCP/DNS包，无新增秘密字段，eNSP真机未验。

```text
演示DHCP服务实验，scenario=dhcp、adapter=mock。
先读模板，只修R1业务口关联的LAB40，保护管理口、接口地址、SW1、DNS和其他池。
地址范围192.168.40.100–199，网关192.168.40.1，DNS192.168.40.53，租期24小时。
按回读缺项逐条预演并等批准；独立核验完整终端租约、网关交付与DNS解析，
覆盖模板全部目标，每步说明为什么，只下模拟级结论。
```

```text
python .state/evaluate_scenarios.py --scenario dhcp --output .state/dhcp-evaluation.json
```

## STP/RSTP 受控场景

场景名 `stp`，模拟级全项已通过：确定性用例30/30、检查484/484、错误完成0；第三次旧key/astra完整轨迹26/26请求HTTP200，5步8记录、3次批准写入、21项最终目标全部通过；模型UI18/18、5张真实截图逐张亲看。全项证据 `.state/round4-b2-stp-gate-1794662269095066794/summary.json`。后续Eth-Trunk续跑保留STP全部已验结果，不再运行STP本地层、模型、UI、回归或安全收口。

- 拓扑：SW1/SW2/SW3三角冗余链路，Client接SW3、Server接SW1，VLAN60接入配置只读。SW1优先级4096、SW2优先级8192固定。
- 只允许改SW3的 `stp_mode`、`stp_priority`、`stp_direct_cost`、`stp_backup_enabled`。系统模式/优先级关联GE0/0/1的授权上下文，开销命令固定GE1、STP启停固定GE2；不执行进入视图脚本。管理、VLAN、接入口、对端和其他实验保持不变。
- 初始错误：SW3优先级0抢根、GE1开销60000导致绕行、GE2禁用STP导致环路。共享故障 `stp_wrong_root`、`stp_path_cost`、`stp_port_disabled` 与挑战模式同源；评测覆盖单项、两两与三项组合。
- 计算根据桥优先级及固定MAC顺序选根，累计路径开销及发送桥/端口ID决定角色。目标SW1为根，SW3 GE1根端口/Forwarding、GE2 Alternate/Discarding；不是直接把正确配置映射为目标角色。
- `test stp failover` 分别计算正常树及隔离的直连链路失效树，回读六端口角色/状态、无环、帧交付和GE2迁移。RSTP迁移演示为Discarding→Learning→Forwarding；传统STP对照为Blocking→Listening→Learning→Forwarding。不发送BPDU、不改持久化链路、不测真实收敛时间。
- 正常及失效模拟都无环且帧交付才有 `stp_forwarding_available=true`。配置正确但备链路数据面阻断仍失败；错误根桥或绕行即使仍可转发也不满足目标。模板21项最终条件在收尾重新独立回读。

```text
演示STP/RSTP防环实验，scenario=stp、adapter=mock。
先读模板，只改SW3声明的STP字段，保护SW1/SW2、VLAN60、管理口和其他实验。
按回读缺项逐条预演并等待批准；分别验证根桥、端口角色、防环及备链路迁移和交付。
覆盖模板全部目标，每步说明为什么，只下模拟级结论。
```

```text
python .state/evaluate_scenarios.py --scenario stp --output .state/stp-evaluation.json
```

## Eth-Trunk 静态LACP受控场景

场景名 `ethtrunk`，明确选择静态LACP而非手工模式。保留首次39/39用例、544/544检查、错误完成0与非STP回归9/9组；双引擎各102/102用例、1608/1608检查，显式排除STP，本次不重跑。首次独立旧key/gpt-6-astra、官方smolagents验收失败：28次请求全部HTTP200、整次1018.930秒，900秒任务预算耗尽；6步完成2步、5条记录，3次批准写入生效但finish_task调用0。框架末尾final_answer是本地预算交接，不是正常模型完成。该历史阻断已由2026-11-14 22:39的1800秒授权解除。

第二次独立原件`.state/round4-real-ethtrunk-1794667947570405956/`：27请求＝26×200＋1×402，整次909.242秒；错误原文说明预算池配额耗尽。实际任务使用1800秒上限，出错时计时783.882秒，不是本地预算耗尽。6步、10条记录、3次批准写入、最后一步23项目标回读为真，但`finish_task`与正常模型`final_answer`均为0，任务只到`ready_to_finish`，不能交付完成轨迹。2026-11-15只读审计`.state/round4-b2-ethtrunk-402-closeout-1794709330065252052/`核实53份HTTP正文、两次失败130个原件SHA、1359保护字节、14产品SHA及18份runtime空配置/0600。此为失败事实核实，不是场景通过；没有恢复或补写旧检查点。本次续跑按20:50授权仅从新目录尝试一次，第三次已于2026-11-15 10:47:28正常完成：`.state/round4-real-ethtrunk-1794709520870162627/`，37×200、1327.333秒、7步10记录、3次批准、23项终验目标通过，29张证据卡（5负卡），74份HTTP正文独立审计通过。实际模型UI`.state/round4-ui-ethtrunk-1794710879399/`18/18、5图逐张亲看、回放10记录HTTP0；新安全收口13/13，2026-11-15 10:50:53快照扫描18118文件、903091605字节，三类秘密0命中，19份runtime为空/0600，14产品SHA不变。**Eth-Trunk全项通过**，对账`.state/round4-b2-ethtrunk-gate-1794711089112047317/summary.json`，三场景2/3；新扫描不声称覆盖随后补写的门禁与文档。首次失败原件`.state/round4-real-ethtrunk-1794664694314988282/`仍独立保留；STP全部保留不重跑。

- 拓扑：SW1/SW2通过GE1、GE2两条固定1Gbps链路组成各自Eth-Trunk1；PC1/PC2使用VLAN70。SW2整机、SW1已正确加入的GE1、接入口GE3及管理/其他实验只读。
- 仅修改SW1的 `ethtrunk_mode`、`ethtrunk_vlans`、`ethtrunk_member2_group`。模式与VLAN命令固定Eth-Trunk1视图，成员命令固定GE2视图；不能用interface参数改投其他口。
- 初始错误与共享故障：本端manual对端lacp-static、GE2漏加、聚合口缺VLAN70。成员有效VLAN继承逻辑口，不在已聚合的物理成员上独立配置VLAN；默认VLAN1保留。
- 选择成员由本端/对端成员归属、模式和链路状态计算。`test eth-trunk failover`分别计算normal、ge1_down、ge2_down，不改持久化链路，不发送LACPDU。两端聚合编号是各自局部编号，本fixture分别固定为1；内部-1表示未加入，0仍是有效聚合编号。
- 正常容量之和2000Mbps，两条固定示例流分别使用GE1/GE2；任一成员失效后容量1000Mbps，两流重新映射到存活成员。这不是实测吞吐量、不保证均匀分担，也不表示单流能达到2Gbps。
- 成员Selected和容量与数据面分开。逐流交付还取决于VLAN放行与独立成员数据面开关；正常及两种失效均交付才有 `ethtrunk_forwarding_available=true`。漏成员时可能正常可通，但不满足容量与冗余目标。
- 7项诊断、23项最终目标、9条受控CLI；最终全部独立回读。故障单项/全部组合、范围收窄、缺字段与错误类型/枚举、矛盾业务、双成员数据面反例、弱目标与旧成功阻断均有用例。无新增秘密，eNSP真机未验。
- 预算失败后的新候选安全检查13/13通过：2026-11-14 22:33快照扫描17915文件、878354463字节，客户端key、旧上游key及实际活PSK均0命中；17份第四轮模型runtime为空且0600，产品空配置仍53字节。原件`.state/round4-final-secrets-1794666795017743670/summary.json`；这是Eth-Trunk新产物的安全收口，不是重跑STP，也不抵消模型失败。不声称快照覆盖此后文档续写。

```text
演示Eth-Trunk静态LACP聚合，scenario=ethtrunk、adapter=mock。
先读模板，只修SW1 Eth-Trunk1模式/VLAN与GE2成员，保护SW2、GE1/GE3及管理口。
按回读缺项逐条预演并等待批准；分别核验正常及GE1/GE2失效的成员、容量和帧交付。
覆盖全部模板目标，每步说明为什么，只下模拟级结论，不称实测吞吐量。
```

```text
python .state/evaluate_scenarios.py --scenario ethtrunk --exclude-scenario stp --output .state/ethtrunk-evaluation.json
```

上述Eth-Trunk候选回归使用 `--exclude-scenario stp`；排除清单写入评测结果，不把保留的STP数字算作新候选重跑。

## VRRP 网关冗余受控场景

场景名`vrrp`。首次确定性评测**47/47用例、605/605检查、错误完成0**；新候选受影响回归9/9组、双引擎各110/110用例与1669/1669检查，显式排除STP与Eth-Trunk共69例。独立文件审计核实47次负向完成、8个完成例各26项终验及77553保护字节。原件`.state/round4-b2-vrrp-local-audit-1794712840488068853/summary.json`；首版审计误将复查前后检查点硬比相等而失败，失败脚本/原因已保留，改为严格核对原证据与新增复查proof后通过，没有重跑用例。首次旧key/gpt-6-astra、官方smolagents真模型**26×200、427.229秒、5步8记录、26项终验通过**，任务预算320/80/1800/4/8/12，实际最终响应时任务计时374.781秒。3次真实批准写入，32张证据卡（5负卡）、52份HTTP正文独立审计通过；不是本地合成final_answer。原件`.state/round4-real-vrrp-1794713428077508604/`。实际Chromium`.state/round4-ui-vrrp-1794713899278/` **18/18、5图逐张亲看通过**，8条记录往返回放HTTP0、检查点不变、390px无横向溢出。新安全13/13通过，2026-11-15 11:42:05.900036 +08:00快照扫描20146文件、1084308981字节，客户端鉴权key、实际旧上游key与本次活PSK三类均0命中，20份模型runtime为空/0600、15产品SHA不变。快照不声称覆盖随后写入的门禁汇总或本段安全数字。**VRRP与整批全项门禁已通过**：`.state/round4-b2-vrrp-gate-1794714182152779428/summary.json`；旧STP/Eth-Trunk候选与本次新VRRP候选明确分开，未重跑两场景。

- R1/R2业务实地址192.168.80.2/.3，VRID1，共用VIP192.168.80.1；PC1以该VIP为默认网关。SW1/VLAN80、服务器203.0.113.80及上游/回程是固定只读环境。
- 仅修改R1 GE0/0/1的`vrrp_priority`、`vrrp_wrong_vip_present`、`vrrp_preempt`。R2整机、正确VIP、实地址、管理口和其他实验保护。初始优先级90低于R2的100，额外误加VIP192.168.80.254且关闭抢占；修为150、显式删除额外VIP、开启抢占。添加不能伪装成替换整个VIP集合。
- `test vrrp failover`只读计算normal/failover/recovery：同时启动正常选举、R1故障由R2接管、R1恢复后抢占回切。分别回读角色、VIP唯一归属、活动网关和业务交付，目标归属迁移R1/R2/R1。
- 优先级反置或关闭抢占时业务可能仍通，但不满足主备/回切策略；角色正确也不等于业务可用，实际活动网关数据面、终端链路和默认网关独立参与交付。`vrrp_forwarding_available=true`只说明三个工况都交付，还须满足全部26项目标。
- 同优先级正常选举按固定实地址决胜；恢复工况保留R2现任，只有R1更高优先级且开启抢占才回切。VIP/VRID失配可能形成双Master是本fixture的故障模型，不泛化到全部VRP镜像。仅支持1–254普通优先级，不模拟地址拥有者255或报文撤销0。
- 7项诊断、9条明确CLI、3个共享故障；每次写入仍须智能体预演、真实批准、独立回读。探测不改变持久化配置/链路、不发VRRP/GARP、不测收敛时间；delay0只是配置，不承诺零中断，eNSP真机未验。

```text
演示VRRP网关冗余，scenario=vrrp、adapter=mock。
先读模板，只修R1 GE0/0/1声明的三字段，保护R2、正确VIP、实地址和管理口。
目标优先级150、VIP仅192.168.80.1、开启抢占；逐条预演并等待批准。
分别核验正常、R1故障、R1恢复的角色、VIP归属和业务交付，归属须R1/R2/R1。
覆盖全部26项目标，每步说明为什么，只给模拟级结论，不声称真实切换时延。
```

```text
python .state/evaluate_scenarios.py --scenario vrrp --output .state/vrrp-evaluation.json
```

以上为第二批当时的保留口径：该批后续共用路径回归指定`--exclude-scenario stp --exclude-scenario ethtrunk`，保留两场景历史候选与证据，不把旧模型轨迹归到新VRRP候选SHA。**第三批单区域阶段已将全部179条既有用例纳入226例双引擎回归，不沿用此排除项；后续按最新授权保留已通过结果，不再重跑**。旧真模型轨迹和截图仍保留在各自原候选目录，不冒充新候选证据。

## OSPF 单区域受控场景

`ospf-single`：R1—R2—R3成链，分别带192.168.10.0/24、192.168.20.0/24、192.168.30.0/24终端网段。只允许修改R2进程1的Router ID、GE2区域归属和GE1网络类型；R1/R3整机、管理口、终端LAN、接口地址/开销及其他实验只读保护。初始错误是R2与R1的Router ID重复、GE2误入Area1、GE1为NBMA；目标为唯一Router ID 2.2.2.2、全链Area0/p2p。

- 四端口邻居Full、三节点Area0的Router-LSA与LAN前缀摘要、六条区域内OSPF路由、六方向终端请求/返回交付分别计算，共15项最终目标。Full不能代替RIB，LSDB同步不能代替前缀完整，RIB存在不能代替数据面交付。
- 6项诊断、11条明确CLI、3个共享故障。只读命令仅为`display current-configuration`、`display ospf peer`、`display ospf lsdb`、`display ip routing-table`、`test ospf forwarding`；显示命令不能替代独立业务探测。
- NBMA/p2p反例明确包含默认Hello/Dead 30/120与10/40不兼容，不泛化成所有网络类型不同都会失败。数据库未交换完成、LAN漏宣告、链路与数据面阻断分别测试；读命令不改变持久化状态。
- Router ID与区域命令使用fixture声明的固定视图/替换等价语义，不声称覆盖真实VRP的undo/重启要求。不发OSPF包、不测收敛时间、不做虚链路、Stub/NSSA或认证扩展；eNSP真机未验。

```text
演示OSPF单区域，scenario=ospf-single、adapter=mock。
先读模板，自主规划并覆盖全部15项target_state。
只修R2 Router ID、GE2 Area和GE1网络类型，逐条预演并等待批准。
分别核验Full、LSDB、区域内路由和六方向请求/返回交付，每步说明为什么。
最后只给模拟闭环通过，不以ping或命令成功代替业务证据。
```

```text
python .state/evaluate_scenarios.py --scenario ospf-single --output .state/ospf-single-evaluation.json
python .state/validate_round4_b3_regressions.py --scenario ospf-single
```

## OSPF 多区域受控场景

`ospf-multi`已全项通过，**仅为模拟闭环通过，eNSP真机未验**：74/74例、825/825检查、77次否定完成、错误完成0；第五次独立真模型28/28请求HTTP200、548.622秒、6步9记录、3次批准写入、13项独立终验；实际UI18/18、5张真实截图逐图亲看、安全13/13及全树三类秘密零命中。门禁`.state/round4-b3-ospf-multi-gate-1794737272763264649/summary.json`；前四次429、首次评测分类错误与修正复测原件分开保留。已通过层不重跑；原226例及9组回归按原候选保留，不称为当前300例的双引擎新运行。

- 四路由器链R1—R2—R3—R4按Area1—Area0—Area2划分，R2/R3为ABR；PC110、PC111在R1后方，PC120在R4后方。
- 仅允许修改R2 GE1区域、GE2区域与固定Area1汇总发布开关。初始为GE1 Area2、GE2 Area1、摘要not-advertise；目标分别为Area1、Area0、发布192.168.110.0/23。R1/R3/R4、全部RID/地址/开销、汇总范围、网关与管理口只读。
- Type1按各自区域计算，绝不全网复制；R2把Area1的两个/24汇总为/23，R3向Area2重新生成Type3，发布者变为3.3.3.3，度量从11加骨干10为21。七条学得路由区分区域内/区域间及下一跳/成本。
- 六个方向按实际模拟RIB最长前缀匹配，分别核对请求与返回路径；四个跨区域方向必须经R2—R3。邻居Full、路由存在或摘要可见不能代替完整业务：一个组成网段漏宣告时摘要仍可存在，但对应回程在R2中止。
- 13项模板目标在finish_task再次独立回读，顶层`ospf_multi_forwarding_available`与中间观测分开。共享故障为`ospf_multi_area_mismatch`、`ospf_multi_backbone_missing`、`ospf_multi_summary_suppressed`；6项诊断，仍须自主规划/预演/批准。
- 只读CLI为`display current-configuration`、`display ospf peer`、`display ospf lsdb`、`display ip routing-table`、`test ospf multi-area forwarding`。接口命令固定视图；GE2的反例Area1只认明确列出的`0.0.0.1`拼写，摘要命令固定进程1/Area1、以GE1为范围锚，不是通用VRP解释器。
- 不发送真实报文、不改持久化探测状态、不测收敛、不做虚链路/Stub/NSSA。LSA为身份/前缀摘要，不模拟完整报文、年龄/序列号；RIB视图不展示连接路由或摘要丢弃路由，不证明任意未知地址转发。eNSP真机未验。

```text
演示OSPF多区域，scenario=ospf-multi、adapter=mock。
先读模板，自主规划；只修R2 GE1/GE2区域及Area1汇总发布开关，保护其余设备和字段。
逐项预演、批准后执行，分别核验Full/骨干、分区域Type1与ABR重发布Type3、区域内外RIB、六方向请求返回。
覆盖全部13项最终目标，每步说明为什么，只下模拟级结论。
```

## 路由引入与过滤受控场景

`route-import`已全项通过：本地首次**110/110例、1522/1522检查、118次否定完成、错误完成0**及独立原件审计保留。第九次独立真模型`.state/round4-real-route-import-1794800258028559185/`为**25/25次HTTP200、849.630秒、重试0**，旧key `gpt-6-astra`、官方smolagents与320/80/900/4/8/12预算不变；6步8条记录、26次模型项目工具调用、1次框架final_answer、2次实际HTTP批准写入，finish_task的16项新鲜独立终验通过。21张证据卡保留4张否定卡，3593字节保护配置相同，任务/检查点/导出一致。

模型UI`.state/round4-ui-route-import-1794801178136/` **18/18、浏览器错误0**；5张真实截图共718533字节均逐张亲看，8条记录双向只读回放新增HTTP0。新候选安全`.state/round4-final-secrets-1794801409873273666/summary.json` **13/13**，29535文件、2149589520字节，三类秘密命中0、读错误0；35份runtime为空/0600，产品空配置仍53字节。全项门禁`.state/round4-b3-route-import-gate-1794801569491795571/summary.json`留存18份产品候选。扫描为2026-11-16 11:56:50快照，不声称覆盖随后新增的门禁、收官清单与文档。

前八次失败独立保留：前七次429共91份文件，第八次21×200＋1×408单请求超时、788.234秒，共53份文件；合计144份原件SHA在收官时再次核对，均未混入第九次成功轨迹。第八次停止记录`.state/round4-b3-route-import-resume-stopped-1794799349328722660/summary.json`仍保留，实际批准执行不等于完整任务完成。

当前总用例库410条，原300条对象未改、已通过层未重跑。26条本地修复任务各16项终验及恢复复查通过，110对保护配置逐字相同；历史9组与双引擎各226例仍按原候选保留，不声称当前410例双引擎重跑。本批已全部收官；结论只限受控模拟，eNSP真机端到端仍未验。

- 固定Area0拓扑R2—R1—R3，两ASBR连接外部X1；R1后的PC130访问三个服务地址。R2保留四条静态源，精确只引入`198.51.100.0/24`和`203.0.113.0/24`，禁止`10.66.0.0/24`及`198.51.100.128/25`的Type5发布；R3只提供两个允许/24的备用路由。
- 只允许R2/GE1范围锚下的五字段：引入开关、策略绑定、`EXT-ONLY` node10动作、外部metric及E1/E2。正确动作是`route-policy EXT-ONLY permit node 10`与`import-route static cost 20 type 1 route-policy EXT-ONLY`。前缀表/if-match、源路由、内部开销、管理口及其他设备均只读。
- 分别计算静态源、过滤、ASBR、邻居/Type5、四候选/两选中路由、泄漏、请求/返回，16项最终目标全部独立回读。E1比较内部成本加外部metric（R2为30、R3为70）；E2先比外部metric再比内部成本，同前缀E1优于E2。
- 业务可通但出口错误、R2未引入或前缀泄漏时都不能完成；顶层`route_import_forwarding_available`与`route_import_no_leak`是两个独立必需谓词。X1返回固定经R2另行计算，错误前向经R3时也不能用回程可通冒充目标选路。
- 过滤的是引入发布，不删除本地静态路由，也不是报文ACL。禁止/25发布不等于禁止其地址访问，`198.51.100.200`正确经允许的/24到达。
- 只读CLI：`display current-configuration`、`display ospf peer`、`display route-policy EXT-ONLY`、`display ospf lsdb`、`display ip routing-table`、`test ospf external forwarding`。固定视图CLI替换非完整VRP解释器；只模拟Type5摘要、R1外部RIB和固定拓扑交付，不发包、不测收敛、不做NSSA/Type7/虚链路，eNSP真机未验。

```text
演示路由引入与过滤，scenario=route-import、adapter=mock。
先读模板，自主规划；只修R2声明五字段，保持其余配置。
预演批准后执行，覆盖全部16项目标，分别验证正确ASBR选路、零泄漏及三服务请求返回。
每步解释为什么，只下模拟级结论。
```

## 持久化、导出与回放

- 任务原子保存为 `.state/<task_id>.json`，包含计划、分支、批准、验证、解释与证据。
- 模拟设备/账户/策略的环境状态独立保存为 `.state/environment-<task_id>.json`，用于重启后的只读核对。它不是外部真实设备备份。
- 重启后不会自动续跑决策；用户按编号恢复。进程内调用日志不保证跨重启完整保留，以检查点和实际工具记录为准。
- 「清除」重置当前实验，不删除历史任务、环境文件或验收证据。
- 只有已完成任务能下载轨迹 JSON、教学 Markdown、打开步进回放。Markdown 保留记录中的命令、diff、服务端验证及解释原文。
- 回放项对应 `trajectory` 中的每条步骤记录，包含同一步的 A/B/C/D 多次记录；数量不一定等于主干计划步骤数。前进/后退仅切换已载入记录，不调用工具、不修改当前环境。

## 主要接口

| 接口 | 作用 |
| --- | --- |
| POST `/v1/agent/run`、`/v1/agent/run-stream` | `{goal, mode}`：同步或流式智能体执行 |
| GET `/v1/agent/history`、`/v1/state` | 智能体历史、任务与实验状态 |
| POST `/v1/tools/call` | `{tool, arguments}`：统一工具边界、预算与约束校验 |
| POST `/v1/actions/preview` | 生成候选命令、diff 与摘要，不执行 |
| POST `/v1/approvals/decide` | 人工批准/拒绝，模型没有批准工具 |
| POST `/v1/tasks/restore`、`/v1/tasks/recheck` | 按 `task_id` 恢复；主动复查完成条件 |
| POST `/v1/learning/command` | `{device, command}`：学生提交，引导/挑战下不允许模型伪造学生身份 |
| POST `/v1/secrets`、`/v1/tasks/export` | 本地凭据输入；脱敏 JSON/Markdown/回放 |
| POST `/v1/intents/parse`、`/v1/topologies` | 意图解析、生成拓扑 |
| POST `/v1/tcp/sessions` | 本机 TCP 长度头会话及 RTT |
| POST `/v1/radius/auth`、`/v1/attacks/dictionary` | 本地教学账户认证/受控字典实验，不是外部 RADIUS 联调 |
| POST `/v1/policies`、`/v1/scenarios/wpa2` | 本地防御策略及教学组合场景，仍经批准门 |
| POST `/v1/reset` | 清除当前实验；未知副作用未解决时拒绝 |

原 21 个工具名称、参数保持兼容，追加 7 个工具；旧工具仅增加可选参数。细节与第三轮验收路径见 `briefs/INTENT-ROUND3-REPORT.md`，测试驱动保存在 `.state/validate_round3*.py` / `.mjs`。

## 文件

`server.py`：HTTP、智能体接线、状态/批准/验证；`agent_core.py`：内置回退引擎；`intent_guard.py`：类型化结果、凭据与解释字段；`lab_backend.py` 与 `fixtures/`：受限 CLI、模拟及共用故障；`scenario_templates.json`：扩展场景的教学模板、完整目标和范围；`index.html`：真实服务页面（不要单独双击 HTML）；`llm_config.json`：本机模型配置。
