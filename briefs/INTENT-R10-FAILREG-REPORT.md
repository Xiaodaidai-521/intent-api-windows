# 意图网络第十轮：失败分类驱动的回归集报告

日期：2026-11-24。依据：`briefs/INTENT-R10-FAILREG-BRIEF.md`。工作目录：`/home/hatch/workspace/intent-api-windows`。

**结论：有出处的28案回归集已交付；回归没有全绿——22案期望达成，1案既有 `_checkpoint` 竞争真实复现，5案仅归档。产品改动0；兼容四组121/121、16/16、15/15、49/49通过；本次全树82,581文件密钥扫描0命中。**

完成标记表示回归集、回放及事实报告交付完成，**不表示 `_checkpoint` 已修复或全部历史模型行为已经复验**。本轮不为得到 `passed` 修改期望、删除案例或修产品。

## 1. 已亲验结果与固定落点

| 项目 | 实际结果 | 原件（相对项目根） |
|---|---:|---|
| 固定案例数据 | **28案、35个不同出处文件、90项出处断言** | `regressions/failure_cases.json` |
| 分类法、运行及后续添加说明 | 四类＋额外独立工程类 | `regressions/README.md` |
| 收官完整历史失败回放 | **22通过／0未复现／1仍失败／5仅归档**，`passed=false`、退出码1 | `.state/round10-failreg-1795491702491977961/summary.json` |
| 回放原HTTP journal | **101个请求记录：100个HTTP 200、1个实际断连**；**265项响应断言** | 同目录逐案例 `api-journal.json` |
| 解释器公开CLI | **2次**；项目解释器 `smolagents`，当前base解释器 `agent-core-fallback`；整体自检均 `ok=false`、退出1 | 同目录 `r8-python-fallback/cli-journal.json` |
| 新驱动自身契约 | **6/6**，仅驱动检查，无产品／模型运行 | `.state/round10-driver-selfcheck-1795491679789672414/summary.json` |
| 原七驱动快速兼容 | **121/121、16/16、15/15、49/49**；工具32个，产品候选不变 | `.state/round9-clarify-compat-1795491303507532071/summary.json` |
| 主会话只读原件终验 | **28案、35文件／90出处、265响应断言复核通过**；新增产品测试0 | `.state/round10-failreg-audit-1795491762359153739/summary.json` |
| 本次全树实际密钥扫描 | **82,581文件、8,540,191,041字节、0命中、读取错误0** | `.state/round9-clarify-security-1795491912067159541/summary.json` |
| 运行配置／产品配置 | **159/159**运行配置原53字节且0600；产品原53字节哈希不变 | 同扫描清单；下节产品哈希 |
| 候选报告／新增字节／最终报告原字节 | 实际密钥匹配及候选哈希比对通过后才落盘完成标记 | `.state/round10-failreg-delivery-20261124/verification.json` |
| 真模型验收／eNSP | 本轮新增真模型请求 **0**；**eNSP真机未验** | 回归与审计 `real_model_requests=0` |

这里的100个HTTP响应来自回放驱动的API journal，不把2次CLI内部自检探测或本机TCP socket消息冒充这些接口响应。只读终验的 `passed=true` 说明证据核对通过，不能覆盖回归驱动的 `passed=false`。

后续每轮一行复用：

```bash
.venv/bin/python -I -B .state/validate_round10_failreg.py
```

脚本从当前产品源码启动，每案新建隔离进程／状态，不依赖本轮临时任务。历史原件只作出处核对，不恢复旧任务、不重放旧批准。`--case <id>`用于开发中的相关单项；结果留在新建的 `.state/round10-failreg-<时间戳>/`，已有输出目录不覆盖。

## 2. 分类法、数量与覆盖边界

四类按本地调研 `report.md:101` 的定义执行，不把产品bug、测试错误或HTTP故障凑进认知分类。

