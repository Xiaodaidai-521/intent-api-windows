# 算法优化第 2 条：lab 派生值缓存（H2＋H3）

**验收通过。** 产品只改 `lab_backend.py`。同一 campus 多步回放前后各 5 次，中位总耗时 **681.230 → 643.548 ms，下降 5.53%**。17 个场景、34 对完整 `read_lab_state` 快照、3,550 个 JSON 路径，**差异 0**。在含重复回读和一次改状态的计数实验中，campus 实算 **24 → 2** 次，relay 实算 **24 → 2** 次，relay 实例构造 **24 → 1** 次。

日期：2026-11-26。下文 `E/` 指 `.state/algo2-20261126/`。开工先核对 `../intent-api-backup-20261126-algo2pre/`：11 个源/回归文件与备份 SHA 一致，包括 lab、server、配置；先取快照、完成基线计时，再改产品。执行模型起初为 `gpt-6.2-sol`，中途**按用户令**换为 `gpt-6.2-astra`，同一本机网关、同一 AgentRouter 旧 key。其后按用户令以 **500k 窗口**重启续跑，实查 `CLAUDE_CODE_MAX_CONTEXT_TOKENS=500000`。续跑按 SHA 核对已测候选与已落盘证据，未重量基线、未重跑兼容或模型。所有外层测试均用项目 `.venv/bin/python -I -B`；R10 保留原驱动内部的解释器对照。

## 1. 缓存的边界与全部 state 写路径

`lab_backend.py:562` 取当前 state 实例及其版本，仅在无结果或版本不匹配时进入 `_compute_values`，结果以**计算开始时**的版本配对。`execute` 和 `configuration` 读取同一缓存；设备、命令、配置字符串在调用局部合并，不写入缓存。`snapshot()` 与返回给工具的 `facts` 保留原来的独立普通 JSON 值，不导出版本或缓存。

**版本递增位置。** 新实例初值 1（`:538`）；整份替换用旧版本 +1（`:547`）。普通写统一走 `_state_write`，实际修改成功后在 `:441` 加 1；深层 dict/list 与顶层共享所属 state 的版本（`:517–525`）。只在 `execute` 旁递增是不够的：恢复会整份替换，澄清副本和现有驱动会绕过 `execute` 直接写，甚至修改已嵌套的字典或列表。

| 产品写路径（交付源码行） | 对应版本点 / 缓存行为 |
|---|---|
| `lab_backend.py:538`，`MockEnspAdapter.__init__` 载入初态 | 独立 state，版本 1、空缓存（`:513–515`）；不与 fixture 共享可写容器。 |
| `server.py:591` 的 reset、`:1196` 新建/沿用适配器 | reset 丢弃旧 `LAB`（`:596`），不是旧 state 原地写；新建走 `:538`，有意沿用同一适配器时保留同一 state 与版本。 |
| `server.py:1622,1630`，从检查点恢复 `LAB.state = environment["adapter_state"]` | 在新建 mock 上整份替换，走 `lab_backend.py:547`；版本 1 → 2，不沿用原缓存。任何其它整份赋值同此入口。 |
| `lab_backend.py:1413`，成功的非只读 CLI `state.update(patch)` | `:452–453 → :441`，每次成功 patch +1，即使写入原值。只读、不支持的命令和未解析凭据在写前返回，不增。 |
| `lab_backend.py:1435`，`inject_faults` 对每个故障字段赋值 | `:448–449 → :441`，逐个 +1；三个故障是 +3，不是整批 +1。原有校验仍在循环之前。 |
| `lab_backend.py:1450`，`correct()` 更新正确基线 | `:452–453 → :441`，整批 +1。`server.py:2183–2184` 的 challenge 先 `correct` 再逐项注入，两段都计入。 |
| `intent_clarify.py:75`，`simulate` 将候选 patch 写入 trial | `update → :441`，只增副本。 |
| `intent_clarify.py:100`，`detect` 将共同动作 patch 写入 baseline | `update → :441`，只增副本。 |
| `intent_clarify.py:180`，ACL 顺序候选写 `acl_shadow_permit` | 字段赋值 `→ :441`，只增副本；随后替换该副本的 fixture 规则，下一次求值前无中间读。 |
| `intent_clarify.py:205`，路由策略翻译写三个 ACL 输入 | 一次关键字 `update → :441`；随后的测试包和规则在求值前构造完毕。`:181,206,208,218` 写的是试验 fixture，不是 live state。 |
| `lab_backend.py:527–529`，整适配器 `deepcopy` 创建试验副本 | 独立复制 state，继承当时的版本号，缓存为空；创建副本不是对原件的写。没有改动 `intent_clarify.py` 或移除它的 `deepcopy`。 |
| 原 `lab_backend.py:482,483,484,485` 的 campus relay：字段覆盖、客户端链路、请求转发、回程三个门控 | **四处原 relay state 写均消除**，不虚报为四次版本递增。现 `:539` 每个 campus 仅构造一个 relay；`:593` 取本次 campus 输入，`:594–596` 在局部字典计算三项有效值，`:597` 直接求本轮 relay 派生值。未写 relay state，不读上一次 relay 缓存。 |

