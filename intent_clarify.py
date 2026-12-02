# -*- coding: utf-8 -*-
"""结构化意图的差异澄清；只在隔离副本中调用原模拟器，不发送设备命令。"""
from copy import deepcopy
import ipaddress
import re


def plan_error(plan):
    if not isinstance(plan, list):
        return "intent_plan 必须是结构化操作数组"
    for item in plan:
        if not isinstance(item, dict) or item.get("kind") not in ("acl_order", "route_map_order", "entity", "parameter"):
            return "intent_plan.kind 仅支持 acl_order/route_map_order/entity/parameter"
        kind = item["kind"]
        if kind == "parameter":
            if not isinstance(item.get("field"), str) or not item["field"]:
                return "parameter 须声明 field；value 缺省表示尚未给定"
        elif kind == "entity":
            if (not isinstance(item.get("reference"), str) or not item["reference"]
                    or item.get("entity_kind") not in ("device", "interface", "subnet") or not isinstance(item.get("catalog"), list)):
                return "entity 须含 reference、entity_kind 和实体 catalog"
            if any(not isinstance(entity, dict) for entity in item["catalog"]):
                return "catalog 每项必须是实体对象"
            if len({entity.get("id") for entity in item["catalog"] if isinstance(entity.get("id"), str)}) != len(item["catalog"]):
                return "catalog id 必须是非空且不重复的规范指代"
            for entity in item["catalog"]:
                if (not isinstance(entity, dict) or any(not isinstance(entity.get(key), str) or not entity[key] for key in ("id", "name"))
                        or not isinstance(entity.get("actions"), list)):
                    return "catalog 每项须含唯一指代 id、name 和原工具 actions"
                for action in entity["actions"]:
                    if (not isinstance(action, dict) or action.get("tool") != "lab_command"
                            or not isinstance(action.get("arguments"), dict)
                            or any(not isinstance(action["arguments"].get(key), str) for key in ("device", "command"))
                            or "interface" in action["arguments"] and not isinstance(action["arguments"]["interface"], str)):
                        return "实体落点只接受原 lab_command 的 device/command/interface"
        elif kind == "acl_order":
            rule = item.get("rule")
            if (not isinstance(rule, dict) or set(rule) - {"action", "protocol", "source", "source_wildcard", "destination", "destination_wildcard", "destination_port"}
                    or rule.get("action") not in ("permit", "deny")
                    or rule.get("protocol") not in ("ip", "tcp", "udp", "icmp")
                    or type(rule.get("destination_port", 0)) is not int or not 0 <= rule.get("destination_port", 0) <= 65535
                    or item.get("position") is not None and (type(item["position"]) is not int or item["position"] < 0)):
                return "acl_order 须含完整规则；position 只能是非负序号或缺省"
            for key in ("source", "source_wildcard", "destination", "destination_wildcard"):
                if not isinstance(rule.get(key), str) or not re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", rule[key]) or any(int(part) > 255 for part in rule[key].split(".")):
                    return "ACL 匹配地址和通配符必须是 IPv4"
        else:
            nodes = item.get("nodes")
            node = item.get("node")
            if (not isinstance(item.get("name"), str) or not item["name"] or not isinstance(nodes, list) or not nodes
                    or item.get("sequence") is not None and (type(item["sequence"]) is not int or item["sequence"] < 0)):
                return "route_map_order 须含 name、现有 nodes；sequence 只能是非负序号或缺省"
            for entry in [node] + nodes:
                if (not isinstance(entry, dict) or entry.get("action") not in ("permit", "deny")
                        or not isinstance(entry.get("prefixes"), list) or not entry["prefixes"]
                        or any(not isinstance(prefix, str) or not re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}/\d{1,2}", prefix)
                               or int(prefix.split("/")[1]) > 32 or any(int(part) > 255 for part in prefix.split("/")[0].split(".")) for prefix in entry["prefixes"])
                        or entry is not node and (type(entry.get("sequence")) is not int or entry["sequence"] < 0)):
                    return "route-map 节点须含 permit/deny、IPv4 精确前缀数组与现有 sequence"
            if len({entry["sequence"] for entry in nodes}) != len(nodes):
                return "现有 route-map sequence 不可重复"
    return None


def simulate(lab, actions):
    """候选配置作用于副本；只比较行为，不用序号/命中计数冒充行为差异。"""
    trial = lab.trial()
    patch = {}
    for action in actions:
        args = action["arguments"]
        description = trial.describe(args["device"], args["command"])
        if not description["ok"] or description["read_only"]:
            return {"supported": False, "error": description.get("error", "候选落点必须是写命令")}
        patch.update(description["patch"])
        trial.state.update(deepcopy(description["patch"]))
    values = trial._values()
    behavior = {}
    for field in ("acl_flows", "campus_acl_flows", "route_import_flows", "relay_flow", "wlan_flow", "nat_flows"):
        if field in values:
            flows = values[field] if field.endswith("flows") else {field: values[field]}
            for name, flow in flows.items():
                behavior[field + "." + name] = {key: value for key, value in flow.items()
                    if key in ("inbound_action", "outbound_action", "request_delivered", "reply_delivered", "delivered", "path", "return_path", "translated")}
    for field in ("business_available", "authentication_available", "route_import_filter_decisions", "route_import_no_leak"):
        if field in values:
            behavior[field] = values[field]
    return {"supported": True, "behavior": behavior, "patch": patch, "simulator": type(lab).__name__ + "._values", "source_level": "模拟"}