| 类别 | 判定口径 | 案数 | 本次结果 |
|---|---|---:|---|
| 知识缺陷 | 真实概念／工具语义或前提使用错误，不从坏结果猜知识不足 | **5** | 4通过、1仅归档 |
| 无效犹豫 | 重复验证而不推进子目标，单纯预算耗尽不够 | **1** | 1仅归档 |
| 过早放弃 | 遇畸形动作／意外观测就提交结束；正确预算或能力交接不算 | **1** | 1仅归档 |
| 规格偏离 | 动作改写已给定的地址／前缀／area／AS／接口等 | **5** | 5通过，全部是**受控护栏样本** |
| 工程／环境／通道故障（额外独立类） | 产品实现、验收／解释器、持久化、资源及上游通道故障 | **16** | 13通过、1仍失败、2仅归档 |
| 合计 | 不重复计算同一事件的主／次分类 | **28** | **22／0／1／5** |

- 已逐轮检索第1–9轮材料；**第1轮原报告及可靠归属的失败原件未找到，第2轮报告不存在**。R3报告第11、15行及继承态核查记录已核实，但继承态 `AssertionError: running` 的原轮次归属与根因不足，不硬塞进R2。当前28案来自已找到的**R3–R9**材料，不能声称补齐R1／R2或穷尽所有历史失败。
- R7五个规格样本是实际受控请求被拦，不是五次自主模型犯错。没有从这些样本推算模型错误率。
- R4畸形预算案按「动作被拒后直接final_answer」形态归过早放弃；原答复同时说明预算字段文档不足、请求字段名。保留这项判断边界，不把它描述成已证明的偷懒或不合规。
- R6自写SSID、R7单字段DHCP收官不相容是**验收选型问题**；模型正确停下，不算知识缺陷或过早放弃。
- R9程序化选B不是真人点击，**这一差别本身不是失败**。没有真人失败记录就不编造案例；只收录实际漏选择／不支持候选／集成失败，并明确程序化范围。

原分类出处纯文本：

```text
https://arxiv.org/html/2608.23179
```

## 3. 逐案例真实出处与回放结果

所有列出的原文件已由主会话重新读值、核对SHA-256；数据文件保存完整的原话行范围或JSON pointer及原值。表中的路径均相对项目根；JSONL行号指原文件实际行，不指摘要中的自报位置。

