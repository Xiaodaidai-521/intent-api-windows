# 第三批第 1 条：R8 冻结基线与停止护栏期望

**通过。** 开工快照 `/home/hatch/workspace/intent-api-backup-20261127-batch3-1pre/`，12 个产品文件与 R8 驱动逐个核过。相对该快照实际改动：`.state/validate_round8_ledger.py`。

新参照 `~/workspace/intent-api-backup-20261127-r8baseline/server.py` 来自开工副本，SHA-256 `0a7c86ba3d00411e1d6494f9b0d1d2c326128a42bf9b041d0b191fc129c80f2a`；授权来源及各函数差异见该目录 `BASELINE.md`。r7done 只读复核，SHA-256 `2a4c2a525884e6f25c269eeb2dd1674630b2274db19a2209fda630ba5b981370`，没有改历史。

5 个被冻结的函数仍全部逐 AST 检查；与 r7done 相比，`_approval_assessment`、`_guard_action`、整段 `TOOL_DEFS` 三者既逐字节相同也逐 AST 相同，工具仍为 32 项。另 3 个函数的全部改动见下方 unified diff。`_checkpoint` 差异含锁及等值跳写；两处批准相关差异同时含 R9 澄清绑定，不能一概归因于 R11。

旧测试在模拟 SSID 漂移导致真实终验失败后，要求再获一笔修复批准并重新完成任务；新测试保留原漂移、历史已绿和独立回读失败的断言，并要求没有单独恢复授权时不得再批准或执行写操作。第二次提交仍 stopped，批准列表和漂移 SSID 未变，LAB.execute 调用 0 次。依据：2026-11-25 用户裁决、`briefs/INTENT-R11-RETRY-REPORT.md:195`；改冻结参照依据：2026-11-27 裁决。两处范围之外的测试源码逐字节不变，见 `1/test-change.diff`。

### 与 r7done 的三函数完整 diff