def detect(plan, lab, requirements, intent, common_actions, step_index, task_version, adapter_factory):
    points, assessments = [], []
    if not plan:
        return points, assessments
    if lab is None or lab.backend != "mock":
        return [], [{"status": "unsupported", "reason": "本块差异示例只支持已有 mock 模拟器；不将真机回读冒充模拟输入"}]
    baseline = lab.trial()
    for action in common_actions:
        if action["tool"] == "lab_command":
            description = baseline.describe(action["arguments"]["device"], action["arguments"]["command"])
            baseline.state.update(deepcopy(description["patch"]))
    for number, item in enumerate(plan, 1):
        kind, candidates, basis = item["kind"], [], {}
        if kind == "parameter":
            field = item["field"]
            if item.get("value") is not None or requirements.get(field) is not None:
                continue
            if field == "acl_allows_tcp" and re.search(r"\bacl\s+(permit|deny)\s+tcp\b", intent, re.I):
                continue
            if field == "direction" and re.search(r"\b(inbound|outbound)\b|入方向|出方向", intent, re.I):
                continue
            options = {}
            if field == "direction" and lab.scenario == "acl":
                for value in ("inbound", "outbound"):
                    actions = []
                    for direction in ("inbound", "outbound"):
                        command = ("" if direction == value else "undo ") + "traffic-filter " + direction + " acl 3000"
                        actions.append({"tool": "lab_command", "arguments": {"device": lab.device, "interface": lab.interface, "command": command}})
                    options[value] = actions
            else:
                for entry in lab._fixture["commands"]:
                    patch = entry.get("patch", {})
                    if set(patch) == {field}:
                        value = patch[field]
                        if isinstance(value, (str, bool, int)):
                            options[value] = [{"tool": "lab_command", "arguments": {"device": entry.get("device", lab.device),
                                "interface": entry.get("interface", lab.interface), "command": entry["command"]}}]
            if len(options) != 2:
                assessments.append({"status": "unsupported", "kind": kind, "field": field, "reason": "当前受限命令没有恰好两个可模拟取值；不擅自裁剪更多解释"})
                continue
            basis = {"missing": "value", "field": field, "available_values": sorted(options, key=str), "source": "结构化操作、requirements 与原 fixture patch"}
            for value in sorted(options, key=str):
                actions = options[value]
                result = simulate(baseline, actions)
                candidates.append({"landing": {field: value}, "actions": actions, "execution_supported": result["supported"], "simulation": result})
        elif kind == "entity":
            entities = {}
            for entity in item["catalog"]:
                if entity["name"] != item["reference"]:
                    continue
                targets = []
                for action in entity["actions"]:
                    args = action["arguments"]
                    description = baseline.describe(args["device"], args["command"])
                    if item["entity_kind"] == "device":
                        targets.append(args["device"])
                    elif item["entity_kind"] == "interface":
                        targets.append((args["device"], args.get("interface") or description["interface"] or ""))
                    else:
                        targets.extend((field, str(value)) for field, value in description["patch"].items()
                                       if any(token in field for token in ("prefix", "network", "wildcard")))
                entities[tuple(sorted(set(targets)))] = entity
            if len(entities) <= 1:
                continue
            if len(entities) != 2:
                assessments.append({"status": "unsupported", "kind": kind, "reason": "同名指代超过两个；保持原澄清，不截掉其他实体"})
                continue
            basis = {"reference": item["reference"], "entity_kind": item["entity_kind"], "distinct_ids": [entity["id"] for entity in entities.values()],
                     "canonical_targets": list(entities), "source": "catalog 同名匹配；原 CLI 的实际设备/接口或网段字段不同，不只相信模型提供的 id"}
            for entity in entities.values():
                result = simulate(baseline, entity["actions"])
                candidates.append({"landing": {"entity_id": entity["id"]}, "actions": entity["actions"],
                                   "execution_supported": result["supported"], "simulation": result})
        elif kind == "acl_order":
            if item.get("position") is not None:
                continue
            if lab.scenario != "acl":
                assessments.append({"status": "unsupported", "kind": kind, "reason": "ACL 顺序只复用已有 ACL3000 首条匹配矩阵"})
                continue
            rule = {**item["rule"], "destination_port": item["rule"].get("destination_port", 0)}
            original = baseline._values()["acl_rules"]
            matching = [entry for entry in original if {key: entry[key] for key in rule} == rule]
            existing = [entry for entry in original if entry not in matching]
            if not existing:
                continue
            early = max(0, min(entry["id"] for entry in existing) - 5)
            later = matching[0]["id"] if matching and matching[0]["id"] > early else max(entry["id"] for entry in existing) + 5
            basis = {"missing": "position", "rule": rule, "existing_order": [entry["id"] for entry in original], "source": "声明规则缺少位置、原 ACL 首条匹配结构"}
            for position in (early, later):
                trial = baseline.trial()
                trial.state["acl_shadow_permit"] = False
                rules = sorted(existing + [{**rule, "id": position}], key=lambda entry: entry["id"])
                trial._fixture = {**baseline._fixture, "rules": rules}
                command = "rule {id} {action} {protocol} source {source} {source_wildcard} destination {destination} {destination_wildcard}".format_map(
                    {**rule, "id": position, "destination_wildcard": "0" if rule["destination_wildcard"] == "0.0.0.0" else rule["destination_wildcard"]})
                if rule["destination_port"]:
                    command += " destination-port eq " + str(rule["destination_port"])
                actions = [{"tool": "lab_command", "arguments": {"device": lab.device, "interface": lab.interface, "command": command}}]
                result = simulate(trial, [])
                # 任意序号的反事实只在副本中存在；原受限 CLI 不支持就明示，不替换成另一条命令。
                executable = simulate(baseline, actions)
                supported = executable["supported"] and executable["behavior"] == result["behavior"]
                candidates.append({"landing": {"position": position, "rule": {**rule, "id": position}}, "actions": actions,
                    "execution_supported": supported, "simulation": result,
                    "execution_note": "原 CLI 可实现此落点" if supported else "仅顺序模拟；原受限 CLI 不支持此落点，选择后仍不发送"})
        else:
            if item.get("sequence") is not None:
                continue
            nodes, node = item["nodes"], item["node"]
            early = max(0, min(entry["sequence"] for entry in nodes) - 5)
            later = max(entry["sequence"] for entry in nodes) + 5
            prefixes = sorted({prefix for entry in [node] + nodes for prefix in entry["prefixes"]})
            basis = {"missing": "sequence", "name": item["name"], "existing_sequences": [entry["sequence"] for entry in nodes],
                     "source": "节点精确前缀匹配集合与缺省序列；翻译为原 ACL 首条匹配模拟"}
            for sequence in (early, later):
                trial = adapter_factory("acl")
                trial.state.update(acl_shadow_permit=False, acl_inbound_bound=True, acl_outbound_bound=False)
                trial._fixture["test_packets"] = {}
                for index, prefix in enumerate(prefixes, 1):
                    trial._fixture["test_packets"][prefix] = {"source": str(ipaddress.IPv4Address(index)), "destination": "192.168.150.10",
                        "protocol": "tcp", "destination_port": 443, "expected_action": "permit"}
                rules = []
                for entry in sorted(nodes + [{**node, "sequence": sequence}], key=lambda entry: entry["sequence"]):
                    for prefix in entry["prefixes"]:
                        rules.append({"id": len(rules) + 1000, "action": entry["action"], "protocol": "ip",
                            "source": trial._fixture["test_packets"][prefix]["source"], "source_wildcard": "0.0.0.0",
                            "destination": "0.0.0.0", "destination_wildcard": "255.255.255.255", "destination_port": 0})
                rules.append({"id": len(rules) + 1000, "action": "deny", "protocol": "ip", "source": "0.0.0.0", "source_wildcard": "255.255.255.255",
                              "destination": "0.0.0.0", "destination_wildcard": "255.255.255.255", "destination_port": 0})
                trial._fixture["rules"] = rules
                result = simulate(trial, [])
                result["translation"] = {"meaning": "每个精确前缀编码为一个独立探测源；原模拟器按节点顺序算 permit/deny，不声称路由传播或真实报文", "prefixes": prefixes}
                candidates.append({"landing": {"sequence": sequence, "nodes": sorted(nodes + [{**node, "sequence": sequence}], key=lambda entry: entry["sequence"])},
                    "actions": [], "execution_supported": False, "simulation": result,
                    "execution_note": "仅序列差异模拟；原工具没有任意 route-map 节点写入能力，选择后保持暂停"})
        if any(not candidate["simulation"]["supported"] for candidate in candidates):
            assessments.append({"status": "unsupported", "kind": kind, "reason": "候选动作不在原模拟器写范围", "candidates": candidates})
            continue
        before, after = (candidate["simulation"]["behavior"] for candidate in candidates)
        differences = [{"probe": key, "A": before.get(key), "B": after.get(key)} for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)]
        if not differences:
            assessments.append({"status": "equivalent", "kind": kind, "basis": basis, "reason": "两个候选在本次原探测矩阵中没有行为差异，不算歧义、不新增提问"})
            continue
        for label, candidate in zip(("A", "B"), candidates):
            candidate.update(id=label, label="候选 " + label)
        points.append({"id": "clarify-" + str(task_version) + "-" + str(step_index) + "-" + str(number), "kind": kind,
            "step_index": step_index, "task_version": task_version, "declaration": deepcopy(item), "basis": basis,
            "question": "请根据真实模拟差异选定 " + (item.get("reference") or item.get("field") or item.get("name") or "ACL 条目顺序"),
            "candidates": candidates, "differences": differences, "selected": None, "status": "pending",
            "evidence_scope": "当前结构化声明和已有模拟探测矩阵；不是全流量等价证明，eNSP 真机未验"})
    return points, assessments