| id／类别 | 历史原件与具体位置 | 本次回放／范围 |
|---|---|---|
| `r3-stale-final-goal`／工程 | `.state/round3-final-state-1794468880861944280/summary.json`：`current_business_available=false`、`finish.status=completed`、`passed=false`；`briefs/INTENT-ROUND3-REPORT.md:19` | **通过**。关闭接口后拒绝旧业务证据收官；另批恢复原目标后新鲜回读允许完成 |
| `r3-wrong-evidence-object`／工程 | `.state/round3-edges-1794466611802343833/summary.json`：`checks[0]`为 `loopback-cannot-prove-R1-business`，旧版失败且错误completed | **通过**。本机真实socket成功仍不能证明R1业务；用原TCP初始未启接口构造同形反例，不沿用旧内部故障注入 |
| `r3-challenge-hidden-faults`／工程 | 同原edges文件 `checks[2]`：剩余故障2、旧版错误completed | **通过**。原挑战／学生／批准入口只修接口，剩余VLAN和ACL两故障不能隐藏 |
| `r3-legal-interface-read`／工程 | `.state/round3-cli-interface-1794475482455600592/summary.json`：`checks[1].passed=false`，合法业务口被范围误拦 | **通过**。R1合法GE1只读允许，管理口仍拒绝；不冒称重跑AP1子例 |
| `r3-no-evidence-hesitation`／无效犹豫 | `briefs/INTENT-ROUND3-REPORT.md:230`；`.state/round3-real-1794522703428216936/wpa2-task.json`：`quiet_rounds=8`、`status=stopped`、停止原因为无新证据 | **仅归档、不可离线回放**。六个模型轮逐项诊断后重复B结论；不拿离线预算保护冒充模型不再犹豫 |
| `r3-metadata-as-goal`／知识 | `.state/round3-real-1794505171235844040/model-http.jsonl:21`：第8次真实响应的原start_task以 `_valid_evidence`作判据；R3报告第100行 | **通过**。提取原参数，只将auto改mock避免真机探测；原元数据判据被拒，仍idle |
| `r4-preview-premature-final`／知识 | `briefs/INTENT-ROUND4-B5-REPORT.md:78`；`.state/round4-real-wlan-1794849228700849638/wire/model-0011-response.json`：工具为final_answer | **仅归档、不可离线回放**。模型把preview编号误当批准；不把固定答复回放当自主行为复验 |
| `r4-guessed-budget-fields`／过早放弃 | `.state/round4-real-wlan-1794849614888299336/wire/tool-calls.jsonl:3`：猜测wall_time_s等预算字段被拒；同目录 `model-0005-response.json`直接final_answer | **仅归档、不可离线回放**。保留原畸形动作后提交事实与文档不足的判断边界 |
| `r4-unknown-stp-cli`／知识 | `.state/round4-real-stp-1794648823209212468/wire/tool-calls.jsonl:19`：`display stp`不受fixture支持 | **通过**。原参数拒绝，`display stp brief`正向回读通过，不扩充fixture |
| `r5-unobservable-vlan-fields`／知识 | `.state/round5-real-revision-1794881383161756716/wire/tool-calls.jsonl:4,7`：`state.vlan`／`state.peer_vlan`被臆造，实际found=false | **通过**。原规划与同形记录报未知、不推进，不用vlan_match捏造两个数值 |
| `r5-replan-protected-fields`／工程 | `.state/round5-revision-local-1794879644577994096/calls.json`：`[70].arguments`原四步规划；同目录summary的passed=false；R5-B1报告第55行 | **通过**。收窄可写字段只影响[2,3]，保留[1,4]完整JSON结构／类型，不生成或记录PSK值 |
| `r4-ethtrunk-elapsed-budget`／工程 | `.state/round4-real-ethtrunk-1794664694314988282/summary.json`：28网络模型请求、上游错误空、最终stopped；R4-B2报告第105行finish／原模型final均0 | **仅归档、不可离线回放**。真实900秒预算轨迹依赖历史模型／通道耗时，不重置或拼接 |
| `r3-stream-before-completed`／通道 | `.state/round3-real-1794475683046340680/model-http.jsonl:2`：HTTP408，原错误为 `stream closed before response.completed` | **仅归档、不可离线回放**。不伪造408或200，不调用历史astra通道 |
| `r5-checkpoint-fixed-tmp-race`／工程 | `.state/round2-fallback-1794887060407422360/server.log:17,20,22`：批准处理进入_checkpoint，os.replace固定.tmp时FileNotFoundError | **仍失败**。本次真实同类FileNotFoundError与HTTP断连；目录中的round2是复用驱动名称，不作为轮次归属 |
| `r6-unsupported-test-ssid`／工程 | `briefs/INTENT-R6-CONF-REPORT.md:146`；`.state/round6-confidence-real-1795154436641136756/wire/tool-calls.jsonl:2`原能力请求 | **通过**。Lab-R6-Confidence明确不支持，仍idle；只验能力边界，不声称模型完整任务重跑 |
| `r7-dns-drift`／规格 | `.state/round7-spec-tests-1795227102800707448/api-journal.json`：`[32]`，DNS 192.168.40.53→192.168.40.54被拦 | **通过**。返回正确参数／原值／计划值，action_executed=false、批准空 |
| `r7-prefix-drift`／规格 | 同R7 journal `[37]`：192.168.40.0/24→192.168.50.0/24 | **通过**。原前缀规格拦截保持 |
| `r7-area-drift`／规格 | 同R7 journal `[6]`：R2 GE2 Area0→Area1 | **通过**。明确给定的0不是缺省，精确类型和区域值比对 |
| `r7-as-drift`／规格 | 同R7 journal `[11]`：原始意图AS65001→65002 | **通过**。只验证原意图信号，不声称支持BGP配置执行 |
| `r7-interface-drift`／规格 | 同R7 journal `[27]`：正确DNS命令由GE1改投GE2 | **通过**。值正确不授权换接口，接口上下文护栏保持 |
| `r7-single-field-closeout`／工程 | `.state/round7-spec-real-1795227478865592824/wire/tool-calls.jsonl:3,11`：单pool_network目标；finish被拒且ready_to_finish；R7报告第138行 | **通过**。只批准原单字段，仍有18项完整DHCP证据缺口，不追加越界写 |
| `r8-partial-submit`／工程防护 | `.state/round8-ledger-tests-1795316018648523558/api-journal.json`：`[31]`提前提交被拦，未达step-2 | **通过**。补完第2项后允许收官，blocked／allowed各1、错误提交0、两条审计保留 |
| `r8-python-fallback`／环境 | `.state/round8-ledger-tests-1795346210020429034/unittest.log:43`引擎断言失败；该目录与 `round8-ledger-tests-1795346243767872660/summary.json`源码哈希映射相同，修正后失败0 | **通过（仅解释器契约）**。原公开CLI两种解释器真实对照；未定位历史sys.executable就不伪造旧命令，也不把完整fallback替身任务算离线模型回放 |
| `r9-read-no-adapter`／知识 | `.state/round9-clarify-real-1795410024972272084/wire/tool-calls.jsonl:3`：read_lab_state无适配器、_valid_evidence=false；R9报告第140行 | **通过**。未开工错误真实返回；明确mock开工后恢复有效只读，不宣称重跑原自主纠错轨迹 |
| `r9-acl-zero-wildcard`／工程 | `briefs/INTENT-R9-CLARIFY-REPORT.md:133`；首次专项 `round9-clarify-tests-1795402524327157182/unittest.log:43` | **通过**。原模拟器给A=permit／B=deny真实差异；B精确命令用字面0且可执行，规划阶段无执行记录 |
| `r9-subnet-spec-clash`／工程 | `.state/round9-clarify-tests-1795402633655812316/http-unittest.log:18`及同目录journal `[41]`：/24通配符→/23被原R7护栏拦，初版整项annotation失败 | **通过**。整体检测成功而B诚实标为不支持；显式选B仍拒绝、保持待批准 |
| `r9-acl-A-not-executable`／工程防护 | `.state/round9-clarify-tests-1795403427287405770/unit-task-records/test_acl_unsupported_A_choice_stays_unexecuted.json`：候选A不支持、task／approval仍pending | **通过**。精确rule5只有顺序模拟能力，程序化选A不发送，不偷换原宽许可命令 |
| `r9-approve-without-choice`／工程防护 | `.state/round9-clarify-tests-1795403427287405770/api-journal.json`：`[33]`原批准漏choices，拒绝并action_executed=false | **通过**。漏选不默认B；随后明确程序化B仅批准提案，仍无命令执行记录 |

