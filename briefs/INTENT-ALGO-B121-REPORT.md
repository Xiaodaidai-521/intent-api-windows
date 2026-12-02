# B121｜冻结检查点编码研究

**保留候选。** 园区整段交错回放中位 **613.754 → 567.357 ms（下降 7.56%，8/8 对更快）**；93/93 份文件逐字节相同，提交次数与半写强杀恢复语义不变。本次从断点只补真模型冒烟及其安全收尾，未重跑研究门或全套回归。

证据根 `E = .state/batch12-20261128/`。开工实读 `../intent-api-backup-20261128-batch12pre/` 的 **392** 个文件，与工作树逐份比对（备份 `state-drivers/` 对应工作树 `.state/`）。隔离回放从这份备份复制源码，补用两侧相同且锁定 SHA 的园区数据。当前产品及夹具、回归目录 33 份文件，唯一内容变化 `server.py`；没有修改既有驱动、期望或基线。

## 1. 先复测，再选方案

在未改工作树上用 B111 原 `census.py` 跑同一园区两遍，各 55/55 检查、32 条调用。cProfile 整段 2,506.282 ms，`_checkpoint` 65 次、累计 1,817.838 ms（72.53%）。**独立分段**回放 546.677 ms，检查点 369.531 ms。其中 JSON 211.444、换行 0.702、UTF-8 7.511 ms，合计 **219.657 ms / 369.531 ms = 59.44%**，仍是最大项。65 次入口中 1 次早退、64 个不同任务载荷、64 次真实替换。原件 `E/campus.prof`、`E/census.json`。

项目 CPython 3.12.3 的标准 `json` 在 `indent=2` 时走 Python 递归生成器，紧凑编码可走 C。直接换已装原生编码器并不等价：`1e-07` 在 `pydantic_core` 变成 `1e-7`。只替换换行也解决不了占主要时间的 JSON。最终方案仍用标准库：**每次完整脱敏，每个字段重新做紧凑编码，只在完整文本相等时复用上一份缩进字节**。没有按身份或摘要猜测内容没变；当前字典顺序决定拼接顺序。每次仍执行原来的磁盘字节比较、写临时文件和替换。

先用本批基线对照的 64 个实际任务快照逐份试编码：LF 与模拟 CRLF 各 **64/64** 全等；两种换行各有 **1,919/2,048** 个字段片段可复用，未命中 129 个。最后一份 32 字段，紧凑文本按 UTF-8 加片段共 466,858 B（不是 RSS）。接入后再用实际 `_checkpoint` 验证：LF、模拟 CRLF 各 11 步，每侧各 7 次真实写；覆盖原地变更、重排、秘密注册/轮换、相同内容不写、负零/转义/非 ASCII、拒绝非法值仍保留旧文件以及任务切换。合成输入与真实回放分开，见 `E/field-sample.json`、`E/boundary.json`。

## 2. 唯一产品 diff

以下是 `E/checkpoint.diff` 原件。旧 `server.py:742` 的一行替换为新 `server.py:742–755`；**整个文件此段之前、之后的原始字节都未变**。

```diff
--- batch12pre/server.py
+++ candidate/server.py
@@ -739,7 +739,20 @@
         return
     path = os.path.join(STATE_DIR, (TASK_STATE["id"] or "standalone-actions") + ".json")
     with PERSIST_LOCK:
-        payload = json.dumps(SECRETS.redact(TASK_STATE), ensure_ascii=False, indent=2).replace("\n", os.linesep).encode("utf-8")
+        state = SECRETS.redact(TASK_STATE)
+        # 只保留上一份脱敏快照的编码片段；完整紧凑 JSON 相等才复用，不按对象身份或摘要命中。
+        previous = getattr(_checkpoint, "_encoded_fields", {})
+        fields = {}
+        for key, value in state.items():
+            entry = {key: value}
+            compact = json.dumps(entry, ensure_ascii=False)
+            cached = previous.get(key)
+            if cached is None or cached[0] != compact:
+                # 单字段对象去掉两端的「{\n」与「\n}」，字段自己的缩进保留。
+                cached = compact, json.dumps(entry, ensure_ascii=False, indent=2)[2:-2].encode("utf-8")
+            fields[key] = cached
+        payload = (b"{\n" + b",\n".join(pretty for _, pretty in fields.values()) + b"\n}").replace(b"\n", os.linesep.encode())
+        _checkpoint._encoded_fields = fields
         # 只复用已落盘的相同内容；重试占额、发送前等不同状态仍在原点提交。
         if os.path.isfile(path):
             with open(path, "rb") as f:
```

