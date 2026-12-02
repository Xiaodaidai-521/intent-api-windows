# 第三批第 3 条：门控统计增量化

**通过。** 开工快照 `/home/hatch/workspace/intent-api-backup-20261127-batch3-3pre/`，12 个产品文件与 R8 驱动逐个核过。相对该快照实际改动：`server.py`。

同一条隔离教学轨迹实跑改前/改后，合成时钟和编号仅用于可重复比较。34 个事件，5 次门控：拒、拒、放、放、放；工具判定、指标与澄清逐路径差异 0。

改动前核清消费方（逐处命中见 `history-consumers.txt`）：① finish/final 提交依赖当前权威账本及清单，原 incorrect 才重扫旧 history；② full/current、磁盘/restore、JSON export 透传 history；③ UI 从当前账本取分项证据，同时用 valueText 显示整个审计记录；④ Markdown、trajectory、replay 不取完整历史快照；⑤ R8 检查历史条目下标的 status、完整 unmet，R8/9/11、R10 与真模型驱动还读次数、allowed/origin/outcome。相应保留分项 id/status、顺序、当时完整 unmet 及全部 gate 字段；当前账本、清单和旧历史未裁剪。

改为新提交只给计数累加当次贡献；新写入的两个历史快照存 id/status、未过数，账本另存 all_completed。不再为历史深拷整份账本。

5 条记录逐条字节（紧凑 UTF-8）：3511→1742、3208→1376、2745→863、2850→903、3455→889；总计 15,769→5,773 B。
导出差异 333 条，全部限于 `json.task.submission_history[*]`；原值和新值逐项列在 `3/after/export-diff.json`。账本快照移除 schema_version/task_version/created_at/declared_requirements 及分项 title/step_index/check_index/source/evidence_ids/updated_at；清单快照移除 schema_version/task_version/checked_at/all_passed 及分项 title/step_index/reason/condition/source/evidence_ids/actual/evidence_gap（存在时）。两类快照各加 unmet_count。其余 JSON、Markdown、trajectory、replay 不变。R8 的 full/current/disk/export 用例通过。
另从本条开工树真实旧格式数据恢复：原 5 条逐条保留，新提交后累计 {'allowed': 4, 'blocked': 2, 'incorrect': 0}。

### 本条收官

兼容 **121/16/15/49**（32 工具）；R10 `passed=true`，28 案，0 仍失败。R8 **33/33 单元＋8/8 HTTP**。
已授权旧线路 `gpt-6.2-astra`/max，1 个真实回环 HTTP 任务 completed，**17/17**；模型请求 10，HTTP 200 为 10。全树密钥扫描 **106,796 文件、9,854,958,802 B、三类实际密钥 0 命中、0 读错**。`llm_config.json` SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

证据：`.state/batch3-20261127/3/closing-1795739131136954635/summary.json`（含所有原件路径和哈希）；`.state/batch3-20261127/3/verified.json` 核对来源。
测试账：规定离线收官组合 1 次；独立专项复验 2 组（前后轨迹/导出差异；独立旧快照恢复）；真模型任务 1 次，模型 HTTP 10 次。

跳过/未验/风险：未跑非本批要求的 1136 例全回归；未验 Windows/eNSP 真机。结论限上述教学模拟与本机回环；无新增 shortcut。

门控统计增量化完成