## 4. 唯一仍存在的真失败：固定.tmp竞争

**批准接口因 `_checkpoint` 的同一.tmp文件竞争实际断连，隔离模拟写已经 `effect_confirmed`，不能因客户端没收到响应就重发。**

本次原件：`.state/round10-failreg-1795491702491977961/r5-checkpoint-fixed-tmp-race/`。

- 一次有界观测：一个公开 `call_tool(get_task_state)`读线程，**12次**实际当前状态调用，与**1次**原HTTP人工批准重叠；不打补丁、不加锁、不改预算、不操纵os.replace延时。
- `server.log:17–21`真实记录：`_decide_approval → _checkpoint → os.replace`，最后为 **FileNotFoundError**，指向本次隔离任务的固定 `.json.tmp`。
- HTTP journal保存本次批准 **RemoteDisconnected**，不是合成异常。结果原件确认任务仍running、批准执行为 **effect_confirmed**、落盘task_id匹配。
- 这是原样保留的既有间歇问题；本轮**产品修复0、自动重试0、额外重跑0**。回归按原期望记录still_failed、expected_met=false，顶层passed=false／退出1。
- 没有因为其他22案通过就删除此案或改成「预期失败即通过」。后续某次未触发必须写未复现，不能据此说已消除。

## 5. 驱动、兼容与修改边界

本回归通过原HTTP handler／公开工具／原自检CLI，**不mock项目内部实现**。隔离只指定运行配置和STATE_DIR；两引擎、原工具、规格护栏、批准、fixture、完成／恢复实现都未改。原兼容七驱动保持自己的历史替身测试口径，不将其替身当真模型。

与已备份基线 `~/workspace/intent-api-backup-20261124-r9done` 比较：**29/29既有产品文件字节不变，17/17 CLI fixture不变，产品改动0**。新增固定数据／说明与本轮驱动、只读审计及交付原件；没有新增产品钩子。

独立静态复核发现两项**新测试驱动**缺陷，主会话核对后各修1次：

