# 意图网络 bug 审查与修复报告（2026-11-25）

用户令：审查意图网络 bug，今天改 bug。主 agent 亲审亲修亲验。

## 审查范围与结论

- 全产品文件扫固定路径并发写：只有 server.py 两处落盘用固定 `.tmp` 名——`_checkpoint`（710 行）与 `_persist_environment`（724 行）。其余写文件点（llm_config 保存、topo 导出）不在并发路径上，未动。
- ThreadingHTTPServer 多线程处理请求；`/v1/agent/run`、`/v1/queries/run` 不走全局 LOCK，run-stream 另开 producer 线程，与批准处理（`_decide_approval`）并发调 `_checkpoint`——正是 R5 记录、R10 收录的 `r5-checkpoint-fixed-tmp-race`（自 R5 起只收录不修，R10 亲验时仍复现）。
- server.py 无裸 `except:`。

## 复现（修复前，亲手）

`.state/bugfix-20261125/repro_checkpoint_race.py`：8 线程 × 30 次并发调真实函数、大 payload。
- `_checkpoint`：240 次调用出 **100 次 FileNotFoundError**（os.replace 时 .tmp 已被另一线程移走）。
- `_persist_environment`：240 次调用出 **115 次 FileNotFoundError**。
- 与线上 server.log 中 `_decide_approval` 处断连记录同型。

## 修复（server.py，共 19 行 diff）

- 新增 `PERSIST_LOCK = threading.Lock()`（紧邻既有 LOCK）。
- `_checkpoint` 与 `_persist_environment` 的「建目录＋写 .tmp＋os.replace」整段置于该锁内串行化。
- 无接口、无语义变更；未加唯一临时名等额外机制（锁已消除交错写与 replace 竞争）。
- 修复前备份：`.state/bugfix-20261125/pre-fix/`（8 个产品文件＋SHA 清单）。

## 复验（修复后，亲跑）

- 复现脚本重跑：两函数异常 **0**，最终文件 JSON 有效。
- R10 失败分类回归集：**首次 passed=true**——still_failed 1→**0**，`r5-checkpoint-fixed-tmp-race` 转 not_reproduced；22 通过、5 仅归档不变。案例与驱动文件未改（SHA 与 R10 定版一致）。
- 兼容套件（R9 包装器）：**121/16/15/49 全过**，工具 32，candidate_unchanged=true。
- R7 专项：39/39＋HTTP 10/10。R9 专项：43/43＋HTTP 10/10（77/77 请求 200）。
- R8 专项：HTTP 8/8；单元 32/33——唯一失败是 AST 源码钉测试（拿 R7 收官备份比对 `_checkpoint`、`_decide_approval` 等函数原文），R9 改 `_decide_approval` 时已注定失败，本次修复又动了 `_checkpoint`，属已授权变更触发的钉失效，非产品缺陷。
- 真模型冒烟：网关探针 200（AgentRouter 旧 key sol 别名）；run-stream 真跑回 final 事件，引擎 smolagents、模型 gpt-6.1-sol。修复后各套件新写的 14 个 task/environment 状态文件逐个解析，损坏 0。
- `llm_config.json` 全程未变：53 字节，SHA-256 `80ca5c188e…` 与基线一致。
- 各轮真模型专项套件（R7/R9 real）自带轮次源码 SHA 钉，修复后按设计拒绝运行，未改测试迁就；冒烟以独立脚本完成（`.state/bugfix-20261125/smoke_real.py`，运行配置含本机网关 key、验后已删）。

## 收官

- 修复后产品备份：`~/workspace/intent-api-backup-20261125-bugfix/`（8 个产品文件）。
- eNSP 真机仍未验（只能用户在自己 Windows 电脑人工跑 Cloud1 桥接），与本次修复无关。
- Windows 版 zip 仍是旧版（含本次修复前的 server.py），重打包等用户点头。

意图网络检查点竞争修复完成