`ConsoleEnspAdapter` 没有这份 mock state；始终按原路径回读实时控制台，未加入缓存。设备外的任务状态、预算、证据和账本不是此缓存的输入，不为它们加版本。

**冻结驱动的直接写入也已对表。** `E/state-write-sites.json` 保存逐行表达式。下列行号为原驱动，不含证据目录里的历史拷贝，驱动一行未改：

| 驱动 | 写入行 → 上述递增点 |
|---|---|
| `.state/evaluate_fixture_cases.py`（整份替换） | 569、592、603、639、645、825、834、843、855、861、899、915、930、946、998、1018、1036、1047、1066、1074、1113、1120、1131、1143、1161、1197、1209、1218 → `:547`。 |
| 同一驱动（顶层字段 / 批量） | 317、334、471、723、733、739、758、908、924、941、991、1048、1049、1050、1057、1067、1268、1323、1360、1366、1377、1447、1455 为单字段，856 为 `update` → `:441`。 |
| 同一驱动（嵌套字典） | 1019、1027、1037、1062、1068、1132、1144、1154、1188、1198、1210 → 嵌套字典所属 state 的 `:441`。 |
| `.state/validate_round3.py:149`、`.state/validate_round3_edges.py:93`、`.state/validate_round8_ledger.py:359` | 顶层字段 → `:441`。 |
| `.state/validate_round5_convergence.py:42,43,106,160` | 依次为字段赋值、嵌套列表 `append`、`update`、嵌套字典赋值 → `:441`。 |
| `.state/validate_round9_clarify.py:205,242` | `update`、字段赋值 → `:441`。 |

具体容器入口：dict 的字段赋值、`update`、实际插入的 `setdefault`、`|=`、删除、`clear/pop/popitem` 在 `lab_backend.py:446–467`；list 的下标/切片赋值、`append/extend/insert`、`+=`、`sort`、删除、`*=`、`clear/pop/remove/reverse` 在 `:473–503`。写入的新容器也挂在同一版本上。此表是写路径审计，不把所有历史驱动都说成本轮实跑过。

## 2. 同版本复用与写后失效的实数

`E/check_values.py` 用 `sys.setprofile` 数函数**进入次数**，不是按耗时推算。改前取已验 SHA 的开工备份、配当前相同 fixture；改后数 `_compute_values`，把 `_values` 的缓存命中与真正计算分开。无生产计数器。逐行输出：`E/values-counts.json`，定向检查 **17/17**。

| 同一受控动作 | 版本 | `_values` 入口 / 实算（改后） |
|---|---:|---:|
| TCP 第一次有效 `execute`（含 configuration） | 1 → 1 | 2 / 1 |
| 同版本再 `execute`、`configuration`、直接读 | 1 → 1 | 4 / 0 |
| 成功 CLI 写；随后原值再写一次 | 1 → 2 → 3 | 每次 2 / 1 |
| `correct` 后读；随后注入 3 个故障再读 | 3 → 4 → 7 | 各 1 / 1 |
| 整份替换后读 | 7 → 8 | 1 / 1 |
| 深拷贝副本写入后读；回读原件 | 副本 8 → 9；原件 8 → 8 | 副本 1 / 1；原件 1 / 0 |
| campus：移除/加回 trunk VLAN；启用/撤回出方向 ACL | 2 → 3 → 4 → 5 → 6 | 每步 8 / 1，relay 各实算 1、重建 0；租约/回程随之消失并恢复 |
| NAT 嵌套字典改 WAN 链路 | 2 → 3 | 1 / 1，转发结果由真变假 |
| 改已返回的 facts/snapshot；拒绝命令或缺凭据 | 版本均不变 | 额外实算 0 |

