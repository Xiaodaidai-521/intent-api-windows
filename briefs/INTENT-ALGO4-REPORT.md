# 第 4 条：匹配内层预解析

冻结基线：`~/workspace/intent-api-backup-20261126-algo4pre/`（第 3 条回滚后，12/12 文件逐一核验）。候选仅改 `lab_backend.py`：`_address_int`、`_network` 在当前 fixture 适配器按输入字符串保存整数/网络对象；规则匹配所用的地址与掩码随有效规则组成有序表，不把内部字段混进对外的规则、配置或事实。ACL 规则 20 的运行时通配符、shadow rule 和澄清试算替换的 fixture 均按当下输入取值。没有对 predicate 排序、合并或假定通配符连续。路由仍使用成员/子网判断与原最长前缀选择，不改匹配函数签名。缓存不跨适配器，未改 `_values` 版本缓存、relay 或落盘。

## 专项亲验

原始文件在 `.state/chain-20261126/4/{before,after}/`。注册 `read_lab_state` 的 acl、campus、ospf-multi **17 份全字段回读逐字节全等**；覆盖初始、正确、故障与恢复。**432/432** 逐包双向比较与基线、原位运算独立 oracle 都相等。包含逐条隔离规则、正/逆序、动态重置规则和数据包、非连续通配符；没有忽略命中 ID、方向、来源字符串或输出字段。

| ACL：`IPv4Address` 实际构造次数 | 改前 | 改后 |
|---|---:|---:|
| 装载并设置场景 | 0 | 0 |
| 首次完整回读 | 132 | 13 |
| 同版本复读 | 0 | 0 |
| 主动使版本失效后重算 | 132 | 0 |

五轮各含建适配器和 **128 次**主动失效后的完整回读，非单纯读热缓存：改前 **88.049、88.285、87.302、87.486、87.630 ms**，改后 **75.769、54.233、93.953、95.708、62.773 ms**，中位 **87.630 → 75.769 ms**。构造数用 profiler，计时不带 profiler。

额外核对 route-import：同一开工源码与候选的 **6/6** 份完整派生结果逐字节一致，见 `4/route-import-{before,after}.json`。**未把历史长用例算作通过**：其 `route-import-probe-readonly` 到 22 项断言通过后，故意造成的失败提交触发 R11 停止；旧脚本仍从后续被拒的读结果取 `_valid_evidence` 而抛 `KeyError`（`.state/evaluate_fixture_cases.py:993`，`4/route-import/summary.json`）。未关闭重试护栏或更改该用例、期望。

收官 `.state/chain-20261126/algo4/closing-1795709683757488598/summary.json`：兼容 **121/16/15/49**、工具 **32**；R10 `passed=true`、22 通过/5 归档/1 未复现、`still_failed=0`。真实 HTTP 单任务 gpt-6.2-astra/max/smolagents，**17/17**、模型 HTTP **10/10**、completed。全树 **96,770 文件、9,147,406,528 B，密钥 0、读错 0**。配置 SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7` 不变；`4/audit-files.json` 对照了锁、增量落盘、版本缓存、relay 及 R10 原件。未用 shortcut。

未验 eNSP/Windows 真机；收益只代表指定模拟回放，不外推所有负载。额外历史长用例局限已披露。
匹配内层预解析完成
