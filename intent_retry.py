# -*- coding: utf-8 -*-
"""窄动作的失败后重试策略；批准、执行与独立验证仍由原入口负责。"""
import time

MAX_RETRIES = 2
RULES = [
    "单个明确动作、单一影响面、幂等或可回读验证、失败不放大故障，才是窄动作。",
    "配置变更、多目标、组合执行、不可逆或影响面不明，都是宽动作；未列出的动作默认宽。",
    "新重试技能默认关闭，只能由人工 HTTP 入口逐个启用；关闭即零自动重试。",
    "同一动作与同一目标共享计数，不因参数、路径、步骤或措辞改变而重置；查询包装用自身开关、共享底层动作计数，多来源仍按宽动作。",
    "首次尝试之外最多重试两次；参数/路径须有实质变化，或先获得同目标的新鲜有效回读。",
    "参数拒绝、预演/批准等待、澄清、未达提交门控和成功记录的 B 分支不是执行失败；停止后 B 只记交接，不回读、不推进。",
    "成功采集到未达目标的状态不是采集失败；最终独立回读未过仍属于失败。",
]

# category 是默认类别；四个混合工具只有明确满足 narrow_when 才归窄。
ACTIONS = {
    "parse_intent": {"category": "narrow", "reason": "规则解析一份意图，不执行变更"},
    "generate_topology": {"category": "wide", "reason": "追加拓扑产物，重放会重复创建"},
    "run_tcp_session": {"category": "narrow", "reason": "单个本机回环会话，完整回显可验证，不改网络配置"},
    "radius_auth": {"category": "wide", "reason": "认证尝试可能累计失败并锁定账户"},
    "dictionary_attack": {"category": "wide", "reason": "多个候选认证尝试，可能扩大账户锁定效果"},
    "deploy_policy": {"category": "wide", "reason": "修改防御策略配置"},
    "run_wpa2_scenario": {"category": "wide", "reason": "重置、认证、字典和策略部署的组合动作"},
    "get_state": {"category": "narrow", "reason": "只读一份本地实验快照"},
    "push_ap_config": {"category": "wide", "reason": "整包、多命令配置发送"},
    "wait_for_ap": {"category": "narrow", "reason": "探测单个 AP 控制台，内部轮询仍受原预算"},
    "open_in_ensp": {"category": "wide", "reason": "写工程文件并启动外部进程，非幂等"},
    "read_ap_status": {"category": "narrow", "reason": "回读单个 AP 的配置与控制台可达性"},
    "check_bridge": {"category": "wide", "reason": "默认探测 AP1 与 Server1 两个目标"},
    "start_task": {"category": "wide", "reason": "整体替换任务、环境、观测与计划"},
    "get_task_state": {"category": "narrow", "reason": "只读一个任务的权威记录"},
    "record_task_step": {"category": "wide", "reason": "修改步骤、分支与账本，可能推进主干"},
    "finish_task": {"category": "wide", "reason": "整任务多判据核验并改变完成状态"},
    "preview_action": {"category": "narrow", "reason": "预演一个候选，不执行候选写动作"},
    "diagnose_task": {"category": "wide", "reason": "可包含多个诊断检查", "narrow_when": "仅一个检查，且回读来源只有一个目标"},
    "restore_task": {"category": "wide", "reason": "整体替换任务与环境状态"},
    "recheck_task": {"category": "wide", "reason": "遍历全部步骤判据并修改漂移状态"},
    "assess_capabilities": {"category": "narrow", "reason": "核对一个场景的能力，不执行变更"},
    "read_lab_state": {"category": "wide", "reason": "可遍历多个设备", "narrow_when": "所选适配器只有一个设备"},
    "lab_command": {"category": "wide", "reason": "包含配置写命令", "narrow_when": "已收录、单设备、read_only=true 的单条 CLI"},
    "recover_action": {"category": "narrow", "reason": "核对一个批准的效果，不重发写操作；保留原人工停止语义"},
    "stop_task": {"category": "narrow", "reason": "单次安全停止；停止结果不是执行失败"},
    "inject_challenge": {"category": "wide", "reason": "重置正确基线并注入一个或多个故障"},
    "export_trace": {"category": "narrow", "reason": "只读导出一个已完成任务"},
    "query_state": {"category": "wide", "reason": "可包含多来源、多目标", "narrow_when": "只有一个单目标只读来源；查询保持原隔离语义"},
    "plan_convergence": {"category": "narrow", "reason": "TCP/WPA2 单目标回读生成差量候选，不执行候选"},
    "replan_task": {"category": "wide", "reason": "修改受影响的多步计划与判据"},
    "annotate_decision_points": {"category": "wide", "reason": "写入多步操作、批准点与澄清结构"},
}
DEFAULT_ENABLED = {name: False for name, rule in ACTIONS.items()
                   if rule["category"] == "narrow" or "narrow_when" in rule}