另用同一 campus 独立计数：初态回读、原状态再读、`correct` 后再读。每次回读取三台设备的配置和一次探测。前后 campus `_values` **入口都是 24 次**，实算从 **24 降到 2**；relay 派生计算从 **24 降到 2**，relay 构造和 fixture 装载从 **24 降到 1**。少的是重复计算，不是工具调用、设备观测字段或验证步骤。

## 3. 逐场景、逐字段等价

入口为服务端注册的 `read_lab_state` 处理函数 `server.py:2036`，显式 `select_adapter(scenario, 'mock')`。场景集合与 `fixtures/*-cli.json` 逐项核对；每个场景分别取初态、`correct()` 后两份，不依赖请求 ID。比较不删字段、不归一化文本，包含完整配置、raw attachment、数据类型、字典键、数组顺序及深层事实。下表为计入容器和根的 JSON 路径数；差异列为两种状态合计。

| 场景 | 初态路径 | 正确态路径 | 不同 |
|---|---:|---:|---:|
| acl | 213 | 202 | 0 |
| campus | 140 | 155 | 0 |
| dhcp | 41 | 41 | 0 |
| dhcp-relay | 47 | 52 | 0 |
| ethtrunk | 67 | 75 | 0 |
| nat | 173 | 227 | 0 |
| ospf-multi | 167 | 273 | 0 |
| ospf-single | 98 | 172 | 0 |
| port-security | 76 | 79 | 0 |
| route-import | 357 | 281 | 0 |
| routing | 38 | 38 | 0 |
| stp | 67 | 69 | 0 |
| tcp | 21 | 21 | 0 |
| vlan | 42 | 43 | 0 |
| vrrp | 63 | 60 | 0 |
| wlan | 47 | 53 | 0 |
| wpa2 | 26 | 26 | 0 |

原件 `E/{before,after}/read_lab_state.json` 也**逐字节相同**，SHA-256 均为 `1b2aaa57fb93540f2c1e186e458ee88331a42b7326d538ebefa51052e8d50f98`。`E/snapshot-diff.json` 列全每个阶段的已比较路径与差异数组。

## 4. 同一多步回放，前后各五次

选用原 `.state/evaluate_fixture_cases.py:555` 的 `campus-layered-probe`：同状态重复回读三台设备，再分步预演、批准、修复 trunk / relay / NAT，并用 ACL 和路由反例检查业务结果。一次回放同时覆盖 H2 的多次读和 H3 的跨状态 relay 刷新，不是只在热缓存上循环。计时为 `perf_counter_ns` 包住完整 `evaluate_case`（含原驱动的初始化、工具行为和落盘），不含外层快照、摘要和 `result.json` 写档；每轮独立新目录。前后每轮原检查均 **55/55**，原工具及批准调用日志均 **32 条**。

| 轮次 | 改前 ms | 改后 ms |
|---|---:|---:|
| 1 | 661.697 | 642.835 |
| 2 | 681.230 | 627.903 |
| 3 | 660.896 | 718.118 |
| 4 | 687.719 | 653.996 |
| 5 | 698.197 | 643.548 |
| **中位数** | **681.230** | **643.548** |

中位数少 **37.682 ms（5.53%）**；第三轮改后更慢，已保留，未剔除样本。原始纳秒、逐轮 journal 在 `E/{before,after}/summary.json`、各 `run-N/summary.json`。计时器 SHA-256 `4e138464806679519426c45668e99faa99b1e2ccb26191abe62406cfd0c21063`，原驱动 `95d41ea5d637006afa48176f209637fc565c7118a604939dbae827a6ef890a61`，原案例集 `2c2959ca6e6d6d56dab977dddc919c282ecedf4ee155dd7e2d0b61056eb5e5fd`，前后均一致。基线准备时外层统计读错了 `calls` 所在文件，未形成计时摘要；保留于 `E/preparation-aborted/`，在产品未改时改读原 journal 后才正式测 5 次，不计为第六个有效样本。

## 5. 收官兼容、回归和保护文件

