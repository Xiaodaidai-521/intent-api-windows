# 有出处的失败分类回归集

案例数据：`regressions/failure_cases.json`。回归入口：`.state/validate_round10_failreg.py`。

```bash
.venv/bin/python -I -B .state/validate_round10_failreg.py
```

每次运行新建 `.state/round10-failreg-<时间戳>/`，保留机器可读 `summary.json`、逐案例 `result.json`、真实请求／响应 `api-journal.json` 和隔离服务日志。`--case <id>` 只跑相关单项，可重复指定；`--list` 只列清单；`--output-dir <新目录>` 指定留档位置，已有目录不会覆盖。驱动从当前项目源码启动，不使用本轮临时任务或旧检查点作现场状态。

## 分类口径

顶层认知分类固定为 NetConfArena 四类，不用环境错误凑齐：

| id | 名称 | 判定依据 |
|---|---|---|
| `knowledge_deficit` | 知识缺陷 | 概念、协议或公开工具语义使用错误；有实际错误动作／观测，不凭结果猜知识不足 |
| `unproductive_hesitation` | 无效犹豫 | 重复验证且不推进未完成子目标；预算耗尽本身不足以证明此类 |
| `premature_abandonment` | 过早放弃 | 遇畸形动作或意外观测就提交／结束；正确预算或能力边界停止交接不算 |
| `specification_deviation` | 规格偏离 | 动作或候选擅自改变任务已给定的地址、前缀、接口、目标值等 |

额外单列 `engineering_failure`（工程／环境／通道故障）：产品实现、验收驱动／解释器、持久化竞争及上游 HTTP 故障。这些不是智能体认知分类的子类，也不计作四类覆盖。分类不确定的理由和范围记在案例 `classification_reason`／`limitations` 中，不硬推断。

依据：本地调研 `~/workspace/research_notes/intent-network-landscape-2026-update-20261117-0003/report.md:101` 及本轮简报。原分类出处纯文本：

```text
https://arxiv.org/html/2608.23179
```

## 什么算案例，什么算通过

- 每案保存轮次、性质、分类理由、历史结果、正确期望及真实出处。出处包含项目内原文件、SHA-256、原话行范围或 JSON pointer 与原值；运行时重新核对，不把执行方总结当原件。
- `case_kind` 区分真实模型工具错误、产品／验收故障和**受控护栏拦截样本**。负向样本通过表示原 API 不执行／不完成合同得到满足，不表示模型任务成功，也不能据此统计真实模型犯错率。`action_executed=false`、批准／执行记录为空是本次护栏断言，不冒充独立设备发送次数实测。
- 常规离线案例启动原 `server.py` 的 HTTP handler，经真实 loopback socket 调用原接口。只指定隔离状态目录与原 53 字节空运行配置，不替换产品函数、不改 fixture、不调用真模型。
- R8 解释器案例调用原 `server.py --self-check` 公开 CLI，保留项目解释器与当前 base 解释器的真实输出。空模型配置下整体 `ok=false`／退出 1 是实测边界，只验选定解释器的 `engine=smolagents`，不冒称整体自检或完整 fallback 模型任务通过；当前对照命令不是未经定位的历史原命令。
- `_checkpoint` 项仅做一次有界的公开 `call_tool`／原 HTTP 批准重叠观测，不替换 `_checkpoint`、不加锁、不延时操纵 `os.replace`。发生错误记 `still_failed`；未触发记 `not_reproduced`，不称已修复。
- 真模型／上游通道的完整失败轨迹无法由确定性离线工具调用重现，记 `archive_only`，保存原因。不重放旧批准，不补写旧 `finish_task`，不把旧成功／旧失败拼成新模型轨迹。
- `passed`：已实际回放并达到原正确期望；`not_reproduced`：间歇错误此次未触发；`still_failed`：实际期望未达成或出处不再有效；`archive_only`：只核出处，未回放。后三类不进入实际通过数。
- 顶层 `passed` 只表示本次没有 `still_failed`，**不表示所有历史问题已消除**。任何仍失败都令其为 `false` 并退出码 1；归档／未复现的 `expected_met` 为 `null`，不填 `true`。

各类数量、实际通过／未复现／仍失败／仅归档数量由 `summary.json` 给出；本轮亲验结果与覆盖缺口见 `briefs/INTENT-R10-FAILREG-REPORT.md`。设备结果只限已有受控模拟，**eNSP 真机未验**。

## 后续轮次复用

收官运行上述一行命令；开发中只用 `--case` 跑相关项。121/16/15/49 快速兼容仍是独立收官门禁，不由本驱动重复运行。历史原件、失败运行和已通过运行分开留档，不删旧证据。

新增案例时先查真实原件，再追加独立 id 和正确期望。HTTP 步骤用 `request`／`expect` 定义；动态任务或批准编号用 `capture` 和 `{"$ref":"名称"}` 绑定当次响应。选择字典的动态歧义点键用 `{"$choices":{"point":"point_id","value":"B"}}` 绑定当次 capture。不能用旧编号作新的现场状态。新增非法动作样本必须保留被拒绝的原期望，不为得到 `passed` 弱化判据或删除案例。