def new_state(enabled=None):
    return {"schema_version": 1, "enabled": {**DEFAULT_ENABLED, **(enabled or {})},
            "problems": {}, "events": [], "readbacks": {}, "sequence": 0, "halted": False,
            "counts": {"automatic_retries": 0, "blind_replays_blocked": 0, "handoffs": 0}}


def describe(name, args, task, lab, readonly_cli=False):
    """参数已经过原工具边界校验；只确定类别、稳定目标和实际执行参数。"""
    category = ACTIONS.get(name, {"category": "wide"})["category"]
    target = task["id"] or "未开工任务"
    signature = dict(args)
    devices = lab.devices if lab else []
    if name == "run_tcp_session":
        target = "本机TCP回环"
        messages = (list(args["messages"]) if args.get("messages") is not None else
                    [f"Hello, TCP! message-{i + 1}" for i in range(max(1, min(10, args.get("count", 5))))])
        signature = {"messages": messages or [f"Hello, TCP! message-{i + 1}" for i in range(5)]}
    elif name == "parse_intent":
        target = "当前意图"
    elif name == "get_state":
        target = "本地实验"
    elif name in ("wait_for_ap", "read_ap_status", "push_ap_config", "check_bridge"):
        target = "AP1,Server1" if name == "check_bridge" else "AP1"
        if name == "wait_for_ap":
            signature = {"timeout_s": max(10, min(120, args.get("timeout_s") or 60))}
    elif name in ("read_lab_state", "plan_convergence"):
        target = ",".join(sorted(devices)) or "未选择设备"
        if name == "read_lab_state" and len(devices) == 1:
            category = "narrow"
        if name == "plan_convergence":
            signature = {"target_state": args.get("target_state", {}), "preserve": args.get("preserve", {})}
    elif name == "lab_command":
        target = args["device"]
        category = "narrow" if readonly_cli else "wide"
        signature = {"device": target, "command": " ".join(args["command"].split()).lower()}
    elif name in ("radius_auth", "dictionary_attack"):
        target = args["username"]
    elif name in ("generate_topology", "assess_capabilities"):
        target = args["scenario"]
    elif name == "recover_action":
        target = args["approval_id"]
    elif name == "preview_action":
        target = args["tool"] + ":" + str(args["arguments"].get("device", args["arguments"].get("username", "AP1")))
    elif name == "diagnose_task":
        target = ",".join(sorted(devices)) or "本地实验"
        signature = {"check_id": args["check_id"], "following_check_ids": args.get("following_check_ids") or []}
        index = task["current_step"]
        if index is not None and not args.get("following_check_ids"):
            checks = task["steps"][index - 1]["diagnostics"]["checks"]
            check = next((item for item in checks if item["id"] == args["check_id"]), None)
            if check:
                if check["tool"] == "read_ap_status":
                    target = "AP1"
                elif check["tool"] == "check_bridge":
                    target = "AP1,Server1"
                if check["tool"] != "check_bridge" and (check["tool"] != "read_lab_state" or len(devices) == 1):
                    category = "narrow"
    elif name == "query_state" and len(args["reads"]) == 1:
        read = args["reads"][0]
        if read["tool"] != "check_bridge" and (read["tool"] != "read_lab_state" or len(devices) == 1):
            category = "narrow"
        target = read["tool"] + ":" + str(read.get("arguments", {}).get("device", ",".join(sorted(devices))))
    return {"action": name, "target": target, "category": category, "arguments": signature}


def _halt(state, problem, reason):
    state["halted"] = True
    state["counts"]["handoffs"] += 1
    handoff = {"action": problem["action"], "target": problem["target"], "category": problem["category"],
               "attempts": problem["attempts"], "automatic_retries": problem["retries"],
               "last_error": problem["last_error"], "reason": reason,
               "suggested_human_action": "人工核对目标、连接与最后错误，补采有效回读后决定是否重新开工；不自动重放，未知发送效果须先只读恢复。"}
    state["handoff"] = handoff
    state["sequence"] += 1
    state["events"].append({"event": "handoff", "sequence": state["sequence"], "at": time.time(), **handoff})
    return handoff