| 检查 | 本轮实数 | 原证据 |
|---|---|---|
| 快速兼容，仅收官一次 | **121/121、16/16、15/15、49/49 = 201/201**；工具 **32**。121 = 88＋17＋12＋4；49 = 21＋28。逐项核对原 check 与子摘要。 | `.state/round9-clarify-compat-1795692086094999639/summary.json` |
| R7 | **39/39 单元＋10/10 HTTP**；实际 HTTP **54/54** 为 200。 | `.state/round7-spec-tests-1795692099986885287/` |
| R9 | **43/43 单元＋10/10 HTTP**；实际 HTTP **77/77** 为 200。 | `.state/round9-clarify-tests-1795692101729493729/` |
| R10 原失败回归集及原驱动 | **passed=true、still_failed=0**。逐个读取 28 个案例结果：22 passed、1 not_reproduced、5 archive_only。后两类不计作执行通过。 | `E/closing-r10/summary.json` 及每个 `result.json` |
| R11 重试护栏 | **37/37 单元＋37/37 HTTP**；实际 HTTP **342/342** 为 200。逐项重新比较 **2,039** 条 `actual/expected` 全等。 | `E/closing-r11/summary.json` 及每个 `assertions.json` |

- 开工冻结的 155 个文件交付时重新算 SHA：**仅 `lab_backend.py` 改动，其余 154 个一致**。lab 改前 `47a6adfe90176e4124d920b1bb5dcec365aa70accff8b277b20f9cb09738bde4`；改后 `1d84c4f67623c9be56e45e3e616d99361a36e4a29e46b5fa5c224b7c21b6a7c8`。详见 `E/preflight.json`、`E/source-audit.json`。按用户令改的是本轮简报模型口径与本轮隔离验收脚本，未改历史验收驱动或期望。
- `server.py` 整文件与备份 SHA 相等（`0a7c86ba3d00411e1d6494f9b0d1d2c326128a42bf9b041d0b191fc129c80f2a`）。逐段复核 `server.py:716–726`、`:737–746`：原 `PERSIST_LOCK` 内比较已落盘内容，相同返回、不同仍写临时文件并 `os.replace`；本轮快照仍走 `LAB.snapshot()`，没有旁路。`intent_retry.py` 和 server 中接线均未改。
- `regressions/failure_cases.json` SHA `2bb28502a28a521beae018844bc1369f2c17afd7c234a39250d9000dcde0520e`、`.state/validate_round10_failreg.py` SHA `c4b1ced7f50ee0d9e411e1be1edb73f51581522c43d53c876caeea121e882a87`，与开工一致。产品测试未因重启重复执行，也未修改产品凑绿。

## 6. 真模型冒烟与密钥扫描

**真模型 1 个任务、1 次尝试，17/17 判据。** 在实际 HTTP `POST /v1/agent/run-stream` 从空闲状态开工。原始请求与最终事件核对为 **`gpt-6.2-astra` / max / smolagents**，旧 AgentRouter 路由身份已核，未回退、未换 key。9 个逻辑请求、9 个实际模型 HTTP 请求，**9/9 HTTP 200**；503/429 等上游错误 0、传输重试 0。任务 `task-1795692264380376049` 实际完成并落盘 `completed`，账本和独立终验均通过；耗时 **59.276 s**。模型 9 次工具调用，另有一次客户端导出；一次本机 TCP 会话实际收到 3 条消息，无配置发送、无批准、无自动动作重试、无盲重放、无交人。证据 `.state/algo2-real-1795692248967027303/` 下的 `summary.json`、`wire/`、`events.jsonl`、`states/`。该轨迹只证明端到端引擎与工具链，lab 缓存的证据为第 2–4 节。

- 产品 `llm_config.json` **53 字节，交付 SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`**，与简报及开工备份完全一致。真模型仅用隔离 runtime 配置，已清回原空内容、权限 0600。网关配置未改。
- 第一次全树扫描因会话重启被终止，无可验摘要，不计为完成；确认无扫描进程残留后只补扫此项。有效全扫：**95,054 个普通文件、9,005,842,835 B，实际密钥 0 命中、读取错误 0**。含 `.venv`、`.state`、原始 wire、历史材料，4 个符号链接不跟随；网关访问、旧 AgentRouter、其它仅用于扫描的配置密钥分别按 UTF-8 / UTF-16LE 匹配，三类均 0。**1,040** 个 runtime 配置均为空配置、0600。已从 inventory 重算文件数、总字节及清单 SHA。原件：`.state/algo2-security-1795692425311841101/{summary,tree-inventory}.json`。数值为扫描时点，不把扫描器随后写出的两个文件算在 95,054 内。

跳过：清单其余项、无关重构、推送、PR、服务器配置和新增支出；无 `shortcut:` 捷径。未重跑已通过的基线、回放、整套兼容或真模型。
未验/风险：eNSP 真机与 Windows 实机未验；五次计时证明的是这条冻结 mock 回放的中位数，不代表每次或所有场景都更快；未做并发吞吐压测。

派生值缓存完成