```diff
--- r7done/_checkpoint
+++ r8baseline/_checkpoint
@@ -1,8 +1,15 @@
 def _checkpoint():
     if not TASK_STATE["id"] and not TASK_STATE["approvals"]:
         return
-    os.makedirs(STATE_DIR, exist_ok=True)
     path = os.path.join(STATE_DIR, (TASK_STATE["id"] or "standalone-actions") + ".json")
-    with open(path + ".tmp", "w", encoding="utf-8") as f:
-        json.dump(SECRETS.redact(TASK_STATE), f, ensure_ascii=False, indent=2)
-    os.replace(path + ".tmp", path)
+    with PERSIST_LOCK:
+        payload = json.dumps(SECRETS.redact(TASK_STATE), ensure_ascii=False, indent=2).replace("\n", os.linesep).encode("utf-8")
+        # 只复用已落盘的相同内容；重试占额、发送前等不同状态仍在原点提交。
+        if os.path.isfile(path):
+            with open(path, "rb") as f:
+                if f.read() == payload:
+                    return
+        os.makedirs(STATE_DIR, exist_ok=True)
+        with open(path + ".tmp", "wb") as f:
+            f.write(payload)
+        os.replace(path + ".tmp", path)
--- r7done/_decide_approval
+++ r8baseline/_decide_approval
@@ -6,6 +6,31 @@
         return {"ok": False, "error": "批准请求不存在或已处理"}
     if a["approved"] and not approval["preview"]["validation"]["ok"]:
         return {"ok": False, "error": "预演校验未通过，不允许批准", "approval": approval}
+    selections, selected_patch = [], {}
+    if a["approved"] and approval["preview"].get("clarifications"):
+        choices = a.get("clarification_choices")
+        points = approval["preview"]["clarifications"]
+        if not isinstance(choices, dict) or set(choices) != {point["id"] for point in points}:
+            return {"ok": False, "clarification_required": True, "action_executed": False,
+                    "error": "请逐个选定所有歧义点；未选定不执行", "approval": approval}
+        for point in points:
+            candidate = next((candidate for candidate in point["candidates"] if candidate["id"] == choices[point["id"]]), None)
+            if candidate is None:
+                return {"ok": False, "clarification_required": True, "error": "候选只能选 A 或 B", "approval": approval}
+            if not candidate["execution_supported"]:
+                return {"ok": False, "clarification_required": True, "action_executed": False,
+                        "error": candidate["execution_note"], "approval": approval}
+            for action in candidate["actions"]:
+                patch = LAB.describe(action["arguments"]["device"], action["arguments"]["command"])["patch"]
+                for field, value in patch.items():
+                    if field in selected_patch and selected_patch[field] != value or TASK_STATE["requirements"].get(field) is not None and TASK_STATE["requirements"][field] != value:
+                        return {"ok": False, "clarification_required": True, "error": "所选落点互相冲突或改变了已给定目标：" + field, "approval": approval}
+                selected_patch.update(patch)
+            selections.append((point["id"], candidate))
+        assessment = _assess_capabilities(TASK_STATE["scenario"], TASK_STATE["constraints"], {**TASK_STATE["requirements"], **selected_patch})
+        if assessment["conclusion"] != "可执行":
+            return {"ok": False, "clarification_required": True, "action_executed": False,
+                    "error": "所选落点不满足原场景能力或声明目标；保持待批准", "assessment": assessment, "approval": approval}
     if a["approved"]:
         budget = TASK_STATE.get("budget")
         if budget and time.time() - budget["started_epoch"] >= budget["limits"]["elapsed_s"]:
@@ -34,6 +59,24 @@
                                   "assessment": json.loads(json.dumps(approval["preview"].get("assessment")))}
     if a["approved"]:
         if approval.get("kind") == "decision_point":
+            if selections:
+                step = TASK_STATE["steps"][approval["step_index"] - 1]
+                for point_id, candidate in selections:
+                    point = next(point for point in step["clarifications"] if point["id"] == point_id)
+                    point.update(selected=candidate["id"], status="selected", selected_at=approval["decision_audit"]["decided_at"],
+                                 approval_id=approval["id"], final_landing=candidate["landing"], selected_actions=candidate["actions"], executions=[])
+                    step["planned_actions"].extend(json.loads(json.dumps(candidate["actions"])))
+                original_criteria = json.loads(json.dumps(TASK_STATE["success_criteria"][approval["step_index"] - 1]))
+                for check in (TASK_STATE["success_criteria"][approval["step_index"] - 1] or {}).get("checks", []):
+                    if check["tool"] == "read_lab_state" and check["path"].removeprefix("state.") in selected_patch:
+                        check["equals"] = selected_patch[check["path"].removeprefix("state.")]
+                TASK_STATE["requirements"].update(selected_patch)
+                approval["decision_audit"].update(clarifications=json.loads(json.dumps(step["clarifications"])),
+                    original_criterion=original_criteria, resolved_criterion=json.loads(json.dumps(TASK_STATE["success_criteria"][approval["step_index"] - 1])),
+                    final_actions=json.loads(json.dumps(step["planned_actions"])))
+                approval["resolved_binding"] = {"task_id": TASK_STATE["id"], "task_version": TASK_STATE["version"], "step_index": approval["step_index"],
+                    "decision_digest": guard.digest({key: step[key] for key in ("planned_actions", "decision_points", "branch_choice")})}
+                _sync_subgoal_ledger(rebuild=True)
             approval.update(status="approved", result={"ok": True, "decision_approved": True, "action_executed": False,
                             "step_index": approval["step_index"], "branch_choice": approval["preview"]["branch_choice"],
                             "note": "仅批准本步骤提案，原工具尚未执行；继续原操作，写操作仍须逐条预演批准"})
@@ -47,9 +90,9 @@
         execution["history"].append({"state": "sent", "at": time.time()})
         _checkpoint()  # 发送前留日志；从这一点崩溃开始，一律先只读核对，不盲目重放。
         try:
-            result = TOOL_FUNCTIONS[approval["tool"]](approval["arguments"])
+            result = _retry_execute(approval["tool"], approval["arguments"], approval.get("origin", "agent"))
             _persist_environment()  # 模拟设备的持久副作用先于服务端完成记录。
-            approval["result"] = _observe_tool(approval["tool"], approval["arguments"], result)
+            approval["result"] = result
         except Exception as e:
             _persist_environment()
             approval["result"] = {"ok": False, "error": SECRETS.redact(str(e)), "effect_unknown": True}
--- r7done/_decision_gate
+++ r8baseline/_decision_gate
@@ -8,7 +8,7 @@
     binding = {"task_id": TASK_STATE["id"], "task_version": TASK_STATE["version"], "step_index": index,
                "decision_digest": guard.digest({key: step[key] for key in ("planned_actions", "decision_points", "branch_choice")})}
     approval = next((item for item in reversed(TASK_STATE["approvals"]) if item.get("kind") == "decision_point"
-                     and item["preview"]["binding"] == binding), None)
+                     and item.get("resolved_binding", item["preview"]["binding"]) == binding), None)
     if approval and approval["status"] == "approved":
         return None
     if approval and approval["status"] == "rejected":
@@ -21,6 +21,8 @@
                    "branch_choice": step["branch_choice"], "binding": binding, "digest": guard.digest(binding),
                    "validation": {"ok": True, "errors": []}}
         preview["assessment"] = _approval_assessment(step["planned_actions"], preview["validation"])
+        if step.get("clarifications"):
+            preview["clarifications"] = json.loads(json.dumps(step["clarifications"]))
         approval = {"id": f"approval-{time.time_ns()}", "kind": "decision_point", "task_id": TASK_STATE["id"],
                     "step_index": index, "tool": "decision_point", "arguments": {"step_index": index}, "preview": preview,
                     "status": "pending", "previous_status": TASK_STATE["status"], "result": None,
```


### 本条收官

兼容 **121/16/15/49**（32 工具）；R10 `passed=true`，28 案，0 仍失败。R8 **33/33 单元＋8/8 HTTP**。
已授权旧线路 `gpt-6.2-astra`/max，1 个真实回环 HTTP 任务 completed，**17/17**；模型请求 9，HTTP 200 为 9。全树密钥扫描 **105,443 文件、9,717,045,091 B、三类实际密钥 0 命中、0 读错**。`llm_config.json` SHA-256 `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

证据：`.state/batch3-20261127/1/closing-1795737986561136810/summary.json`（含所有原件路径和哈希）；`.state/batch3-20261127/1/verified.json` 核对来源。
测试账：规定离线收官组合 1 次；独立专项复验 0（不重复跑已绿套件；另做静态范围/AST 核对）；真模型任务 1 次，模型 HTTP 9 次。

跳过/未验/风险：未跑非本批要求的 1136 例全回归；未验 Windows/eNSP 真机。结论限上述教学模拟与本机回环；无新增 shortcut。

R8 冻结基线对齐完成