def before(state, action):
    key = action["action"] + ":" + action["target"]
    problem = state["problems"].get(key)
    ticket = {**action, "key": key, "problem": problem if problem and not problem["resolved"] else None}
    if ticket["problem"] is None:
        return ticket
    switch = action.get("switch", action["action"])
    enabled = state["enabled"].get(switch, False)
    if action["category"] != "narrow" or not enabled or problem["retries"] >= MAX_RETRIES:
        ticket["blocked"] = _halt(state, problem, "本动作重试关闭或不再是窄动作，或已达到两次重试上限")
        return ticket
    previous, current = problem["arguments"], action["arguments"]
    changes = {key: {"before": previous.get(key), "after": current.get(key)} for key in previous.keys() | current.keys()
               if key not in previous or key not in current or previous[key] != current[key]}
    readback = state["readbacks"].get(action["target"])
    fresh = readback and readback["sequence"] > problem["last_failure_sequence"]
    if not changes and not fresh:
        state["counts"]["blind_replays_blocked"] += 1
        state["sequence"] += 1
        state["events"].append({"event": "blind_replay_blocked", "sequence": state["sequence"], "at": time.time(),
                                "action": action["action"], "target": action["target"], "attempts": problem["attempts"]})
        ticket["blocked"] = _halt(state, problem, "原样盲重放被拦：没有实质参数/路径变化，也没有同目标的新鲜有效回读")
        return ticket
    ticket["previous_arguments"] = previous
    problem.update(attempts=problem["attempts"] + 1, retries=problem["retries"] + 1,
                   arguments=current, category=action["category"])
    state["counts"]["automatic_retries"] += 1
    state["sequence"] += 1
    event = {"event": "automatic_retry", "sequence": state["sequence"], "at": time.time(),
             "action": action["action"], "target": action["target"], "attempt": problem["attempts"],
             "retry_number": problem["retries"], "enabled": enabled, "switch": switch, "category": action["category"],
             "difference": {"parameter_changes": changes, "readback": readback if fresh else None}, "result": "pending"}
    state["events"].append(event)
    ticket["event"] = event
    return ticket


def after(state, ticket, failed, error=None, readback=False, executed=True):
    problem, event = ticket["problem"], ticket.get("event")
    switch = ticket.get("switch", ticket["action"])
    enabled = state["enabled"].get(switch, False)
    if not executed:
        if event:
            problem.update(attempts=problem["attempts"] - 1, retries=problem["retries"] - 1,
                           arguments=ticket["previous_arguments"])
            state["counts"]["automatic_retries"] -= 1
            event.update(event="retry_not_executed", result="not_executed", error=error)
        return {"event": event} if event else None
    if event:
        event.update(result="failed" if failed else "succeeded", error=error)
    if failed:
        if problem is None:
            problem = {key: ticket[key] for key in ("action", "target", "category", "arguments")}
            problem.update(attempts=1, retries=0, resolved=False)
            state["problems"][ticket["key"]] = problem
            state["sequence"] += 1
            event = {"event": "initial_failure", "sequence": state["sequence"], "at": time.time(),
                     "action": ticket["action"], "target": ticket["target"], "category": ticket["category"],
                     "enabled": enabled, "switch": switch, "attempt": 1,
                     "retry_number": 0, "result": "failed", "error": error}
            state["events"].append(event)
        problem.update(last_error=error, last_failure_sequence=state["sequence"])
        if ticket["category"] != "narrow" or not enabled or problem["retries"] >= MAX_RETRIES:
            reason = "窄动作第三次尝试仍失败，两次重试已耗尽" if problem["retries"] >= MAX_RETRIES else "宽动作或关闭的窄动作首次失败，零自动重试"
            return {"event": event, "handoff": _halt(state, problem, reason)}
    elif problem:
        problem["resolved"] = True
    if not failed and readback and any(not item["resolved"] and item["target"] == ticket["target"] for item in state["problems"].values()):
        state["sequence"] += 1
        state["readbacks"][ticket["target"]] = {"action": ticket["action"], "sequence": state["sequence"], "at": time.time()}
        return {"event": event, "readback": state["readbacks"][ticket["target"]]}
    return {"event": event} if event else None