- `server.py:742`：原锁内仍只调一次 `SECRETS.redact(TASK_STATE)`。
- `server.py:743–753`：只处理脱敏对象的顶层字段。缺片段或完整紧凑文本变化时，仍由原格式编码器生成单字段对象，只去掉其外层对象的首尾两段，字段缩进、转义、数字拼写不动。
- `server.py:754–755`：按当前迭代顺序补回外层对象和分隔符，按 `os.linesep` 处理结构换行；进程内仅保留最近一次的编码片段，不落缓存文件。新进程从空缓存开始。文件比较、提交和恢复都不查询缓存命中与否。

## 3. 三道研究门

| 门 | 亲验结果 |
|---|---|
| 字节及次数 | B61 固定时钟、ID、token，仅在两侧真实 `os.replace` 完成后取证。**64 次任务＋23 次环境＋6 份最终文件＝93/93** 逐字节全同，共 **10,191,453 B**。提交序号 001–087 无缺；64 个任务载荷各不相同、真实提交仍是 64 次。文件名、内容、顺序全比，不剔字段。`E/ab/{pre,candidate}-equality/`、`E/ab/equivalence.json`。 |
| 半写强杀恢复 | 提交 050 写入并 flush **63,113/126,227 B** 时，两侧写进程均被 SIGKILL（退出 -9）。残片是 050 的精确前缀，正式文件仍为 049（批准 `sent`）。两个新解释器均从 idle 经产品恢复入口退出 0，任务与批准执行态都为 `effect_unknown`，未重发设备写；环境文件与中断前最后一次环境提交全等。两侧 **7/7** 份恢复原件全同。 `E/crash/summary.json` 及两侧 `before.bin`、`partial.bin`、恢复文件。 |
| 交错整段计时 | 未改 B61 `compare.py`，项目 `.venv/bin/python -IB`，两侧无源码字节码缓存；各预热 1 次、8 对轮换先跑，无探针、不换时钟，各样本 55/55 检查、32 条调用。只跑一组正式样本。 |

| 对 | 先跑 | 基线 ns | 候选 ns |
|---:|---|---:|---:|
| 1 | 基线 | 647,549,185 | 565,906,131 |
| 2 | 候选 | 701,895,379 | 556,533,038 |
| 3 | 基线 | 612,143,969 | 564,019,493 |
| 4 | 候选 | 596,882,868 | 578,355,729 |
| 5 | 基线 | 608,414,828 | 568,807,753 |
| 6 | 候选 | 635,254,941 | 590,829,090 |
| 7 | 基线 | 615,364,018 | 559,163,482 |
| 8 | 候选 | 597,644,089 | 572,295,262 |

按原始纳秒中位判定：**613,753,993.5 → 567,356,942.0 ns**。`E/ab/summary.json` 留全样本；`E/verified-research.json` 将中位、逐份原件及真实的两侧 `server.py` SHA 绑定。未从函数小账外推整段收益。

## 4. 收官实测

| 验收 | 结果 |
|---|---|
| R5 全回归 | `--label smolagents` 一键及 5 个子脚本退出 0；17 场景，**1,136/1,136**（1,132 夹具＋4 HTTP），**15,630/15,630** 夹具检查，错误完成 **0**；439.630 s。逐个回读夹具原始 summary 与反例。 |
| 兼容、R10 | 批十同入口 R9 兼容 88＋17＋12＋4＝**121**，另 **16 / 15 / 49**，32 工具；本批 R8 兼容独立运行同数。R10 `passed=true`、`still_failed=0`，22 通过、5 仅归档、1 未复现。`E/verified-regressions.json` 索引原件。 |
| 冻结面 | 批内基线四函数＋整个 `TOOL_DEFS` **5/5 AST、5/5 源码段字节相同**。与 `r8baseline` 的相关 5 段 AST 也相同；该基线整树 2/2 文件清单及哈希未变。`llm_config.json` 开工/本次复核 SHA-256 均为 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。 |
| 真模型新任务 | 新任务 `task-1795864522301142066` 由 `gpt-6.2-astra` / `max` 经原网关、AgentRouter 旧路线实际完成，**17/17**。逐份回读 9 个请求体、9 个 HTTP 200 响应，传输重试 0；一次真实本机回环 TCP 会话收发 3 条消息。任务独立验证通过，无设备配置调用、无批准，临时配置已还原。 |
| 密钥 | 关联本次真模型 summary 的原安全驱动退出 0，全树实读 **197,324 个文件、27,013,336,537 B**；三类实际配置密钥在 UTF-8／UTF-16-LE 中均 **0 命中**，读错 0。2259 份运行时配置均为空、权限 `0600`。 |

