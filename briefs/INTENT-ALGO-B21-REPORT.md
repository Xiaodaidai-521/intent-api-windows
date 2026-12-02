# 第二批第 1 条：R8 两项冻结期望对齐

**候选未通过，已回滚；没有完成标记。** 严格只改指定的两处后，R8 实测 **32/33 单元、8/8 HTTP（48/48 请求 200）**。未过的是同一用例内另一条未授权更改的 R7 断言 `_decide_approval`；逐项独立计算还确认 `_decision_gate` 也不等于 R7。不是锁修复或 R11 停止行为失效。不能把整个用例换到新快照。

| 只在候选中修改的期望 | 旧期望 | 新期望及依据 |
|---|---|---|
| `_checkpoint` | 函数 AST 必须等于 R7（当时没有落盘锁）。 | 只给此函数钉已验 AST SHA `3b8f7f0b513df6bb07b9594bc289a162b314d6cc1f0d8e2558047fa617f685f1`。`briefs/INTENT-BUGFIX-20261125-REPORT.md:18` 记录了 PERSIST_LOCK；`briefs/INTENT-ALGO1-REPORT.md` 记录了其后获准的相同内容跳写。因此用 algo2pre 的不可变快照，不直接取当前函数作期望；algo3pre、batch2pre 的独立副本复算相同。工具 schema 仍与 R7 对照，32 个工具，其他 4 个函数仍对照 R7。 |
| `test_green_ledger_final_readback_failure_then_repair` | 模拟 SSID 变异推翻终验后仍可取得新写批准，批准修复后可再次完成。 | 保留原变异、历史已绿和独立回读失败断言；单条写批准不等于恢复停下的任务。无单独恢复授权时，修复提案与再次提交都返回 `stopped`；断言无新增批准、`LAB.execute` 调用 0 次、SSID 未写回、任务仍停止。依据 `briefs/INTENT-R11-RETRY-REPORT.md:195`。该用例实跑通过，磁盘 `verified=false`、`halted=true`、自动重试 0、交人 1；仅留停止前的 1 个批准。 |

**冻结边界复核。** 开工在原文件直接运行这两个方法：1 failure（`_checkpoint`）、1 error（`KeyError: 'approval'`）。候选中上述两处以外的整个驱动 AST 相同，12/12 产品文件未变。未改的 `_decide_approval` AST SHA 在 R7/开工树分别为 `23a26523…` / `0ceecf30…`，`_decision_gate` 为 `732267d5…` / `a33866b1…`；两处在本批动手前已不等。原 unittest 在前者处即停止，后者来自独立 AST 对照，**不是两个失败测试**。`_approval_assessment`、`_guard_action` 和 `TOOL_DEFS` AST 与 R7 一致。对这两个越界断言的修改尝试为 0；重复同一失败或再换 2 次快照都非合法修复。

**候选其余实测。** 兼容 **121/16/15/49**、工具 32；R10 `passed=true`（28 案：22 通过、1 未复现、5 归档、0 仍失败）。全树读取 **101,398** 个文件、**9,410,857,859 B**，三类实际 key 均 0 命中、读错 0。扫描使用历史真模型摘要仅核对路线身份，扫描本身是本次全量重新读取。`llm_config.json` 53 B，SHA `80ca5c188eb81cf0b79a0d2a8e0e6495c0071ff433ab7cd71664ec55f2007bb7`。

**真模型未跑（0 次推理，不报 17/17）。** 原钥身份和唯一指定别名已核；本机模型目录 GET 返回 200，只含 id/object/created/owned_by，不给出该账户零计费或不可透支额度；既有 68 条模型响应也无计费字段。在“不花钱”限制下没有发送可能计费的生成请求，没有改路由、key 或服务器。R8 的 3 个脚本模型替身不是真模型。未验 eNSP/Windows 实机。

**证据与回滚。** 独立快照 `~/workspace/intent-api-backup-20261127-batch2-1pre/`；本条证据 `.state/batch2-20261127/1/`（`before.json`、`before-targeted.log`、`scope.json`、`remaining-pins.json`、`closeout.json`、`route-catalog.json`、`rollback.json`）。先备存候选 `rejected/validate_round8_ledger.py` 并与 R8 实际运行留存的源码逐字节核对，再恢复测试。产品 12 个及测试 1 个合计 **13/13** 与本条开工快照逐字节相同，受保护成果不变。

### 授权范围内候选的完整 diff（已回滚，不是当前树差异）

```diff
--- B21-pre/.state/validate_round8_ledger.py
+++ B21-candidate/.state/validate_round8_ledger.py
@@ -361,10 +361,19 @@
         self.assertTrue(s.TASK_STATE['subgoal_ledger']['all_completed'])
         self.assertEqual(blocked['unmet']['subgoals'], [])
         self.assertEqual([item['id'] for item in blocked['unmet']['verification']], ['goal-1-readback'])
-        pending = s.call_tool('lab_command', action)['approval']
-        s._decide_approval({'approval_id': pending['id'], 'approved': True})
-        self.assertTrue(self.finish()['ok'])
-        self.assertTrue(s.TASK_STATE['completion_verification']['verified'])
+        self.assertFalse(s.TASK_STATE['completion_verification']['verified'])
+        approvals = deepcopy(s.TASK_STATE['approvals'])
+        with patch.object(s.LAB, 'execute', wraps=s.LAB.execute) as execute:
+            repair = s.call_tool('lab_command', action)
+            self.assertTrue(repair['stopped'])
+            self.assertFalse(repair.get('approval_required'))
+            self.assertNotIn('approval', repair)
+            self.assertTrue(self.finish()['stopped'])
+            execute.assert_not_called()
+        self.assertEqual(s.TASK_STATE['approvals'], approvals)
+        self.assertEqual(s.LAB.state['ssid'], 'controlled-regression')
+        self.assertEqual(s.TASK_STATE['status'], 'stopped')
+        self.assertTrue(s.TASK_STATE['retry_policy']['halted'])
 
     def test_user_revision_rebuilds_only_accepted_plan_with_history(self):
         self.start(scenario='wpa2', constraints={'adapter': 'mock'}, criteria=[CRITERIA[0], criterion('state.encryption', 'ccmp', 'read_lab_state')])
@@ -435,7 +444,10 @@
         before = ast.parse((Path('/home/hatch/workspace/intent-api-backup-20261122-r7done') / 'server.py').read_text())
         after = ast.parse((ROOT / 'server.py').read_text())
         functions = lambda tree: {node.name: ast.dump(node, include_attributes=False) for node in tree.body if isinstance(node, ast.FunctionDef)}
-        for name in ('_checkpoint', '_decide_approval', '_decision_gate', '_approval_assessment', '_guard_action'):
+        # algo2pre 冻结：PERSIST_LOCK 修补与已验的增量落盘均在此快照中。
+        self.assertEqual(hashlib.sha256(functions(after)['_checkpoint'].encode()).hexdigest(),
+                         '3b8f7f0b513df6bb07b9594bc289a162b314d6cc1f0d8e2558047fa617f685f1')
+        for name in ('_decide_approval', '_decision_gate', '_approval_assessment', '_guard_action'):
             self.assertEqual(functions(before)[name], functions(after)[name], name)
         defs = lambda tree: next(node.value for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TOOL_DEFS' for t in node.targets))
         self.assertEqual(ast.dump(defs(before)), ast.dump(defs(after)))
```

处置：未放宽另外两条 R7 AST 断言；第 1 条不保留，后续依赖项没有通过基线。