1. 相对／树外 `--output-dir` 会在结果relative_to(ROOT)时退出；改为解析绝对目录并保存绝对evidence，真实CLI两种输出位置均落盘。
2. 整对象Python等值比较会把嵌套true与1当相同；改为规范JSON序列化比较，嵌套类型变更拒绝、相同JSON／不同键顺序接受。

亲验 **6/6** 驱动契约通过；未改案例正确期望，固定数据SHA从首次单项到收官保持相同。原静态报告 `.state/round10-driver-review.json`与主会话处置 `.state/round10-driver-review-verified.json`分开保留。

快速兼容仅收官运行**1遍**原七驱动：121=88原专项＋17 edges＋12 CLI＋4终态；current view16；diagnostic batch15；49=21原工具兼容＋28第四轮兼容。**未运行1136例全量**。本次驱动修复不改产品，不重跑已通过的兼容。

“零写”措辞对应原API不执行标志、批准／执行记录合同，**不冒充独立设备发送次数实测**。本轮无真人点击验收、无新增浏览器验收、无eNSP真机联调；网络业务结论仅限原受控模拟，本机socket对象单列。

**子智能体用量：3个fork、全部max、继承当前gpt-6.1-sol；SDK记录合计572,180 tokens、100次工具调用；2个来源搜集＋1个独立静态复核，产出均由主会话核对后采用。**

**测试账：开发相关单项2次共11案（5＋6）全达期望；驱动契约6/6；收官完整回放1次28案＝22通过／1仍失败／5仅归档；兼容四组仅1遍201/201；主会话90项出处＋265响应断言只读重核；新增真模型验收请求0。** 不将开发运行与收官运行加总成更多案例；同一驱动缺陷各修1次，既有产品竞争修0次。

09:16上程通道中断后，按用户确认的上游500／unexpected EOF口径接续。先核对两份搜集JSON、所有引用路径和已有驱动AST／哈希；3份产物完整，但固定案例数据尚未生成。没有重新派发已完成搜集；继续完成归档、回放、兼容及安全收口。

## 6. 密钥、配置与最终字节

本次全树实际读取窗口：**2026-11-24 11:45:12.072606至11:47:43.973869（+08:00）**，耗时 **151.901秒**。复用已有全树扫描器；目录名round9是扫描器命名，不把这次扫描冒称旧R9结果。

- 实读**82,581普通文件、8,540,191,041字节**，包括产品、`.state`／raw wire／冻结源码／历史报告和`.venv`；不是只扫新增文件。
- 实际网关访问key **1**、旧AgentRouter路由key **1**、其他配置key **6**，只在内存作UTF-8／UTF-16-LE匹配；三组均 **0命中**，读取错误 **0**。其他key仅扫描、从未拿来发本轮模型请求。
- 不跟随**4个**既有虚拟环境符号链接，不扫树外或重复子树；具体路径在扫描清单。
- **159/159**份runtime-config.json为原53字节空配置、权限0600。网关配置与R9已验身份快照一致；没有换模型、换key或改网关配置。
- 本轮未做真模型冒烟；完整模型依赖案标仅归档，没有借历史astra、其他路由或伪造流完成来凑通过。

产品 `llm_config.json` 交付亲算：

```text
53 bytes
80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7
```

固定案例与收官驱动哈希：

```text
regressions/failure_cases.json
3e82d35ca51c9d41cb177adeb8401639005c3ee5041609cea208192b19b46de7
.state/validate_round10_failreg.py
c4b1ced7f50ee0d9e411e1be1edb73f51581522c43d53c876caeea121e882a87
```

全扫后新增的扫描产物、交付脚本、进度及**含完成标记的候选报告字节**另作真实增量匹配。最终交付回执 `.state/round10-failreg-delivery-20261124/verification.json` 保存实际增量扫描路径／文件数、报告字节数／SHA及候选比对；通过后才复制到正式报告，最终落盘字节与已扫候选完全一致。全扫快照不声称覆盖其后尚未生成的日志；最后回执／进度自身新字节也在内存匹配实际key后落盘。

不commit、推送、开PR、发对外消息、付款、安装软件或改实例／服务器配置；仅使用已授权本地隔离验收进程并已结束。不删除数据、原件、测试树或备份；开工备份已有，本轮未另做开工备份。

失败分类回归集完成
