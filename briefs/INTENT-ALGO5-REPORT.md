# 第 5 条：澄清候选只复制可变状态

冻结起点 `~/workspace/intent-api-backup-20261126-algo5pre/`，12/12 文件核对一致，包含第 4 条的预解析。候选只改 `lab_backend.py`、`intent_clarify.py`；R9 驱动未改。

`MockEnspAdapter.trial()` 浅复制适配器外壳，深拷 `_LabState`，沿用现有 `__deepcopy__` 的独立版本与空派生缓存；每个 trial 另有空的地址/网络解析字典，不会预热或污染 live。设备/接口与常驻 relay 只读共享。`simulate`、`detect` 的 common-actions baseline 与 ACL 顺序候选使用同一入口。ACL 顺序的反事实需要**替换规则表**，因此只在该点新建顶层 fixture 字典而不写共享字典；route-map 翻译保留原独立 factory 实例，包与规则均私有。未合并不同候选、未删原判定。

## 等价与隔离

证据 `.state/chain-20261126/5/{before,after}/`。复用了 R9 中直接覆盖 detect 的 **22** 个原测试方法，另补带嵌套 patch 的 campus 及写入副本后早退。**55/55** 条完整结果逐字节全等：**24 次 detect、31 次 simulate、18 个候选、19 条差异**，含 parameter/entity/ACL/route-map 四类及 **5 次**不支持返回。

每次 simulate（含早退）对 live 与直接输入同时记录前后 state SHA-256、版本、fixture SHA；含 campus relay 的递归核验与已预热派生缓存对象身份检查。31 对＋另行无 profiler 计时的 375 对 simulate 共 **406 次**前后核对；另有 24 次 detect。真实适配器或输入状态变化 **0**，详见 `isolation.json`。这些是测试断言，不在生产路径增加哈希开销。

| 同一组试算（计数口径含 baseline） | 改前 | 改后 |
|---|---:|---:|
| 整适配器 / 整 fixture deepcopy | 63 / 63 | 0 / 0 |
| fixture 的逻辑复制量 | 602,588 B | 0 B |
| `_LabState` deepcopy 次数 / 逻辑量 | 63 / 103,062 B | 60 / 98,436 B |

字节数为紧凑 UTF-8 JSON 的状态/公开 fixture 字段，不冒充堆分配或 RSS。分开计时（每场景 5×25 次，中位折单次）：TCP **147.854 → 38.853 μs**；ACL **620.307 → 258.601 μs**；campus **674.456 → 196.511 μs**。`audit-files.json` 复核第 1/2 条与锁、R10 和配置原件。

收官 `.state/chain-20261126/algo5/closing-1795710613469227388/summary.json`：兼容 **121/16/15/49**、工具 **32**；R9 **43/43 单元＋10/10 HTTP**；R10 `passed=true`（22 通过、5 归档、1 未复现，`still_failed=0`）。真模型经真实 HTTP 完成 1 个任务，gpt-6.2-astra/max/smolagents **17/17**、模型 HTTP **9/9**。全树 **97,455 文件、9,187,428,093 B，实际密钥 0、读取错误 0**。配置 SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7` 不变。

未验 eNSP/Windows 实机；共享只读 fixture 的结论仅覆盖本轮审核的写点，若将来新增原地写入须保持隔离。未用 shortcut。
澄清模拟轻量化完成