**R8 解冻例外单列。** 原专项退出 **1**，原件 `passed=false`：单元 **32/33**（1 failure、0 errors），HTTP **8/8**（48/48 请求 200）。唯一失败为 `test_syntax_and_unchanged_tool_schema_checkpoint_approval` 在 `validate_round8_ledger.py:448` 的首个 `_checkpoint` AST 比对。该断言中止后的四函数与工具定义另按原口径验证，5/5 AST、5/5 源码段相同，工具数 32，`agent_core.py` 语法通过。专项原件 `.state/round8-ledger-tests-1795862458878345714/summary.json`（SHA-256 `a5e15c36935db0b6c1c4298df7aba6f9f28bc565b879b24f3323bf3c1f53d4c7`）未改。

**冒烟入口裁决。** 上一阶段把原专项交给冒烟入口，未发请求即退出 1，记录在 `E/model-precondition.log`。按 `briefs/batch12-approval.txt:3–12`，本次仅用同源码、真实 `passed=true` 的 R8 **兼容**原件 `.state/round8-ledger-compat-1795862458872186299/summary.json` 作启动凭据，未改任何驱动、基线、网关或期望。兼容结果不代替专项结果。冒烟原件 `.state/algo2-real-1795864493251359813/summary.json`；`E/resume/verified-smoke.json` 绑定其 SHA、输入凭据、完整模型线报及任务文件。

**密钥与配置收口。** 上一阶段的独立扫描 `E/scan-full.json` 与 `E/scan-delta.json` 保留；本次首次运行与新任务绑定的原安全门，原件 `.state/algo2-security-1795864647749342936/summary.json`。最终报告字节由同一原驱动做增量扫描后才发布，`E/resume/closing.json` 指向增量原件与两份报告 SHA。产品配置 SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7` 与开工相同。

### 防御自查

| 项目 | 结果 |
|---|---|
| 依赖与复杂度 | 产品无新依赖、helper、异常处理、线程或额外输入校验。只在一把既有持久化锁内保留一份字段编码。 |
| 提交、批准及秘密 | 不保存原始任务对象；复用只发生在脱敏之后。不跳写不同载荷，不改落盘比较、批准判据、工具定义和恢复路径。 |
| `shortcut:` | 无。兼容原件仅按书面裁决启动冒烟，不把原专项记为全绿；冒烟和新增证据均实检。 |

测试账：全批 B111 普查 2 遍、原样等价对照 1 对、B61 候选等价 1 对、两侧各预热 1 次、交错 8 对，共 24 遍园区回放；B101 半写强杀与新进程恢复各 1 对。R5 全量 1 轮、R8 专项 1 轮、R8/R9 兼容各 1 轮、R10 1 轮。断点后以上均未重跑。真模型前置拒绝 1 次（0 请求），裁决后新任务 1 次（17/17）；前段独立扫描和后段模型关联扫描各全扫 1 次、各做报告增量 1 次。只读复点时分别按 JSON 字段定位 R10 原件、将任务结束后的客户端 `export_trace` 与任务内工具调用分计，均未触发测试重跑。全程项目解释器，子智能体 0。

跳过／未验／风险：CRLF 为换行模拟，半写强杀为进程中断，不等同于 Windows 真机或掉电测试。未测并发、生产负载或 eNSP 真机；不把单条园区轨迹的提速外推到其他负载。额外内存仅保留最近一次的脱敏字段编码。未推送、未开 PR、未部署、未改网关。

冻结检查点编码研究完成
