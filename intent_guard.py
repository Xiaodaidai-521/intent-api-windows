# -*- coding: utf-8 -*-
"""工具边界的数据类型、秘密引用和可展示的教学依据（不作智能体决策）。"""
import hashlib
import json
import re
import secrets


class SecretVault:
    """进程内凭据。检查点/模型只使用引用；重启后需由用户重新提供秘密。"""

    def __init__(self, values=None):
        self.values = dict(values or {})
        self.versions = {ref: secrets.token_hex(8) for ref in self.values}

    def put(self, ref, value):
        if not isinstance(ref, str) or not re.fullmatch(r"secret:[\w.:-]+", ref):
            raise ValueError("secret_ref 必须是 secret: 开头的引用")
        if not isinstance(value, str) or not value:
            raise ValueError("秘密必须是非空字符串，由用户在本机密码框输入")
        if self.values.get(ref) != value:
            self.versions[ref] = secrets.token_hex(8)
        self.values[ref] = value
        return ref

    def reference(self, value):
        if value.startswith("secret:"):
            return value
        for ref, stored in self.values.items():
            if stored == value:
                return ref
        ref = "secret:input-" + secrets.token_hex(8)
        return self.put(ref, value)

    def resolve(self, ref):
        if ref not in self.values:
            raise ValueError("凭据引用不可用，请用户在本机重新提供：" + ref)
        return self.values[ref]

    def redact(self, value):
        if isinstance(value, dict):
            return {k: (self.reference(v) if k in {"password", "psk", "shared_key"}
                        and isinstance(v, str) and v else "***" if k in {"api_key", "secret_value", "candidate"}
                        else self.redact(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [self.redact(item) for item in value]
        if isinstance(value, str):
            for secret in self.values.values():
                if secret in value:
                    break
            else:
                return value
            for ref, secret in sorted(self.values.items(), key=lambda item: len(item[1]), reverse=True):
                if secret:
                    value = value.replace(secret, ref)
        return value


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def specification_parameters(command="", patch=None, interface=None):
    """提取已有规格信号；保留字段角色，不把不同用途的地址混成一个允许集合。"""
    ip = r"(?:\d{1,3}\.){3}\d{1,3}"
    port = r"(?:GigabitEthernet|Ethernet|Eth-Trunk|Vlanif|Wlan-Radio|Management)\d+(?:/\d+)*"
    entries = list((patch or {}).items())
    if interface is not None:
        entries.append(("interface", interface))
    supplied = len(entries)
    for match in re.finditer(r"\b([a-zA-Z_][\w.]*)\s*[=:：]\s*[\"']?(" + port + r"|\d[\d./]*)", command, re.I):
        field, value = match.groups()
        entries.append((field.removeprefix("requirements.").removeprefix("state."), value))
    # undo 的操作数是被移除的旧值，规格比对使用 patch 的结果值，不能误拦清理错误配置。
    if not re.match(r"\s*undo\b", command, re.I):
        patterns = [("ip_address", r"\bip(?:v4)?\s+address\s+(" + ip + r")"),
                    ("router_id", r"\brouter[-_\s]*id\s*[=:：]?\s*(" + ip + r")"),
                    ("as_number", r"\b(?:bgp|as-number|local-as|AS(?:号)?)\s*[=:：]?\s*(\d+)"),
                    ("area", r"\barea\s*[=:：]?\s*(" + ip + r"|\d+)"),
                    ("gateway", r"(?:\bgateway-list|网关)\s*[=:：]?\s*(" + ip + r")"),
                    ("dns", r"\bdns(?:-list)?\s*[=:：]?\s*(" + ip + r")"),
                    ("server_ip", r"\b(?:server-ip|radius-server\s+authentication)\s+(" + ip + r")"),
                    ("interface", r"(?:\binterface|业务口|接口名|接口)\s*[=:：]?\s*(" + port + r")")]
        for field, pattern in patterns:
            entries.extend((field, match[1]) for match in re.finditer(pattern, command, re.I))
        for match in re.finditer(r"\b(network|route-static|abr-summary)\s+(" + ip + r")(?:/(\d{1,2})|\s+(?:mask\s+)?(" + ip + r"))", command, re.I):
            role, address, length, mask = match.groups()
            length = int(length) if length is not None else sum(int(part).bit_count() for part in mask.split("."))
            entries.append(("route_destination" if role.lower() == "route-static" else "prefix", address + "/" + str(length)))
        address = re.search(r"\bip(?:v4)?\s+address\s+" + ip + r"(?:/(\d{1,2})|\s+(" + ip + r"|\d{1,2}))", command, re.I)
        if address:
            length = address[1] or address[2]
            entries.append(("prefix_length", sum(int(part).bit_count() for part in length.split(".")) if "." in length else int(length)))
        route = re.search(r"\broute-static\s+" + ip + r"\s+(?:" + ip + r"|\d+)\s+(?:" + port + r"\s+)?(" + ip + r")", command, re.I)
        if route:
            family = next((field.removesuffix("_route_present") for field in (patch or {}) if field.endswith("_route_present")), None)
            entries.append((family + "_next_hop" if family else "next_hop", route[1]))
    result, covered_kinds = [], set()
    for position, (field, value) in enumerate(entries):
        kind, normalized, aliases = None, value, {field}
        if re.search(r"(?:^|_)(?:as|asn|as_number|local_as)(?:_|$)", field, re.I) and re.fullmatch(r"\d+", str(value)):
            kind, normalized = "as_number", int(value)
            aliases.update(("as_number", "as", "asn", "local_as"))
        elif re.search(r"(?:^|_)area(?:_|$)", field, re.I) and re.fullmatch(ip + r"|\d+", str(value)):
            kind = "area"
            normalized = sum(int(part) << (8 * (3 - index)) for index, part in enumerate(value.split("."))) if isinstance(value, str) and "." in value else int(value)
            aliases.update(("area", "ospf_area"))
        elif (field in ("interface", "interface_name", "allowed_interfaces") or re.search(r"(?:^|_)interface(?:_|$)", field)) and (
                isinstance(value, str) and re.fullmatch(port, value, re.I) or isinstance(value, list) and all(isinstance(item, str) and re.fullmatch(port, item, re.I) for item in value)):
            kind = "interface"
            aliases.update(("interface", "interface_name"))
            normalized = [item.lower() for item in value] if isinstance(value, list) else value.lower()
        elif isinstance(value, str) and re.fullmatch(ip + r"/\d{1,2}", value):
            kind = "prefix"
            aliases.update(("prefix", "network", "ip_prefix"))
        elif re.search(r"(?:^|_)prefix(?:_|$)", field) and re.fullmatch(r"\d+", str(value)):
            kind, normalized = "prefix_length", int(value)
            aliases.update(("prefix_length", "prefix"))
        elif isinstance(value, str) and re.fullmatch(ip, value) or isinstance(value, list) and value and all(isinstance(item, str) and re.fullmatch(ip, item) for item in value):
            kind = "router_id" if re.search(r"router_id", field) else "ip_address"
            role = next((role for role in ("router_id", "gateway", "dns", "next_hop", "server_ip", "virtual_ip") if role in field), None)
            aliases.add(role or ("virtual_ip" if "vips" in field else "ip_address"))
        if kind is None:
            continue
        if position < supplied:
            covered_kinds.add(kind)
        elif kind in covered_kinds:
            continue
        entry = {"parameter": field, "kind": kind, "value": value, "normalized": normalized, "aliases": sorted(aliases)}
        if entry not in result:
            result.append(entry)
    return result


# 可成为判据的事实白名单。描述/CLI 原文只是附件，不拥有控制字段。
RESULT_FIELDS = {
    "parse_intent": {"type": str, "scenario": str, "parsed": dict, "plan": list,
                     "complete": bool, "missing": list, "engine": str},
    "generate_topology": {"scenario": str, "ssid": str, "nodes": list, "links": list, "ensp_file": str},
    "run_tcp_session": {"messages": list, "summary": dict, "server_received": list, "all_ok": bool},
    "radius_auth": {"result": str, "user": str, "fails": int, "locked_now": bool},
    "dictionary_attack": {"found": bool, "user": str, "password": str, "tries": list},
    "deploy_policy": {"deployed": bool, "policy": dict},
    "push_ap_config": {"ok": bool, "host": str, "port": int, "sent": int, "errors": list, "log": list,
                       "recovered": bool},
    "wait_for_ap": {"detected": bool, "waited_s": (int, float), "probes": int, "detect_rounds": int},
    "read_ap_status": {"reachable": bool, "config_written": bool, "configuration": str,
                       "evidence": str},
    "check_bridge": {"targets": dict, "bridge_ok": bool},
    "lab_command": {"ok": bool, "device": str, "command": str, "read_only": bool, "facts": dict, "no_change": bool},
    "read_lab_state": {"backend": str, "source_level": str, "device": str, "state": dict,
                       "business_available": bool, "authentication_available": bool, "vlan_forwarding_available": bool,
                       "routing_forwarding_available": bool, "dhcp_service_available": bool,
                       "stp_forwarding_available": bool, "ethtrunk_forwarding_available": bool,
                       "vrrp_forwarding_available": bool, "ospf_forwarding_available": bool, "ospf_multi_forwarding_available": bool,
                       "route_import_forwarding_available": bool, "route_import_no_leak": bool,
                       "acl_forwarding_available": bool, "acl_policy_enforced": bool,
                       "nat_forwarding_available": bool, "nat_scope_enforced": bool,
                       "port_security_legitimate_available": bool, "port_security_enforced": bool,
                       "wlan_business_available": bool, "dhcp_relay_available": bool, "campus_business_available": bool, "configuration": str},
    "run_wpa2_scenario": {"lines": list, "state": dict},
    "inject_challenge": {"ok": bool, "faults": list},
    "apply_recovery": {"ok": bool, "recovered": bool, "fields": list},
}


LAB_STATE_FIELDS = {
    "interface_up": bool, "vlan_match": bool, "acl_allows_tcp": bool,
    "ssid": str, "authentication": str, "encryption": str, "secret_ref": str,
    "credential_ready": bool, "management_configuration": (str, dict),
    "other_experiments": (str, dict), "business_available": bool,
    "authentication_available": bool, "vlan_id": int, "icmp_reachable": bool,
    "vlans": list, "access_mode": str, "access_vlan": int, "department20_mode": str,
    "department20_vlan": int, "trunk_mode": str, "trunk_vlans": list, "peer_vlans": list,
    "peer_trunk_mode": str, "peer_trunk_vlans": list, "peer_access10_vlan": int, "peer_access20_vlan": int,
    "frame_filter_allows": bool, "vlan10_delivered": bool, "vlan20_delivered": bool,
    "cross_vlan_isolated": bool, "vlan_forwarding_available": bool,
    "route_destination": str, "wrong_route_present": bool, "wrong_next_hop": str, "wrong_preference": int,
    "primary_route_present": bool, "primary_next_hop": str, "primary_preference": int,
    "backup_route_present": bool, "backup_next_hop": str, "backup_preference": int,
    "primary_link_up": bool, "backup_link_up": bool, "peer_return_ready": bool,
    "primary_forwarding_allows": bool, "backup_forwarding_allows": bool,
    "normal_active_path": str, "normal_delivered": bool, "failover_active_path": str,
    "failover_delivered": bool, "routing_forwarding_available": bool,
    "dhcp_enabled": bool, "pool_name": str, "pool_network": str, "pool_range_blocked": bool,
    "pool_first_host": int, "pool_last_host": int, "pool_gateway": str, "pool_dns": str,
    "pool_lease_hours": int, "dhcp_select": str, "lan_network": str, "lan_gateway": str, "dns_server": str,
    "client_link_up": bool, "dhcp_discover_allowed": bool, "dhcp_ack_allowed": bool,
    "gateway_forwarding_allows": bool, "dns_service_available": bool, "lease_status": str,
    "leased_address": str, "leased_prefix": int, "leased_gateway": str, "leased_dns": str,
    "leased_hours": int, "gateway_reachable": bool, "dns_resolved": bool, "dhcp_service_available": bool,
    "stp_mode": str, "stp_priority": int, "stp_direct_cost": int, "stp_backup_enabled": bool,
    "stp_peer_priorities": dict, "stp_peer_modes": dict, "stp_direct_link_up": bool,
    "stp_direct_forwarding_allows": bool, "stp_backup_forwarding_allows": bool,
    "stp_root_bridge": str, "stp_root_cost": int, "stp_port_roles": dict, "stp_port_states": dict,
    "stp_loop_free": bool, "stp_normal_delivered": bool,
    "stp_failover_root_bridge": str, "stp_failover_root_cost": int,
    "stp_failover_roles": dict, "stp_failover_states": dict,
    "stp_failover_loop_free": bool, "stp_failover_delivered": bool,
    "stp_failover_transition": list, "stp_forwarding_available": bool,
    "ethtrunk_mode": str, "ethtrunk_vlans": list, "ethtrunk_member2_group": int,
    "ethtrunk_member1_group": int, "ethtrunk_peer_mode": str, "ethtrunk_peer_members": dict,
    "ethtrunk_peer_vlans": list, "ethtrunk_links_up": dict, "ethtrunk_member_vlans": dict,
    "ethtrunk_vlan_consistent": bool, "ethtrunk_member1_forwarding_allows": bool,
    "ethtrunk_member2_forwarding_allows": bool,
    "ethtrunk_normal_members": list, "ethtrunk_normal_capacity_mbps": int,
    "ethtrunk_normal_flows": dict, "ethtrunk_normal_delivered": bool,
    "ethtrunk_ge1_down_members": list, "ethtrunk_ge1_down_capacity_mbps": int,
    "ethtrunk_ge1_down_flows": dict, "ethtrunk_ge1_down_delivered": bool,
    "ethtrunk_ge2_down_members": list, "ethtrunk_ge2_down_capacity_mbps": int,
    "ethtrunk_ge2_down_flows": dict, "ethtrunk_ge2_down_delivered": bool,
    "ethtrunk_forwarding_available": bool,
    "vrrp_priority": int, "vrrp_wrong_vip_present": bool, "vrrp_preempt": bool,
    "vrrp_vrid": int, "vrrp_peer_vrid": int, "vrrp_peer_priority": int,
    "vrrp_virtual_ips": list, "vrrp_peer_virtual_ips": list, "vrrp_peer_preempt": bool,
    "vrrp_vip_consistent": bool, "vrrp_links_up": dict, "vrrp_client_gateway": str,
    "vrrp_client_link_up": bool, "vrrp_r1_forwarding_allows": bool, "vrrp_r2_forwarding_allows": bool,
    "vrrp_normal_roles": dict, "vrrp_normal_vip_owners": list,
    "vrrp_normal_active_gateway": str, "vrrp_normal_delivered": bool,
    "vrrp_failover_roles": dict, "vrrp_failover_vip_owners": list,
    "vrrp_failover_active_gateway": str, "vrrp_failover_delivered": bool,
    "vrrp_recovery_roles": dict, "vrrp_recovery_vip_owners": list,
    "vrrp_recovery_active_gateway": str, "vrrp_recovery_delivered": bool,
    "vrrp_owner_transition": list, "vrrp_forwarding_available": bool,
    "ospf_router_id": str, "ospf_ge2_area": int, "ospf_ge1_network_type": str,
    "ospf_peer_router_ids": dict, "ospf_router_ids": dict, "ospf_router_ids_unique": bool,
    "ospf_interface_areas": dict, "ospf_network_types": dict, "ospf_neighbors": dict, "ospf_all_full": bool,
    "ospf_links_up": dict, "ospf_db_exchange_ready": dict, "ospf_forwarding_allows": dict,
    "ospf_lan_links_up": dict, "ospf_lan_advertised": dict,
    "ospf_lsdb_router_ids": dict, "ospf_lsdb_prefixes": dict, "ospf_lsdb_synced": bool,
    "ospf_routes": dict, "ospf_flows": dict, "ospf_forwarding_available": bool,
    "ospf_multi_ge1_area": int, "ospf_multi_ge2_area": int, "ospf_multi_summary_enabled": bool,
    "ospf_multi_router_ids": dict, "ospf_multi_interface_areas": dict, "ospf_multi_abr_roles": dict,
    "ospf_multi_neighbors": dict, "ospf_multi_all_full": bool, "ospf_multi_backbone_connected": bool,
    "ospf_multi_links_up": dict, "ospf_multi_db_exchange_ready": dict, "ospf_multi_forwarding_allows": dict,
    "ospf_multi_lan_links_up": dict, "ospf_multi_lan_advertised": dict,
    "ospf_multi_type1_lsdb": dict, "ospf_multi_type3_lsdb": dict, "ospf_multi_routes": dict,
    "ospf_multi_flows": dict, "ospf_multi_forwarding_available": bool,
    "route_import_enabled": bool, "route_import_policy_bound": bool, "route_import_policy_action": str,
    "route_import_metric": int, "route_import_type": str, "route_import_peer": dict,
    "route_import_links_up": dict, "route_import_db_exchange_ready": dict, "route_import_internal_costs": dict,
    "route_import_static_present": dict, "route_import_forwarding_allows": dict,
    "route_import_return_ready": bool, "route_import_client_advertised": bool, "route_import_client_up": bool,
    "route_import_services_up": dict, "route_import_asbr_roles": dict, "route_import_neighbors": dict,
    "route_import_source_routes": dict, "route_import_filter_decisions": dict, "route_import_type5_lsdb": dict,
    "route_import_candidates": list, "route_import_routes": list, "route_import_leaked_prefixes": dict,
    "route_import_flows": dict, "route_import_forwarding_available": bool, "route_import_no_leak": bool,
    "acl_shadow_permit": bool, "acl_source_wildcard": str, "acl_inbound_bound": bool, "acl_outbound_bound": bool,
    "acl_links_up": dict, "acl_request_forwarding": bool, "acl_reply_forwarding": bool, "acl_receivers_ready": bool,
    "acl_rules": list, "acl_bindings": dict, "acl_rule_hits": dict, "acl_flows": dict,
    "acl_forwarding_available": bool, "acl_policy_enforced": bool,
    "nat_acl_prefix": str, "nat_wan_bound": bool, "nat_other_bound": bool, "nat_tcp_aging_s": int,
    "nat_links_up": dict, "nat_request_forwarding": bool, "nat_reply_forwarding": bool, "nat_receivers_ready": bool,
    "nat_upstream_return_route": bool, "nat_lan_return_ready": bool,
    "nat_acl_matches": dict, "nat_bindings": dict, "nat_created_sessions": list, "nat_sessions": list,
    "nat_expired_sessions": list, "nat_flows": dict, "nat_unsolicited_reply": dict,
    "nat_forwarding_available": bool, "nat_scope_enforced": bool,
    "ps_enabled": bool, "ps_static_mac": str, "ps_max_mac": int, "ps_violation_action": str,
    "ps_access_up": bool, "ps_uplink_up": bool, "ps_forwarding": bool, "ps_receiver_ready": bool, "ps_reply_ready": bool,
    "ps_secure_macs": list, "ps_frames": dict, "ps_port_state": str, "ps_counters": dict,
    "port_security_legitimate_available": bool, "port_security_enforced": bool,
    "wlan_ap_authorized": bool, "wlan_ssid_enabled": bool, "wlan_radio_enabled": bool,
    "wlan_cipher": str, "wlan_psk_ref": str, "wlan_ac_vlans": list, "wlan_ap_vlans": list,
    "wlan_control_up": bool, "wlan_ap_uplink_up": bool, "wlan_client_ready": bool,
    "wlan_dhcp_server_up": bool, "wlan_dhcp_ack_allowed": bool, "wlan_service_up": bool, "wlan_return_ready": bool,
    "wlan_ap_state": str, "wlan_ssid_visible": bool, "wlan_association": str, "wlan_authentication": str,
    "wlan_vlan_passes": bool, "wlan_address_state": str, "wlan_lease": dict, "wlan_flow": dict,
    "wlan_business_available": bool,
    "relay_client_enabled": bool, "relay_uplink_enabled": bool, "relay_server": str,
    "relay_pool_network": str, "relay_pool_gateway": str,
    "relay_client_up": bool, "relay_transport_up": bool, "relay_request_allowed": bool,
    "relay_server_up": bool, "relay_pool_free": bool, "relay_server_return_ready": bool,
    "relay_offer_allowed": bool, "relay_ack_allowed": bool, "relay_service_up": bool,
    "relay_service_forwarding": bool, "relay_service_return_ready": bool,
    "relay_giaddr": str, "relay_request_received": bool, "relay_selected_pool": str,
    "relay_offer_returned": bool, "relay_ack_delivered": bool, "relay_lease": dict, "relay_flow": dict,
    "dhcp_relay_available": bool,
    "campus_access_vlan": int, "campus_trunk_vlans": list, "campus_default_route": bool,
    "campus_acl_inbound": bool, "campus_acl_outbound": bool, "campus_nat_prefix": str, "campus_nat_bound": bool,
    "campus_access_up": bool, "campus_trunk_up": bool, "campus_wan_up": bool, "campus_wan_forwarding": bool,
    "campus_external_up": bool, "campus_external_return_ready": bool, "campus_nat_state_ready": bool,
    "campus_vlan_passes": bool, "campus_routes": list, "campus_nat_sessions": list,
    "campus_internet_flow": dict, "campus_acl_flows": dict, "campus_acl_policy_enforced": bool,
    "campus_business_available": bool,
}


def normalize_result(name, result, vault):
    """外部/设备结果在此入口一次类型化；未知、截断和缺字段不能成为成功事实。"""
    if not isinstance(result, dict):
        return {"ok": False, "evidence_errors": ["工具输出不是对象"],
                "raw_attachment": vault.redact(str(result)), "_trust": "data_only"}
    if name not in RESULT_FIELDS:
        return vault.redact(result)
    fields = RESULT_FIELDS[name]
    data, errors = {}, []
    for key, expected_type in fields.items():
        if key in result:
            types = expected_type if isinstance(expected_type, tuple) else (expected_type,)
            if type(result[key]) in types:
                data[key] = result[key]
            else:
                errors.append(key + " 类型未知")
    if name == "radius_auth" and data.get("result") not in ("Access-Accept", "Access-Reject", "Locked", "UnknownUser"):
        data.pop("result", None)
        errors.append("认证结果缺失或为未知枚举")
    if name == "run_tcp_session" and data.get("all_ok") is True:
        messages, summary = data.get("messages", []), data.get("summary", {})
        if (not messages or type(summary.get("count")) is not int or summary["count"] != len(messages)
                or any(not isinstance(m, dict) or m.get("ok") is not True
                       or not isinstance(m.get("send"), str) or m.get("send") != m.get("recv") for m in messages)):
            data.pop("all_ok", None)
            errors.append("TCP 业务证据缺少完整消息/回显/计数")
    if name in ("lab_command", "read_lab_state"):
        state_key = "facts" if name == "lab_command" else "state"
        typed = {}
        for key, value in data.get(state_key, {}).items():
            expected_type = LAB_STATE_FIELDS.get(key)
            if expected_type is not None and type(value) in (expected_type if isinstance(expected_type, tuple) else (expected_type,)):
                typed[key] = value
            elif expected_type is not None:
                errors.append(key + " 类型未知")
        for field, choices in (
                ("relay_server", ("", "10.20.0.2", "10.20.0.99")),
                ("relay_pool_network", ("192.168.190.0/24", "192.168.191.0/24")),
                ("relay_pool_gateway", ("192.168.190.1", "192.168.190.254")),
                ("relay_giaddr", ("", "192.168.190.1")),
                ("relay_selected_pool", ("", "CLIENT190", "SERVER"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 为未知中继观测")
        if "relay_lease" in typed and typed["relay_lease"]:
            lease = typed["relay_lease"]
            if (set(lease) != {"address", "prefix", "gateway", "dns", "hours"}
                    or lease.get("address") != "192.168.190.100" or lease.get("dns") != "10.20.0.53"
                    or lease.get("gateway") not in ("192.168.190.1", "192.168.190.254")
                    or any(type(lease.get(key)) is not int or lease[key] != 24 for key in ("prefix", "hours"))):
                typed.pop("relay_lease")
                errors.append("中继租约缺字段或地址/选项/类型不合法")
        if "relay_flow" in typed:
            flow = typed["relay_flow"]
            if (set(flow) != {"source", "destination", "protocol", "destination_port", "request_delivered", "reply_delivered"}
                    or flow.get("source") not in ("", "192.168.190.100") or flow.get("destination") != "10.20.0.10"
                    or flow.get("protocol") != "tcp" or type(flow.get("destination_port")) is not int or flow["destination_port"] != 443
                    or any(type(flow.get(key)) is not bool for key in ("request_delivered", "reply_delivered"))):
                typed.pop("relay_flow")
                errors.append("中继业务流缺字段或端点/类型不合法")
        if "dhcp_relay_available" in data or "dhcp_relay_available" in typed:
            required = {field for field in LAB_STATE_FIELDS if field.startswith("relay_")}
            if not required <= typed.keys():
                errors.append("中继业务观测缺配置、giaddr、选池、回程、完整租约或业务流")
            else:
                giaddr = "192.168.190.1" if typed["relay_client_enabled"] and typed["relay_client_up"] else ""
                received = (bool(giaddr) and typed["relay_server"] == "10.20.0.2" and typed["relay_transport_up"]
                            and typed["relay_request_allowed"] and typed["relay_server_up"])
                pool = "CLIENT190" if received and typed["relay_pool_network"] == "192.168.190.0/24" else ""
                returned = bool(pool) and typed["relay_pool_free"] and typed["relay_server_return_ready"] and typed["relay_offer_allowed"]
                ack = returned and typed["relay_ack_allowed"]
                expected = {"relay_giaddr": giaddr, "relay_request_received": received, "relay_selected_pool": pool,
                            "relay_offer_returned": returned, "relay_ack_delivered": ack}
                if any(typed[key] != value for key, value in expected.items()):
                    errors.append("中继转发、giaddr选池或租约回程观测矛盾")
                lease, flow = typed["relay_lease"], typed["relay_flow"]
                if bool(lease) != ack or lease and lease["gateway"] != typed["relay_pool_gateway"]:
                    errors.append("中继ACK与实际租约/下发网关矛盾")
                request = ack and typed["relay_pool_gateway"] == "192.168.190.1" and typed["relay_service_up"] and typed["relay_service_forwarding"]
                reply = request and typed["relay_service_return_ready"]
                actual = data.get("dhcp_relay_available", typed.get("dhcp_relay_available"))
                if (flow["source"] != lease.get("address", "") or flow["request_delivered"] != request
                        or flow["reply_delivered"] != reply or actual != reply
                        or "dhcp_relay_available" in typed and typed["dhcp_relay_available"] != actual):
                    errors.append("中继终端业务与租约、请求/回程或顶层结论矛盾")
        if "campus_access_vlan" in typed and typed["campus_access_vlan"] not in (190, 191):
            typed.pop("campus_access_vlan")
            errors.append("综合接入VLAN不在声明范围")
        if "campus_trunk_vlans" in typed and (any(type(value) is not int for value in typed["campus_trunk_vlans"])
                or typed["campus_trunk_vlans"] not in ([1], [1, 190])):
            typed.pop("campus_trunk_vlans")
            errors.append("综合Trunk观测须保留VLAN1且只声明VLAN190")
        if "campus_nat_prefix" in typed and typed["campus_nat_prefix"] not in ("192.168.190.0/24", "192.168.191.0/24"):
            typed.pop("campus_nat_prefix")
            errors.append("综合NAT选择器网段未知")
        if "campus_business_available" in data or "campus_business_available" in typed:
            required = {field for field in LAB_STATE_FIELDS if field.startswith(("campus_", "relay_"))}
            if not required <= typed.keys():
                errors.append("综合业务缺完整L2、中继、路由、NAT或ACL观测")
            else:
                vlan = (typed["campus_access_up"] and typed["campus_trunk_up"]
                        and typed["campus_access_vlan"] == 190 and 190 in typed["campus_trunk_vlans"])
                ready = bool(typed["relay_lease"]) and typed["relay_lease"]["gateway"] == "192.168.190.1"
                route = typed["campus_default_route"] and typed["campus_wan_up"]
                routes = [{"destination": "0.0.0.0/0", "next_hop": "203.0.113.1", "interface": "GigabitEthernet0/0/2"}] if route else []
                if typed["campus_vlan_passes"] != vlan or typed["relay_client_up"] and not vlan or typed["campus_routes"] != routes:
                    errors.append("综合VLAN路径、有效客户端链路或默认路由矛盾")
                outbound = ready and route and typed["campus_wan_forwarding"]
                translated = (outbound and typed["campus_nat_bound"] and typed["campus_nat_state_ready"]
                              and typed["campus_nat_prefix"] == "192.168.190.0/24")
                sessions = ([{"protocol": "tcp", "inside_ip": "192.168.190.100", "inside_port": 50000,
                              "public_ip": "203.0.113.2", "public_port": 40000, "remote_ip": "198.51.100.10",
                              "remote_port": 443, "interface": "GigabitEthernet0/0/2"}] if translated else [])
                source = typed["relay_lease"].get("address", "")
                request = outbound and typed["campus_external_up"]
                arrived = request and translated and typed["campus_external_return_ready"]
                reply = arrived and not typed["campus_acl_outbound"]
                internet = {"source": source, "source_port": 50000, "destination": "198.51.100.10", "destination_port": 443,
                            "protocol": "tcp", "translated": translated, "wire_source": "203.0.113.2" if translated else source,
                            "wire_source_port": 40000 if translated else 50000, "request_delivered": request,
                            "reply_arrived": arrived, "session_hit": arrived, "return_destination": source if arrived else "",
                            "return_port": 50000 if arrived else 0, "reply_delivered": reply}
                if digest(typed["campus_nat_sessions"]) != digest(sessions) or digest(typed["campus_internet_flow"]) != digest(internet):
                    errors.append("综合NAT表、五元组、请求或回程映射矛盾")
                flows = {}
                for label, origin, destination, port, number in (
                        ("service", "192.168.190.100", "10.20.0.10", 443, 20),
                        ("internet", "192.168.190.100", "198.51.100.10", 443, 30),
                        ("blocked-ssh", "192.168.190.100", "10.20.0.10", 22, 100),
                        ("foreign-https", "192.168.191.100", "10.20.0.10", 443, 100)):
                    rule_id = number if ready and typed["campus_acl_inbound"] else 0
                    action = "not-reached" if not ready else "deny" if rule_id == 100 else "permit"
                    delivered = (request if label == "internet" else ready and action == "permit"
                                 and typed["relay_service_up"] and typed["relay_service_forwarding"])
                    back_rule = 100 if delivered and typed["campus_acl_outbound"] else 0
                    back_action = "not-reached" if not delivered else "deny" if back_rule else "permit"
                    back = reply if label == "internet" else delivered and back_action == "permit" and typed["relay_service_return_ready"]
                    flows[label] = {"source": origin, "destination": destination, "protocol": "tcp", "destination_port": port,
                                    "reached": ready, "inbound_rule": rule_id, "inbound_action": action,
                                    "outbound_rule": back_rule, "outbound_action": back_action,
                                    "request_delivered": delivered, "reply_delivered": back}
                policy = ready and typed["campus_acl_inbound"]
                if digest(typed["campus_acl_flows"]) != digest(flows) or typed["campus_acl_policy_enforced"] != policy:
                    errors.append("综合ACL须有真实到达的允许/禁止探测，方向与规则命中不一致")
                if (typed["campus_acl_outbound"] and typed["relay_service_return_ready"]
                        or typed["relay_flow"]["request_delivered"] != flows["service"]["request_delivered"]
                        or typed["relay_flow"]["reply_delivered"] != flows["service"]["reply_delivered"]):
                    errors.append("综合ACL与跨网段HTTPS请求/回程不一致")
                business = typed["relay_flow"]["reply_delivered"] and reply and policy
                if typed["campus_business_available"] != business or data.get("campus_business_available", business) != business:
                    errors.append("综合最终业务必须同时满足租约、跨网段业务、NAT外网回程与ACL策略")
        if "authentication" in typed and typed["authentication"] not in ("wpa2-enterprise", "wpa2-psk", "open"):
            typed.pop("authentication")
            errors.append("认证机制为未知枚举")
        if "encryption" in typed and typed["encryption"] not in ("ccmp", "none"):
            typed.pop("encryption")
            errors.append("加密机制为未知枚举")
        for field in ("vlans", "trunk_vlans", "peer_vlans", "peer_trunk_vlans", "ethtrunk_vlans", "ethtrunk_peer_vlans"):
            if field in typed and any(type(vlan) is not int or not 1 <= vlan <= 4094 for vlan in typed[field]):
                typed.pop(field)
                errors.append(field + " 须为 VLAN 整数数组")
        for field in ("access_mode", "department20_mode", "trunk_mode", "peer_trunk_mode"):
            if field in typed and typed[field] not in ("access", "trunk"):
                typed.pop(field)
                errors.append(field + " 为未知端口模式")
        for field in ("normal_active_path", "failover_active_path"):
            if field in typed and typed[field] not in ("primary", "backup", "wrong-next-hop", "none"):
                typed.pop(field)
                errors.append(field + " 为未知路由路径")
        for field in ("primary_preference", "backup_preference", "wrong_preference"):
            if field in typed and not 1 <= typed[field] <= 255:
                typed.pop(field)
                errors.append(field + " 须为1–255的路由优先级")
        for field, choices in (("dhcp_select", ("global", "none")), ("lease_status", ("bound", "no_offer", "no_ack"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 为未知 DHCP 状态")
        for field in ("pool_first_host", "pool_last_host"):
            if field in typed and not 1 <= typed[field] <= 254:
                typed.pop(field)
                errors.append(field + " 须为1–254的主机偏移")
        if "pool_lease_hours" in typed and typed["pool_lease_hours"] <= 0:
            typed.pop("pool_lease_hours")
            errors.append("地址池租期须为正整数小时")
        for field, choices in (("stp_mode", ("stp", "rstp")),
                               ("stp_root_bridge", ("SW1", "SW2", "SW3")),
                               ("stp_failover_root_bridge", ("SW1", "SW2", "SW3"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 为未知 STP 状态")
        if "stp_priority" in typed and (not 0 <= typed["stp_priority"] <= 61440 or typed["stp_priority"] % 4096):
            typed.pop("stp_priority")
            errors.append("STP桥优先级须为0–61440且为4096的倍数")
        if "stp_direct_cost" in typed and not 1 <= typed["stp_direct_cost"] <= 200000000:
            typed.pop("stp_direct_cost")
            errors.append("STP端口开销须为1–200000000的整数")
        for field in ("stp_root_cost", "stp_failover_root_cost"):
            if field in typed and typed[field] < 0:
                typed.pop(field)
                errors.append(field + " 须为非负路径开销")
        ports = {"SW1-GE1", "SW1-GE2", "SW2-GE1", "SW2-GE2", "SW3-GE1", "SW3-GE2"}
        for field, keys, choices in (
                ("stp_peer_modes", {"SW1", "SW2"}, ("stp", "rstp")),
                ("stp_port_roles", ports, ("root", "designated", "alternate", "disabled")),
                ("stp_failover_roles", ports, ("root", "designated", "alternate", "disabled")),
                ("stp_port_states", ports, ("down", "blocking", "listening", "discarding", "learning", "forwarding")),
                ("stp_failover_states", ports, ("down", "blocking", "listening", "discarding", "learning", "forwarding"))):
            if field in typed and (set(typed[field]) != keys
                    or any(type(value) is not str or value not in choices for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少端点或含未知枚举")
        if "stp_peer_priorities" in typed and (set(typed["stp_peer_priorities"]) != {"SW1", "SW2"}
                or any(type(value) is not int or not 0 <= value <= 61440 or value % 4096
                       for value in typed["stp_peer_priorities"].values())):
            typed.pop("stp_peer_priorities")
            errors.append("STP对端桥优先级缺失或类型/范围错误")
        if "stp_failover_transition" in typed and (not typed["stp_failover_transition"] or any(
                state not in ("down", "blocking", "listening", "discarding", "learning", "forwarding")
                for state in typed["stp_failover_transition"])):
            typed.pop("stp_failover_transition")
            errors.append("STP状态迁移缺失或含未知状态")
        for field in ("ethtrunk_mode", "ethtrunk_peer_mode"):
            if field in typed and typed[field] not in ("manual", "lacp-static"):
                typed.pop(field)
                errors.append(field + " 为未知聚合模式")
        for field in ("ethtrunk_member1_group", "ethtrunk_member2_group"):
            if field in typed and typed[field] < -1:
                typed.pop(field)
                errors.append(field + " 须为非负聚合编号或未加入哨兵-1")
        if "ethtrunk_peer_members" in typed and (set(typed["ethtrunk_peer_members"]) != {"GE1", "GE2"}
                or any(type(group) is not int or group < -1 for group in typed["ethtrunk_peer_members"].values())):
            typed.pop("ethtrunk_peer_members")
            errors.append("Eth-Trunk对端成员缺失或归属类型错误")
        if "ethtrunk_links_up" in typed and (set(typed["ethtrunk_links_up"]) != {"GE1", "GE2"}
                or any(type(up) is not bool for up in typed["ethtrunk_links_up"].values())):
            typed.pop("ethtrunk_links_up")
            errors.append("Eth-Trunk链路状态缺失或类型错误")
        if "ethtrunk_member_vlans" in typed and (set(typed["ethtrunk_member_vlans"]) != {"GE1", "GE2"}
                or any(type(vlans) is not list or any(type(vlan) is not int or not 1 <= vlan <= 4094 for vlan in vlans)
                       for vlans in typed["ethtrunk_member_vlans"].values())):
            typed.pop("ethtrunk_member_vlans")
            errors.append("Eth-Trunk成员继承的VLAN缺失或类型/范围错误")
        for probe in ("normal", "ge1_down", "ge2_down"):
            members, capacity, flows, delivered = (f"ethtrunk_{probe}_{part}"
                                                  for part in ("members", "capacity_mbps", "flows", "delivered"))
            if members in typed and (any(type(member) is not str or member not in ("GE1", "GE2") for member in typed[members])
                    or len(set(typed[members])) != len(typed[members])):
                typed.pop(members)
                errors.append(members + " 含未知或重复成员")
            if capacity in typed and (typed[capacity] < 0 or
                    (members in typed and typed[capacity] != 1000 * len(typed[members]))):
                typed.pop(capacity)
                errors.append(capacity + " 须与固定1Gbps成员容量之和一致")
            if flows in typed and (set(typed[flows]) != {"flow1", "flow2"} or any(
                    type(flow) is not dict or set(flow) != {"member", "delivered"}
                    or type(flow["member"]) is not str or flow["member"] not in ("GE1", "GE2", "none")
                    or type(flow["delivered"]) is not bool for flow in typed[flows].values())):
                typed.pop(flows)
                errors.append(flows + " 缺流、成员或布尔交付观测")
            if flows in typed and any(flow["delivered"] and flow["member"] not in typed.get(members, [])
                                      for flow in typed[flows].values()):
                errors.append(flows + " 声称经未选中的成员交付")
            if typed.get(delivered) is True and (flows not in typed or
                    not all(flow["delivered"] for flow in typed[flows].values())):
                errors.append(delivered + " 与逐流交付观测缺失或矛盾")
        for field, maximum in (("vrrp_priority", 254), ("vrrp_peer_priority", 254),
                               ("vrrp_vrid", 255), ("vrrp_peer_vrid", 255)):
            if field in typed and not 1 <= typed[field] <= maximum:
                typed.pop(field)
                errors.append(field + " 超出本受控VRRP配置范围")
        for field in ("vrrp_virtual_ips", "vrrp_peer_virtual_ips"):
            if field in typed and (any(type(ip) is not str or ip not in ("192.168.80.1", "192.168.80.254")
                                      for ip in typed[field]) or len(set(typed[field])) != len(typed[field])):
                typed.pop(field)
                errors.append(field + " 含非本fixture地址、错误类型或重复VIP")
        if "vrrp_client_gateway" in typed and typed["vrrp_client_gateway"] not in ("192.168.80.1", "192.168.80.254"):
            typed.pop("vrrp_client_gateway")
            errors.append("VRRP客户端网关不是本fixture声明地址")
        if "vrrp_links_up" in typed and (set(typed["vrrp_links_up"]) != {"R1", "R2"}
                or any(type(up) is not bool for up in typed["vrrp_links_up"].values())):
            typed.pop("vrrp_links_up")
            errors.append("VRRP网关链路状态缺失或类型错误")
        if "vrrp_vip_consistent" in typed and ("vrrp_virtual_ips" not in typed or "vrrp_peer_virtual_ips" not in typed
                or typed["vrrp_vip_consistent"] != (typed["vrrp_virtual_ips"] == typed["vrrp_peer_virtual_ips"])):
            errors.append("VRRP的VIP一致性与完整地址集合缺失或矛盾")
        for probe in ("normal", "failover", "recovery"):
            roles, owners, gateway, delivered = (f"vrrp_{probe}_{part}"
                                                 for part in ("roles", "vip_owners", "active_gateway", "delivered"))
            if roles in typed and (set(typed[roles]) != {"R1", "R2"} or any(
                    type(role) is not str or role not in ("Master", "Backup", "Initialize") for role in typed[roles].values())):
                typed.pop(roles)
                errors.append(roles + " 缺网关或含未知VRRP角色")
            if owners in typed and (any(type(owner) is not str or owner not in ("R1", "R2") for owner in typed[owners])
                    or len(set(typed[owners])) != len(typed[owners])):
                typed.pop(owners)
                errors.append(owners + " 含未知或重复VIP归属")
            if gateway in typed and typed[gateway] not in ("R1", "R2", "none"):
                typed.pop(gateway)
                errors.append(gateway + " 为未知网关")
            if owners in typed and (roles not in typed or "vrrp_virtual_ips" not in typed or "vrrp_peer_virtual_ips" not in typed
                    or typed[owners] != [router for router, field in (("R1", "vrrp_virtual_ips"), ("R2", "vrrp_peer_virtual_ips"))
                                         if typed.get(roles, {}).get(router) == "Master" and "192.168.80.1" in typed.get(field, [])]):
                errors.append(owners + " 与Master角色及被监测VIP缺失或矛盾")
            if gateway in typed and (owners not in typed or typed[gateway] != (
                    typed[owners][0] if len(typed[owners]) == 1 else "none")):
                errors.append(gateway + " 与唯一VIP归属缺失或矛盾")
            if typed.get(delivered) is True and typed.get(gateway) not in ("R1", "R2"):
                errors.append(delivered + " 缺少唯一活动网关，不能确认交付")
        if "vrrp_owner_transition" in typed and typed["vrrp_owner_transition"] != [
                typed.get(f"vrrp_{probe}_active_gateway") for probe in ("normal", "failover", "recovery")]:
            errors.append("VRRP归属迁移与三工况独立观测缺失或矛盾")
        for field, choices in (
                ("wlan_cipher", ("ccmp", "tkip")), ("wlan_psk_ref", ("secret:lab-wlan-psk", "secret:lab-wlan-obsolete")),
                ("wlan_ap_state", ("online", "offline")),
                ("wlan_association", ("associated", "not-visible", "cipher-mismatch", "rejected")),
                ("wlan_authentication", ("success", "not-associated", "psk-mismatch")),
                ("wlan_address_state", ("bound", "no-discover", "no-offer", "no-ack"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 不在WLAN模拟声明范围")
        for field in ("wlan_ac_vlans", "wlan_ap_vlans"):
            if field in typed and (any(type(vlan) is not int or not 1 <= vlan <= 4094 for vlan in typed[field])
                    or len(set(typed[field])) != len(typed[field])):
                typed.pop(field)
                errors.append(field + " 须为无重复的VLAN整数数组")
        if "wlan_lease" in typed and (typed["wlan_lease"] not in ({}, {
                "address": "192.168.180.100", "prefix": 24, "gateway": "192.168.180.1", "dns": "192.168.180.53", "hours": 24})
                or typed["wlan_lease"] and any(type(typed["wlan_lease"][key]) is not int for key in ("prefix", "hours"))):
            typed.pop("wlan_lease")
            errors.append("WLAN租约缺字段、类型错误或超出固定地址池")
        if "wlan_flow" in typed:
            flow = typed["wlan_flow"]
            if (set(flow) != {"source", "destination", "protocol", "destination_port", "request_delivered", "reply_delivered"}
                    or flow["source"] not in ("", "192.168.180.100") or flow["destination"] != "192.168.180.10"
                    or flow["protocol"] != "tcp" or type(flow["destination_port"]) is not int or flow["destination_port"] != 443
                    or any(type(flow[key]) is not bool for key in ("request_delivered", "reply_delivered"))
                    or flow["reply_delivered"] and not flow["request_delivered"]
                    or flow["request_delivered"] and not flow["source"]):
                typed.pop("wlan_flow")
                errors.append("WLAN业务流端点、类型或请求回程关系错误")
        wlan_dependencies = {
            "wlan_ap_state": ("wlan_ap_authorized", "wlan_control_up", "wlan_ap_uplink_up"),
            "wlan_ssid_visible": ("wlan_ap_state", "wlan_ssid_enabled", "wlan_radio_enabled"),
            "wlan_association": ("wlan_ssid_visible", "wlan_cipher", "wlan_client_ready"),
            "wlan_authentication": ("wlan_association", "wlan_psk_ref"),
            "wlan_vlan_passes": ("wlan_ap_uplink_up", "wlan_ac_vlans", "wlan_ap_vlans"),
            "wlan_address_state": ("wlan_authentication", "wlan_vlan_passes", "wlan_dhcp_server_up", "wlan_dhcp_ack_allowed"),
            "wlan_lease": ("wlan_address_state",),
            "wlan_flow": ("wlan_lease", "wlan_service_up", "wlan_return_ready"),
        }
        for field, dependencies in wlan_dependencies.items():
            if field not in typed or not all(key in typed for key in dependencies):
                continue
            if field == "wlan_ap_state":
                expected = "online" if all(typed[key] for key in dependencies) else "offline"
            elif field == "wlan_ssid_visible":
                expected = typed["wlan_ap_state"] == "online" and typed["wlan_ssid_enabled"] and typed["wlan_radio_enabled"]
            elif field == "wlan_association":
                expected = ("not-visible" if not typed["wlan_ssid_visible"] else "cipher-mismatch" if typed["wlan_cipher"] != "ccmp"
                            else "rejected" if not typed["wlan_client_ready"] else "associated")
            elif field == "wlan_authentication":
                expected = ("not-associated" if typed["wlan_association"] != "associated" else "success"
                            if typed["wlan_psk_ref"] == "secret:lab-wlan-psk" else "psk-mismatch")
            elif field == "wlan_vlan_passes":
                expected = typed["wlan_ap_uplink_up"] and all(180 in typed[key] for key in ("wlan_ac_vlans", "wlan_ap_vlans"))
            elif field == "wlan_address_state":
                expected = ("no-discover" if typed["wlan_authentication"] != "success" or not typed["wlan_vlan_passes"] else
                            "no-offer" if not typed["wlan_dhcp_server_up"] else "no-ack" if not typed["wlan_dhcp_ack_allowed"] else "bound")
            elif field == "wlan_lease":
                if bool(typed[field]) != (typed["wlan_address_state"] == "bound"):
                    errors.append("WLAN完整租约与绑定状态矛盾")
                continue
            else:
                flow = typed[field]
                request = bool(typed["wlan_lease"]) and typed["wlan_service_up"]
                if (flow["source"] != typed["wlan_lease"].get("address", "") or flow["request_delivered"] != request
                        or flow["reply_delivered"] != (request and typed["wlan_return_ready"])):
                    errors.append("WLAN请求回程与租约及只读数据面矛盾")
                continue
            if typed[field] != expected:
                errors.append(field + " 与上游阶段观测矛盾")
        if "wlan_business_available" in data or "wlan_business_available" in typed:
            actual = data.get("wlan_business_available", typed.get("wlan_business_available"))
            flow = typed.get("wlan_flow")
            if flow is None or actual != flow["reply_delivered"] or (
                    "wlan_business_available" in typed and typed["wlan_business_available"] != actual):
                errors.append("WLAN业务谓词与独立请求回程缺失或矛盾")
        ps_names = ("legal-a", "legal-b", "rogue-first", "rogue-repeat", "legal-after")
        ps_macs = ("0200-0000-0011", "0200-0000-0022", "0200-0000-0066", "0200-0000-0099")
        for field, choices in (("ps_static_mac", ("", ps_macs[0], ps_macs[3])), ("ps_max_mac", (1, 2, 3)),
                               ("ps_violation_action", ("protect", "restrict", "shutdown")), ("ps_port_state", ("up", "down", "error-down"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 不在端口安全fixture声明范围")
        if "ps_secure_macs" in typed and (any(type(entry) is not dict or set(entry) != {"mac", "type"}
                or entry["mac"] not in ps_macs or entry["type"] not in ("static", "dynamic") for entry in typed["ps_secure_macs"])
                or len({entry["mac"] for entry in typed["ps_secure_macs"]}) != len(typed["ps_secure_macs"])
                or len(typed["ps_secure_macs"]) > 3):
            typed.pop("ps_secure_macs")
            errors.append("安全MAC表含未知/重复地址、类型或超出声明容量")
        if "ps_frames" in typed and (set(typed["ps_frames"]) != set(ps_names) or any(
                type(frame) is not dict or set(frame) != {"mac", "arrived", "decision", "violation", "admitted", "delivered", "port_state"}
                or frame["mac"] != ps_macs[index] or frame["decision"] not in (
                    "secure", "learned", "unsecured", "protect", "restrict", "shutdown", "error-down", "down")
                or frame["port_state"] not in ("up", "down", "error-down")
                or any(type(frame[key]) is not bool for key in ("arrived", "violation", "admitted", "delivered"))
                or frame["admitted"] != (frame["decision"] in ("secure", "learned", "unsecured"))
                or frame["violation"] != (frame["decision"] in ("protect", "restrict", "shutdown"))
                or (frame["admitted"] or frame["violation"]) and not frame["arrived"]
                or frame["delivered"] and not frame["admitted"]
                or frame["port_state"] != ("error-down" if frame["decision"] in ("shutdown", "error-down") else
                                           "down" if frame["decision"] == "down" else "up")
                for name, index in zip(ps_names, (0, 1, 2, 2, 0)) for frame in [typed["ps_frames"][name]])):
            typed.pop("ps_frames")
            errors.append("端口安全五帧缺项、顺序/类型/地址或准入违规交付关系错误")
        if "ps_frames" in typed:
            frames = typed["ps_frames"]
            previous_port = None
            for frame in (frames[key] for key in ps_names):
                if (previous_port in ("error-down", "down") and frame["decision"] != previous_port
                        or frame["decision"] == "error-down" and previous_port != "error-down"):
                    errors.append("同一端口安全序列关闭后不得隐式恢复，error-down须有先前shutdown")
                if "ps_access_up" in typed and (frame["arrived"] != typed["ps_access_up"]
                        or (frame["decision"] == "down") != (not typed["ps_access_up"])):
                    errors.append("端口安全到达与接入链路观测矛盾")
                delivery_fields = ("ps_uplink_up", "ps_forwarding", "ps_receiver_ready", "ps_reply_ready")
                if all(key in typed for key in delivery_fields) and frame["delivered"] != (
                        frame["admitted"] and all(typed[key] for key in delivery_fields)):
                    errors.append("端口安全业务交付与独立数据面观测矛盾")
                previous_port = frame["port_state"]
            if "ps_port_state" in typed and typed["ps_port_state"] != previous_port:
                errors.append("端口最终状态与最后一帧矛盾")
        if "ps_counters" in typed:
            counters = typed["ps_counters"]
            frames = typed.get("ps_frames")
            if (set(counters) != {"reported_violations", "notifications", "dropped_frames"}
                    or any(type(value) is not int or value < 0 for value in counters.values())):
                typed.pop("ps_counters")
                errors.append("端口安全计数缺字段或不是非负整数")
            elif not frames or (counters["reported_violations"] != sum(frame["decision"] in ("restrict", "shutdown") for frame in frames.values())
                    or counters["notifications"] != counters["reported_violations"]
                    or counters["dropped_frames"] != sum(frame["arrived"] and not frame["admitted"] for frame in frames.values())):
                errors.append("端口安全计数与五帧观测缺失或矛盾")
        if all(field in typed for field in ("ps_frames", "ps_enabled", "ps_static_mac", "ps_max_mac", "ps_violation_action")):
            secure = ([{"mac": typed["ps_static_mac"], "type": "static"}] if typed["ps_enabled"] and typed["ps_static_mac"] else [])
            for frame in (typed["ps_frames"][key] for key in ps_names):
                if frame["decision"] not in ("down", "error-down"):
                    known = any(entry["mac"] == frame["mac"] for entry in secure)
                    expected = ("unsecured" if not typed["ps_enabled"] else "secure" if known else
                                "learned" if len(secure) < typed["ps_max_mac"] else typed["ps_violation_action"])
                    if frame["decision"] != expected:
                        errors.append("安全学习/容量/违规动作与帧观测矛盾")
                    if frame["decision"] == "learned":
                        secure.append({"mac": frame["mac"], "type": "dynamic"})
            if "ps_secure_macs" in typed and typed["ps_secure_macs"] != secure:
                errors.append("安全MAC表与静态绑定及动态学习记录矛盾")
        for field in ("port_security_legitimate_available", "port_security_enforced"):
            if field in data and field in typed and data[field] != typed[field]:
                errors.append(field + " 顶层与状态观测矛盾")
            if data.get(field, typed.get(field)) is not None:
                frames = typed.get("ps_frames")
                expected = (all(frames[key]["delivered"] for key in ps_names[:2]) if field == "port_security_legitimate_available" else
                            frames["rogue-first"]["decision"] == "shutdown" and all(
                                frames[key]["decision"] == "error-down" for key in ps_names[3:])) if frames else None
                if data.get(field, typed.get(field)) != expected:
                    errors.append(field + " 与违规前业务或实际shutdown处置缺失或矛盾")
        nat_names = ("trusted-low", "trusted-high", "trusted-alt", "guest", "other", "lab-route")
        nat_inside = ("192.168.160.10", "192.168.160.200", "192.168.161.10", "192.168.162.10")
        nat_remote = ("198.51.100.10", "198.51.100.20", "172.16.99.10")
        nat_addresses = {"GigabitEthernet0/0/2": "203.0.113.2", "GigabitEthernet0/0/3": "172.16.99.1"}
        if "nat_acl_prefix" in typed and typed["nat_acl_prefix"] not in (
                "192.168.160.0/24", "192.168.160.0/23", "192.168.160.0/25", "192.168.162.0/24"):
            typed.pop("nat_acl_prefix")
            errors.append("NAT源网段不在本fixture声明范围")
        if "nat_tcp_aging_s" in typed and typed["nat_tcp_aging_s"] not in (1, 300):
            typed.pop("nat_tcp_aging_s")
            errors.append("NAT TCP老化值不在本fixture声明范围")
        for field, keys in (("nat_links_up", ("clients", "wan", "lab")), ("nat_acl_matches", nat_names)):
            if field in typed and (set(typed[field]) != set(keys) or any(type(value) is not bool for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺完整端点或布尔类型错误")
        if "nat_bindings" in typed and (set(typed["nat_bindings"]) != set(nat_addresses) or any(
                type(value) is not int or value not in (0, 2000) for value in typed["nat_bindings"].values())):
            typed.pop("nat_bindings")
            errors.append("NAT绑定缺出口或含非声明ACL编号")
        for field in ("nat_created_sessions", "nat_sessions"):
            if field in typed and (any(type(entry) is not dict or set(entry) != {
                    "flow", "protocol", "inside_ip", "inside_port", "public_ip", "public_port", "remote_ip", "remote_port", "interface", "expires_at_s"}
                    or entry["flow"] not in nat_names or entry["protocol"] != "tcp"
                    or entry["inside_ip"] not in nat_inside or entry["remote_ip"] not in nat_remote
                    or entry["interface"] not in tuple(nat_addresses)
                    or entry["public_ip"] != nat_addresses[entry["interface"]]
                    or any(type(entry[key]) is not int or not 1 <= entry[key] <= 65535 for key in ("inside_port", "public_port", "remote_port"))
                    or type(entry["expires_at_s"]) is not int or entry["expires_at_s"] not in (1, 300)
                    for entry in typed[field])
                    or len({entry["flow"] for entry in typed[field]}) != len(typed[field])
                    or len({(entry["public_ip"], entry["public_port"]) for entry in typed[field]}) != len(typed[field])):
                typed.pop(field)
                errors.append(field + " 缺字段或含未知端点/类型、重复流或冲突PAT端口")
        if "nat_expired_sessions" in typed and (any(name not in nat_names for name in typed["nat_expired_sessions"])
                or len(set(typed["nat_expired_sessions"])) != len(typed["nat_expired_sessions"])):
            typed.pop("nat_expired_sessions")
            errors.append("NAT过期表项列表含未知或重复流")
        if all(field in typed for field in ("nat_created_sessions", "nat_sessions", "nat_expired_sessions")) and (
                typed["nat_sessions"] != [entry for entry in typed["nat_created_sessions"] if entry["expires_at_s"] > 10]
                or typed["nat_expired_sessions"] != [entry["flow"] for entry in typed["nat_created_sessions"] if entry["expires_at_s"] <= 10]):
            errors.append("NAT创建、活动和过期表项与逻辑t=10缺失或矛盾")
        if "nat_flows" in typed and (set(typed["nat_flows"]) != set(nat_names) or any(
                type(flow) is not dict or set(flow) != {"source", "source_port", "destination", "destination_port", "protocol", "egress",
                    "acl_match", "translated", "wire_source", "wire_source_port", "request_delivered", "reply_arrived", "session_hit",
                    "return_destination", "return_port", "delivered"}
                or flow["source"] not in nat_inside or flow["destination"] not in nat_remote or flow["protocol"] != "tcp"
                or flow["egress"] not in tuple(nat_addresses) or flow["wire_source"] not in nat_inside + tuple(nat_addresses.values())
                or flow["return_destination"] not in ("",) + nat_inside
                or any(type(flow[key]) is not int or not 1 <= flow[key] <= 65535 for key in ("source_port", "destination_port", "wire_source_port"))
                or type(flow["return_port"]) is not int or not 0 <= flow["return_port"] <= 65535
                or bool(flow["return_destination"]) != bool(flow["return_port"])
                or any(type(flow[key]) is not bool for key in ("acl_match", "translated", "request_delivered", "reply_arrived", "session_hit", "delivered"))
                or flow["translated"] and (not flow["acl_match"] or flow["wire_source"] != nat_addresses[flow["egress"]])
                or not flow["translated"] and (flow["wire_source"], flow["wire_source_port"]) != (flow["source"], flow["source_port"])
                or flow["reply_arrived"] and not flow["request_delivered"]
                or flow["session_hit"] and (not flow["reply_arrived"] or not flow["translated"])
                or flow["delivered"] and (not flow["reply_arrived"] or (flow["return_destination"], flow["return_port"]) !=
                    (flow["source"], flow["source_port"]) or flow["translated"] and not flow["session_hit"])
                for flow in typed["nat_flows"].values())):
            typed.pop("nat_flows")
            errors.append("NAT六流缺观测或端点/端口/类型、转换和回程交付关系错误")
        if all(field in typed for field in ("nat_acl_matches", "nat_bindings", "nat_flows")) and any(
                flow["acl_match"] != typed["nat_acl_matches"][name]
                or flow["translated"] and not typed["nat_bindings"][flow["egress"]]
                for name, flow in typed["nat_flows"].items()):
            errors.append("NAT实际转换与源选择/出口绑定矛盾")
        if all(field in typed for field in ("nat_created_sessions", "nat_sessions", "nat_flows")):
            created = {entry["flow"]: entry for entry in typed["nat_created_sessions"]}
            for name, flow in typed["nat_flows"].items():
                entry = created.get(name)
                if (flow["translated"] != (entry is not None) or entry is not None and any(entry[key] != flow[value] for key, value in (
                        ("inside_ip", "source"), ("inside_port", "source_port"), ("public_ip", "wire_source"), ("public_port", "wire_source_port"),
                        ("remote_ip", "destination"), ("remote_port", "destination_port"), ("interface", "egress"), ("protocol", "protocol")))):
                    errors.append("NAT正向观测与创建表项矛盾：" + name)
                found = next((entry for entry in typed["nat_sessions"] if flow["reply_arrived"] and flow["translated"] and all(
                    entry[key] == flow[value] for key, value in (("public_ip", "wire_source"), ("public_port", "wire_source_port"),
                        ("remote_ip", "destination"), ("remote_port", "destination_port"), ("interface", "egress"), ("protocol", "protocol")))), None)
                returning = ((found["inside_ip"], found["inside_port"]) if found else
                             (flow["source"], flow["source_port"]) if flow["reply_arrived"] and not flow["translated"] else ("", 0))
                if flow["session_hit"] != (found is not None) or (flow["return_destination"], flow["return_port"]) != returning:
                    errors.append("NAT回程命中或还原端点与活动表项矛盾：" + name)
        if "nat_unsolicited_reply" in typed:
            reply = typed["nat_unsolicited_reply"]
            if (set(reply) != {"protocol", "source", "source_port", "destination", "destination_port", "interface", "arrived",
                              "session_hit", "return_destination", "return_port", "delivered"}
                    or reply["protocol"] != "tcp" or reply["source"] not in nat_remote
                    or reply["destination"] != "203.0.113.2" or reply["interface"] != "GigabitEthernet0/0/2"
                    or any(type(reply[key]) is not int or not 1 <= reply[key] <= 65535 for key in ("source_port", "destination_port"))
                    or reply["return_destination"] not in ("",) + nat_inside
                    or type(reply["return_port"]) is not int or not 0 <= reply["return_port"] <= 65535
                    or bool(reply["return_destination"]) != bool(reply["return_port"])
                    or any(type(reply[key]) is not bool for key in ("arrived", "session_hit", "delivered"))
                    or reply["session_hit"] and not reply["arrived"] or reply["delivered"] and not reply["session_hit"]):
                typed.pop("nat_unsolicited_reply")
                errors.append("NAT未请求回复缺字段或端点/类型与命中交付关系错误")
            elif "nat_sessions" in typed:
                found = next((entry for entry in typed["nat_sessions"] if reply["arrived"] and all(entry[key] == reply[value] for key, value in (
                    ("public_ip", "destination"), ("public_port", "destination_port"), ("remote_ip", "source"), ("remote_port", "source_port"),
                    ("interface", "interface"), ("protocol", "protocol")))), None)
                if reply["session_hit"] != (found is not None) or (reply["return_destination"], reply["return_port"]) != (
                        (found["inside_ip"], found["inside_port"]) if found else ("", 0)):
                    errors.append("NAT未请求回复与活动表项反向查找矛盾")
        for field in ("nat_forwarding_available", "nat_scope_enforced"):
            if field in data and field in typed and data[field] != typed[field]:
                errors.append(field + " 顶层与状态观测矛盾")
            if data.get(field, typed.get(field)) is not None:
                flows, reply = typed.get("nat_flows"), typed.get("nat_unsolicited_reply")
                expected = (all(flows[name]["delivered"] for name in nat_names if name not in ("guest", "other"))
                            if field == "nat_forwarding_available" else all(flow["translated"] == (name in nat_names[:3])
                            for name, flow in flows.items()) and not reply["session_hit"] and not reply["delivered"]) if flows and reply else None
                if data.get(field, typed.get(field)) != expected:
                    errors.append(field + " 与完整业务/转换范围观测缺失或矛盾")
        acl_allowed = {"staff-https-low", "staff-https-high", "staff-dns"}
        acl_packets = acl_allowed | {"quarantine-https", "quarantine-dns", "guest-https", "other-source",
                                     "wrong-protocol", "wrong-port", "wrong-destination", "unlisted-icmp"}
        acl_ids = {5, 10, 20, 30, 100}
        if "acl_source_wildcard" in typed and typed["acl_source_wildcard"] not in ("0.0.0.255", "0.0.1.255", "0.0.0.127"):
            typed.pop("acl_source_wildcard")
            errors.append("ACL源通配符不在本fixture声明范围")
        if "acl_links_up" in typed and (set(typed["acl_links_up"]) != {"clients", "servers"} or any(
                type(up) is not bool for up in typed["acl_links_up"].values())):
            typed.pop("acl_links_up")
            errors.append("ACL链路观测缺端点或布尔类型错误")
        if "acl_rules" in typed and (any(type(rule) is not dict or set(rule) != {
                "id", "action", "protocol", "source", "source_wildcard", "destination", "destination_wildcard", "destination_port"}
                or type(rule["id"]) is not int or rule["id"] not in acl_ids
                or rule["action"] not in ("permit", "deny") or rule["protocol"] not in ("ip", "tcp", "udp")
                or rule["source"] not in ("0.0.0.0", "192.168.140.0", "192.168.140.66")
                or rule["destination"] not in ("0.0.0.0", "192.168.150.0", "192.168.150.10", "192.168.150.53")
                or any(rule[field] not in ("0.0.0.0", "0.0.0.127", "0.0.0.255", "0.0.1.255", "255.255.255.255")
                       for field in ("source_wildcard", "destination_wildcard"))
                or type(rule["destination_port"]) is not int or not 0 <= rule["destination_port"] <= 65535
                for rule in typed["acl_rules"])
                or [rule["id"] for rule in typed["acl_rules"]] != sorted({rule["id"] for rule in typed["acl_rules"]})
                or not {10, 20, 30, 100} <= {rule["id"] for rule in typed["acl_rules"]}):
            typed.pop("acl_rules")
            errors.append("ACL规则缺固定条目/字段或类型、枚举、顺序与唯一性错误")
        if "acl_bindings" in typed and (set(typed["acl_bindings"]) != {"inbound", "outbound"} or any(
                type(acl) is not int or acl not in (0, 3000) for acl in typed["acl_bindings"].values())):
            typed.pop("acl_bindings")
            errors.append("ACL绑定缺方向或含非声明编号")
        if "acl_flows" in typed and (set(typed["acl_flows"]) != acl_packets or any(
                type(flow) is not dict or set(flow) != {"source", "destination", "protocol", "destination_port",
                    "inbound_rule", "inbound_action", "request_delivered", "outbound_rule", "outbound_action", "delivered"}
                or flow["source"] not in ("192.168.140.10", "192.168.140.200", "192.168.140.66", "192.168.141.10", "192.168.142.10")
                or flow["destination"] not in ("192.168.150.10", "192.168.150.53", "192.168.150.11")
                or flow["protocol"] not in ("tcp", "udp", "icmp")
                or type(flow["destination_port"]) is not int or not 0 <= flow["destination_port"] <= 65535
                or type(flow["request_delivered"]) is not bool or type(flow["delivered"]) is not bool
                or any(type(flow[direction + "_rule"]) is not int or flow[direction + "_rule"] not in acl_ids | {0}
                    or flow[direction + "_action"] not in ("permit", "deny", "not-reached")
                    or flow[direction + "_action"] == "not-reached" and flow[direction + "_rule"] != 0
                    or flow[direction + "_action"] == "deny" and flow[direction + "_rule"] == 0
                    for direction in ("inbound", "outbound"))
                or flow["request_delivered"] and flow["inbound_action"] != "permit"
                or (flow["outbound_action"] != "not-reached") != flow["request_delivered"]
                or flow["delivered"] and (not flow["request_delivered"] or flow["outbound_action"] != "permit")
                for flow in typed["acl_flows"].values())):
            typed.pop("acl_flows")
            errors.append("ACL十一请求/回程缺观测或类型、规则动作和交付关系错误")
        if all(field in typed for field in ("acl_rules", "acl_bindings", "acl_flows")):
            actions = {rule["id"]: rule["action"] for rule in typed["acl_rules"]}
            if any((rule_id and actions.get(rule_id) != flow[direction + "_action"])
                    or (flow[direction + "_action"] != "not-reached"
                        and bool(rule_id) != bool(typed["acl_bindings"][direction]))
                    for flow in typed["acl_flows"].values() for direction in ("inbound", "outbound")
                    for rule_id in [flow[direction + "_rule"]]):
                errors.append("ACL首条命中动作与已回读的规则/绑定矛盾")
        if "acl_rule_hits" in typed:
            ids = {str(rule["id"]) for rule in typed.get("acl_rules", [])}
            if (not ids or set(typed["acl_rule_hits"]) != {"inbound", "outbound"} or any(
                    type(counts) is not dict or set(counts) != ids
                    or any(type(count) is not int or count < 0 for count in counts.values())
                    for counts in typed["acl_rule_hits"].values())):
                typed.pop("acl_rule_hits")
                errors.append("ACL命中计数缺方向/规则或不是非负整数")
            elif "acl_flows" not in typed or any(count != sum(flow[direction + "_rule"] == int(rule_id)
                    for flow in typed["acl_flows"].values()) for direction, counts in typed["acl_rule_hits"].items()
                    for rule_id, count in counts.items()):
                errors.append("ACL矩阵计数与完整首条命中记录缺失或矛盾")
        for field in ("acl_forwarding_available", "acl_policy_enforced"):
            if field in data and field in typed and data[field] != typed[field]:
                errors.append(field + " 顶层与状态观测矛盾")
            if data.get(field, typed.get(field)) is not None:
                flows = typed.get("acl_flows")
                expected = (all(flows[name]["delivered"] for name in acl_allowed) if field == "acl_forwarding_available" else
                            all((flow["inbound_action"] == "permit" if name in acl_allowed else flow["inbound_action"] == "deny")
                                for name, flow in flows.items())) if flows else None
                if data.get(field, typed.get(field)) != expected:
                    errors.append(field + " 与完整的独立业务/策略观测缺失或矛盾")
        import_routers = {"R1", "R2", "R3"}
        import_ports = {"R1-GE1", "R2-GE1", "R1-GE2", "R3-GE1"}
        import_allowed = ("198.51.100.0/24", "203.0.113.0/24")
        import_prefixes = import_allowed + ("10.66.0.0/24", "198.51.100.128/25")
        import_services = {"service-a-low": "198.51.100.10", "service-a-high": "198.51.100.200", "service-b": "203.0.113.10"}
        for field, choices in (("route_import_policy_action", ("permit", "deny")), ("route_import_type", ("E1", "E2"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 为未知引入策略/类型")
        if "route_import_metric" in typed and not 0 <= typed["route_import_metric"] < 16777215:
            typed.pop("route_import_metric")
            errors.append("外部度量须为0–16777214的整数")
        if "route_import_peer" in typed:
            peer = typed["route_import_peer"]
            if (set(peer) != {"enabled", "metric", "route_type"} or type(peer["enabled"]) is not bool
                    or type(peer["metric"]) is not int or not 0 <= peer["metric"] < 16777215 or peer["route_type"] not in ("E1", "E2")):
                typed.pop("route_import_peer")
                errors.append("只读ASBR配置缺字段或类型/度量错误")
        for field, keys in (("route_import_asbr_roles", import_routers),
                            ("route_import_links_up", {"R1-R2", "R1-R3", "R2-X1", "R3-X1"}),
                            ("route_import_forwarding_allows", {"R1-R2", "R1-R3", "R2-X1", "R3-X1"}),
                            ("route_import_db_exchange_ready", {"R1-R2", "R1-R3"}),
                            ("route_import_services_up", set(import_services))):
            if field in typed and (set(typed[field]) != keys or any(type(value) is not bool for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少完整布尔观测")
        if "route_import_internal_costs" in typed and (set(typed["route_import_internal_costs"]) != {"R1-R2", "R1-R3"} or any(
                type(cost) is not int or not 1 <= cost <= 65535 for cost in typed["route_import_internal_costs"].values())):
            typed.pop("route_import_internal_costs")
            errors.append("内部接口成本缺失或类型/范围错误")
        if "route_import_static_present" in typed and (set(typed["route_import_static_present"]) != {"R2", "R3"} or any(
                type(entries) is not dict or set(entries) != set(import_prefixes if router == "R2" else import_allowed)
                or any(type(present) is not bool for present in entries.values())
                for router, entries in typed["route_import_static_present"].items())):
            typed.pop("route_import_static_present")
            errors.append("静态源安装状态缺前缀或类型错误")
        if "route_import_neighbors" in typed and (set(typed["route_import_neighbors"]) != import_ports or any(
                type(state) is not str or state not in ("Down", "Attempt", "Init", "2-Way", "ExStart", "Exchange", "Loading", "Full")
                for state in typed["route_import_neighbors"].values())):
            typed.pop("route_import_neighbors")
            errors.append("引入场景邻居缺端点或含未知状态")
        if "route_import_source_routes" in typed and (set(typed["route_import_source_routes"]) != {"R2", "R3"} or any(
                type(routes) is not list or any(type(route) is not dict
                    or set(route) != {"prefix", "protocol", "next_hop", "interface", "preference"}
                    or route["prefix"] not in (import_prefixes if router == "R2" else import_allowed)
                    or route["protocol"] != "Static" or route["next_hop"] not in ("192.0.2.2", "192.0.2.6")
                    or route["interface"] != "GigabitEthernet0/0/2" or type(route["preference"]) is not int
                    or not 1 <= route["preference"] <= 255 for route in routes)
                or len({route["prefix"] for route in routes}) != len(routes)
                for router, routes in typed["route_import_source_routes"].items())):
            typed.pop("route_import_source_routes")
            errors.append("活动静态源缺设备/字段或前缀、下一跳、优先级错误")
        if "route_import_filter_decisions" in typed and (set(typed["route_import_filter_decisions"]) != set(import_prefixes) or any(
                action not in ("permit", "deny") for action in typed["route_import_filter_decisions"].values())):
            typed.pop("route_import_filter_decisions")
            errors.append("精确前缀过滤缺决策或含未知动作")
        if "route_import_type5_lsdb" in typed and (set(typed["route_import_type5_lsdb"]) != import_routers or any(
                type(entries) is not list or any(type(lsa) is not dict
                    or set(lsa) != {"prefix", "advertising_router", "route_type", "metric"}
                    or lsa["prefix"] not in import_prefixes or lsa["advertising_router"] not in ("2.2.2.2", "3.3.3.3")
                    or lsa["route_type"] not in ("E1", "E2") or type(lsa["metric"]) is not int
                    or not 0 <= lsa["metric"] < 16777215 for lsa in entries)
                or len({(lsa["prefix"], lsa["advertising_router"]) for lsa in entries}) != len(entries)
                for entries in typed["route_import_type5_lsdb"].values())):
            typed.pop("route_import_type5_lsdb")
            errors.append("Type5缺观察者/字段或含未知、重复发布与错误外部度量")
        for field in ("route_import_candidates", "route_import_routes"):
            if field in typed and (any(type(route) is not dict
                    or set(route) != {"prefix", "protocol", "advertising_router", "route_type", "metric", "internal_cost", "cost", "next_hop", "interface"}
                    or route["prefix"] not in import_prefixes or route["protocol"] != "OSPF"
                    or route["advertising_router"] not in ("2.2.2.2", "3.3.3.3") or route["route_type"] not in ("E1", "E2")
                    or route["next_hop"] not in ("10.0.12.2", "10.0.13.2")
                    or route["interface"] not in ("GigabitEthernet0/0/1", "GigabitEthernet0/0/2")
                    or type(route["metric"]) is not int or not 0 <= route["metric"] < 16777215
                    or type(route["internal_cost"]) is not int or route["internal_cost"] <= 0
                    or type(route["cost"]) is not int or route["cost"] != route["metric"] + (
                        route["internal_cost"] if route["route_type"] == "E1" else 0) for route in typed[field])
                    or len({(route["prefix"], route["advertising_router"] if field == "route_import_candidates" else "")
                            for route in typed[field]}) != len(typed[field])):
                typed.pop(field)
                errors.append(field + " 缺路由字段或类型、下一跳、成本关系与唯一性错误")
        if "route_import_leaked_prefixes" in typed and (set(typed["route_import_leaked_prefixes"]) != import_routers or any(
                type(prefixes) is not list or any(prefix not in import_prefixes or prefix in import_allowed for prefix in prefixes)
                or len(set(prefixes)) != len(prefixes) for prefixes in typed["route_import_leaked_prefixes"].values())):
            typed.pop("route_import_leaked_prefixes")
            errors.append("泄漏清单缺观察者或含未知/重复前缀")
        if "route_import_leaked_prefixes" in typed and "route_import_type5_lsdb" in typed and "route_import_routes" in typed:
            expected_leaks = {router: sorted({lsa["prefix"] for lsa in entries if lsa["prefix"] not in import_allowed}
                                            | {route["prefix"] for route in typed["route_import_routes"]
                                               if router == "R1" and route["prefix"] not in import_allowed})
                              for router, entries in typed["route_import_type5_lsdb"].items()}
            if typed["route_import_leaked_prefixes"] != expected_leaks:
                errors.append("泄漏清单与实际Type5/R1路由观测矛盾")
        if "route_import_flows" in typed and (set(typed["route_import_flows"]) != set(import_services) or any(
                type(flow) is not dict or set(flow) != {"destination", "matched_prefix", "path", "return_path", "delivered"}
                or flow["destination"] != import_services[name] or flow["matched_prefix"] not in import_prefixes + ("",)
                or type(flow["delivered"]) is not bool
                or flow["path"] not in (["R1"], ["R1", "R2"], ["R1", "R3"], ["R1", "R2", "X1"], ["R1", "R3", "X1"])
                or flow["return_path"] not in (["X1"], ["X1", "R2"], ["X1", "R2", "R1"])
                or flow["delivered"] and (flow["path"][-1] != "X1" or flow["return_path"][-1] != "R1" or not flow["matched_prefix"])
                for name, flow in typed["route_import_flows"].items())):
            typed.pop("route_import_flows")
            errors.append("服务请求/独立回程缺失、类型错误或与交付端点矛盾")
        for field in ("route_import_forwarding_available", "route_import_no_leak"):
            if field in data and field in typed and data[field] != typed[field]:
                errors.append(field + " 顶层与状态布尔观测矛盾")
        if data.get("route_import_no_leak", typed.get("route_import_no_leak")) is not None and (
                "route_import_leaked_prefixes" not in typed or data.get("route_import_no_leak", typed.get("route_import_no_leak"))
                != (not any(typed["route_import_leaked_prefixes"].values()))):
            errors.append("无泄漏汇总与完整前缀清单缺失或矛盾")
        if data.get("route_import_forwarding_available", typed.get("route_import_forwarding_available")) is True and (
                "route_import_flows" not in typed or not all(flow["delivered"] for flow in typed["route_import_flows"].values())):
            errors.append("外部业务缺少三个服务的请求与回程交付证据")
        multi_routers = {"R1", "R2", "R3", "R4"}
        multi_ports = {"R1-GE1", "R2-GE1", "R2-GE2", "R3-GE1", "R3-GE2", "R4-GE1"}
        multi_ids = ("1.1.1.1", "2.2.2.2", "3.3.3.3", "4.4.4.4")
        multi_lans = {"LAN110": "R1", "LAN111": "R1", "LAN120": "R4"}
        multi_prefixes = ("192.168.110.0/24", "192.168.111.0/24", "192.168.120.0/24")
        for field in ("ospf_multi_ge1_area", "ospf_multi_ge2_area"):
            if field in typed and typed[field] not in (0, 1, 2):
                typed.pop(field)
                errors.append(field + " 不在本多区域fixture支持范围")
        if "ospf_multi_router_ids" in typed and (set(typed["ospf_multi_router_ids"]) != multi_routers or any(
                type(value) is not str or value not in multi_ids for value in typed["ospf_multi_router_ids"].values())):
            typed.pop("ospf_multi_router_ids")
            errors.append("多区域Router ID映射缺失或类型/枚举错误")
        if "ospf_multi_interface_areas" in typed and (set(typed["ospf_multi_interface_areas"]) != multi_ports or any(
                type(area) is not int or area not in (0, 1, 2) for area in typed["ospf_multi_interface_areas"].values())):
            typed.pop("ospf_multi_interface_areas")
            errors.append("多区域接口归属缺端点或类型/范围错误")
        for field, keys in (("ospf_multi_abr_roles", multi_routers), ("ospf_multi_links_up", {"R1-R2", "R2-R3", "R3-R4"}),
                            ("ospf_multi_db_exchange_ready", {"R1-R2", "R2-R3", "R3-R4"}),
                            ("ospf_multi_forwarding_allows", {"R1-R2", "R2-R3", "R3-R4"}),
                            ("ospf_multi_lan_links_up", set(multi_lans)), ("ospf_multi_lan_advertised", set(multi_lans))):
            if field in typed and (set(typed[field]) != keys or any(type(value) is not bool for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少端点或布尔观测")
        if "ospf_multi_neighbors" in typed and (set(typed["ospf_multi_neighbors"]) != multi_ports or any(
                type(value) is not str or value not in ("Down", "Attempt", "Init", "2-Way", "ExStart", "Exchange", "Loading", "Full")
                for value in typed["ospf_multi_neighbors"].values())):
            typed.pop("ospf_multi_neighbors")
            errors.append("多区域邻居缺端点或含未知状态")
        if "ospf_multi_all_full" in typed and ("ospf_multi_neighbors" not in typed or
                typed["ospf_multi_all_full"] != all(value == "Full" for value in typed["ospf_multi_neighbors"].values())):
            errors.append("多区域Full汇总与六端口邻居状态缺失或矛盾")
        if "ospf_multi_backbone_connected" in typed and ("ospf_multi_neighbors" not in typed or
                typed["ospf_multi_backbone_connected"] != (typed["ospf_multi_neighbors"]["R2-GE2"] == "Full"
                                                         and typed["ospf_multi_neighbors"]["R3-GE1"] == "Full")):
            errors.append("骨干可用性与Area0两端邻居缺失或矛盾")
        if "ospf_multi_type1_lsdb" in typed and (set(typed["ospf_multi_type1_lsdb"]) != multi_routers or any(
                type(areas) is not dict or not areas or any(area not in ("0", "1", "2")
                    or type(database) is not dict or set(database) != {"router_ids", "prefixes"}
                    or type(database["router_ids"]) is not list or type(database["prefixes"]) is not list
                    or any(type(rid) is not str or rid not in multi_ids for rid in database["router_ids"])
                    or any(type(prefix) is not str or prefix not in multi_prefixes for prefix in database["prefixes"])
                    or len(set(database["router_ids"])) != len(database["router_ids"])
                    or len(set(database["prefixes"])) != len(database["prefixes"]) for area, database in areas.items())
                for areas in typed["ospf_multi_type1_lsdb"].values())):
            typed.pop("ospf_multi_type1_lsdb")
            errors.append("Type1区域数据库缺节点/字段或含未知/重复身份与前缀")
        if "ospf_multi_type3_lsdb" in typed and (set(typed["ospf_multi_type3_lsdb"]) != multi_routers or any(
                type(areas) is not dict or not areas or any(area not in ("0", "1", "2") or type(entries) is not list
                    or any(type(lsa) is not dict or set(lsa) != {"prefix", "advertising_router", "metric"}
                        or lsa["prefix"] not in multi_prefixes + ("192.168.110.0/23",)
                        or lsa["advertising_router"] not in multi_ids or type(lsa["metric"]) is not int or lsa["metric"] <= 0
                        for lsa in entries)
                    or len({(lsa["prefix"], lsa["advertising_router"]) for lsa in entries}) != len(entries)
                    for area, entries in areas.items()) for areas in typed["ospf_multi_type3_lsdb"].values())):
            typed.pop("ospf_multi_type3_lsdb")
            errors.append("Type3区域数据库缺节点/字段或前缀、发布者、度量错误")
        if "ospf_multi_routes" in typed and (set(typed["ospf_multi_routes"]) != multi_routers or any(
                type(routes) is not list or any(type(route) is not dict
                    or set(route) != {"prefix", "protocol", "route_type", "area", "next_hop", "interface", "cost"}
                    or route["prefix"] not in multi_prefixes + ("192.168.110.0/23",) or route["protocol"] != "OSPF"
                    or route["route_type"] not in ("intra-area", "inter-area") or type(route["area"]) is not int or route["area"] not in (0, 1, 2)
                    or route["next_hop"] not in ("10.0.12.1", "10.0.12.2", "10.0.23.1", "10.0.23.2", "10.0.34.1", "10.0.34.2")
                    or route["interface"] not in ("GigabitEthernet0/0/1", "GigabitEthernet0/0/2")
                    or type(route["cost"]) is not int or route["cost"] <= 0 for route in routes)
                or len({route["prefix"] for route in routes}) != len(routes) for routes in typed["ospf_multi_routes"].values())):
            typed.pop("ospf_multi_routes")
            errors.append("多区域RIB缺节点/字段或协议、区域内外归属、下一跳及开销错误")
        multi_flows = {source + "-to-" + destination for source in multi_lans for destination in multi_lans if source != destination}
        if "ospf_multi_flows" in typed and (set(typed["ospf_multi_flows"]) != multi_flows or any(
                type(flow) is not dict or set(flow) != {"path", "return_path", "delivered"} or type(flow["delivered"]) is not bool
                or any(type(flow[field]) is not list or not flow[field]
                    or any(type(router) is not str or router not in multi_routers for router in flow[field])
                    or len(set(flow[field])) != len(flow[field])
                    or flow[field][0] != multi_lans[name.split("-to-")[start]]
                    or flow["delivered"] and flow[field][-1] != multi_lans[name.split("-to-")[1 - start]]
                    for field, start in (("path", 0), ("return_path", 1)))
                for name, flow in typed["ospf_multi_flows"].items())):
            typed.pop("ospf_multi_flows")
            errors.append("多区域六方向请求/返回路径缺失、类型错误或与交付端点矛盾")
        if "ospf_multi_forwarding_available" in data and "ospf_multi_forwarding_available" in typed and data["ospf_multi_forwarding_available"] != typed["ospf_multi_forwarding_available"]:
            errors.append("多区域顶层业务与状态业务值矛盾")
        if data.get("ospf_multi_forwarding_available", typed.get("ospf_multi_forwarding_available")) is True and (
                "ospf_multi_flows" not in typed or not all(flow["delivered"] for flow in typed["ospf_multi_flows"].values())):
            errors.append("多区域业务缺少六个方向的请求/返回交付证据")
        ospf_routers = {"R1", "R2", "R3"}
        ospf_ports = {"R1-GE1", "R2-GE1", "R2-GE2", "R3-GE1"}
        ospf_ids = ("1.1.1.1", "2.2.2.2", "3.3.3.3")
        ospf_prefixes = ("192.168.10.0/24", "192.168.20.0/24", "192.168.30.0/24")
        for field, choices in (("ospf_router_id", ospf_ids), ("ospf_ge1_network_type", ("p2p", "nbma"))):
            if field in typed and typed[field] not in choices:
                typed.pop(field)
                errors.append(field + " 不在本OSPF fixture支持范围")
        if "ospf_ge2_area" in typed and not 0 <= typed["ospf_ge2_area"] <= 4294967295:
            typed.pop("ospf_ge2_area")
            errors.append("OSPF区域号须为32位非负整数")
        for field, keys, choices in (
                ("ospf_peer_router_ids", {"R1", "R3"}, ospf_ids),
                ("ospf_router_ids", ospf_routers, ospf_ids),
                ("ospf_network_types", ospf_ports, ("p2p", "nbma")),
                ("ospf_neighbors", ospf_ports, ("Down", "Attempt", "Init", "2-Way", "ExStart", "Exchange", "Loading", "Full"))):
            if field in typed and (set(typed[field]) != keys or any(
                    type(value) is not str or value not in choices for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少端点或含未知类型/枚举")
        if "ospf_interface_areas" in typed and (set(typed["ospf_interface_areas"]) != ospf_ports or any(
                type(area) is not int or not 0 <= area <= 4294967295 for area in typed["ospf_interface_areas"].values())):
            typed.pop("ospf_interface_areas")
            errors.append("OSPF接口区域映射缺失或类型/范围错误")
        for field, keys in (("ospf_links_up", {"R1-R2", "R2-R3"}),
                            ("ospf_db_exchange_ready", {"R1-R2", "R2-R3"}),
                            ("ospf_forwarding_allows", {"R1-R2", "R2-R3"}),
                            ("ospf_lan_links_up", ospf_routers), ("ospf_lan_advertised", ospf_routers)):
            if field in typed and (set(typed[field]) != keys or any(type(value) is not bool for value in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少端点或布尔观测")
        for field, choices in (("ospf_lsdb_router_ids", ospf_ids), ("ospf_lsdb_prefixes", ospf_prefixes)):
            if field in typed and (set(typed[field]) != ospf_routers or any(
                    type(entries) is not list or any(type(entry) is not str or entry not in choices for entry in entries)
                    or len(set(entries)) != len(entries) for entries in typed[field].values())):
                typed.pop(field)
                errors.append(field + " 缺少节点或含未知/重复LSDB条目")
        if "ospf_router_ids_unique" in typed and ("ospf_router_ids" not in typed or
                typed["ospf_router_ids_unique"] != (len(set(typed["ospf_router_ids"].values())) == 3)):
            errors.append("OSPF Router ID唯一性与完整ID映射缺失或矛盾")
        if "ospf_all_full" in typed and ("ospf_neighbors" not in typed or
                typed["ospf_all_full"] != all(state == "Full" for state in typed["ospf_neighbors"].values())):
            errors.append("OSPF Full汇总与四端口邻居状态缺失或矛盾")
        if "ospf_lsdb_synced" in typed and ("ospf_lsdb_router_ids" not in typed or "ospf_lsdb_prefixes" not in typed or
                typed["ospf_lsdb_synced"] != all(typed[field][router] == typed[field]["R1"]
                    for field in ("ospf_lsdb_router_ids", "ospf_lsdb_prefixes") for router in ospf_routers)):
            errors.append("OSPF LSDB同步与三节点数据库摘要缺失或矛盾")
        if "ospf_routes" in typed and (set(typed["ospf_routes"]) != ospf_routers or any(
                type(routes) is not list or any(type(route) is not dict
                    or set(route) != {"prefix", "protocol", "route_type", "area", "next_hop", "interface", "cost"}
                    or route["prefix"] not in ospf_prefixes or route["protocol"] != "OSPF"
                    or route["route_type"] != "intra-area" or type(route["area"]) is not int or route["area"] != 0
                    or route["next_hop"] not in ("10.0.12.1", "10.0.12.2", "10.0.23.1", "10.0.23.2")
                    or route["interface"] not in ("GigabitEthernet0/0/1", "GigabitEthernet0/0/2")
                    or type(route["cost"]) is not int or route["cost"] <= 0 for route in routes)
                or len({route["prefix"] for route in routes}) != len(routes) for routes in typed["ospf_routes"].values())):
            typed.pop("ospf_routes")
            errors.append("OSPF路由缺节点/字段或协议、类型、区域、下一跳、开销不符合本fixture")
        ospf_flows = {source + "-to-" + destination for source in ospf_routers for destination in ospf_routers if source != destination}
        if "ospf_flows" in typed and (set(typed["ospf_flows"]) != ospf_flows or any(
                type(flow) is not dict or set(flow) != {"path", "delivered"} or type(flow["path"]) is not list
                or any(type(router) is not str or router not in ospf_routers for router in flow["path"])
                or len(set(flow["path"])) != len(flow["path"]) or type(flow["delivered"]) is not bool
                or flow["path"] and [flow["path"][0], flow["path"][-1]] != name.split("-to-")
                or flow["delivered"] and len(flow["path"]) < 2 for name, flow in typed["ospf_flows"].items())):
            typed.pop("ospf_flows")
            errors.append("OSPF六方向业务观测缺路径/布尔交付或端点不一致")
        data[state_key] = typed
        if "ospf_forwarding_available" in data and "ospf_forwarding_available" in typed and data["ospf_forwarding_available"] != typed["ospf_forwarding_available"]:
            errors.append("OSPF顶层业务与状态业务值矛盾")
        if data.get("ospf_forwarding_available", typed.get("ospf_forwarding_available")) is True and (
                "ospf_flows" not in typed or not all(flow["delivered"] for flow in typed["ospf_flows"].values())):
            errors.append("OSPF业务缺少六个有向请求/返回路径的独立交付证据")
        if data.get("vrrp_forwarding_available", typed.get("vrrp_forwarding_available")) is True and not all(
                typed.get(f"vrrp_{probe}_delivered") is True for probe in ("normal", "failover", "recovery")):
            errors.append("VRRP业务观测缺少正常/故障/恢复的交付判据或互相矛盾")
        if data.get("ethtrunk_forwarding_available", typed.get("ethtrunk_forwarding_available")) is True and not all(
                typed.get(f"ethtrunk_{probe}_delivered") is True for probe in ("normal", "ge1_down", "ge2_down")):
            errors.append("Eth-Trunk业务观测缺少正常/两种成员失效的交付判据或互相矛盾")
        if data.get("stp_forwarding_available", typed.get("stp_forwarding_available")) is True and not all(
                typed.get(field) is True for field in ("stp_loop_free", "stp_normal_delivered",
                                                       "stp_failover_loop_free", "stp_failover_delivered")):
            errors.append("STP业务观测缺少正常/失效无环与帧交付判据或互相矛盾")
        if data.get("dhcp_service_available", typed.get("dhcp_service_available")) is True and not (
                typed.get("lease_status") == "bound" and typed.get("leased_address")
                and typed.get("leased_gateway") and typed.get("leased_dns")
                and typed.get("leased_hours", 0) > 0 and typed.get("leased_prefix", 0) > 0
                and typed.get("gateway_reachable") is True and typed.get("dns_resolved") is True):
            errors.append("DHCP 业务观测缺少完整租约、网关或 DNS 判据，或互相矛盾")
        if data.get("routing_forwarding_available", typed.get("routing_forwarding_available")) is True and not (
                typed.get("normal_active_path") == "primary" and typed.get("failover_active_path") == "backup"
                and typed.get("normal_delivered") is True and typed.get("failover_delivered") is True):
            errors.append("路由业务观测缺少正常/失效路径及交付判据或互相矛盾")
        if data.get("vlan_forwarding_available", typed.get("vlan_forwarding_available")) is True and not all(
                typed.get(field) is True for field in ("vlan10_delivered", "vlan20_delivered", "cross_vlan_isolated")):
            errors.append("VLAN 业务观测缺少帧交付/隔离判据或互相矛盾")
        business = data.get("business_available", typed.get("business_available"))
        if business is True and not all(typed.get(field) is True for field in ("interface_up", "vlan_match", "acl_allows_tcp")):
            errors.append("TCP 业务观测缺少必要条件或互相矛盾")
        authentication = data.get("authentication_available", typed.get("authentication_available"))
        if authentication is True and not (typed.get("ssid") == "Lab-WPA2-Enterprise"
                and typed.get("authentication") in ("wpa2-enterprise", "wpa2-psk")
                and typed.get("encryption") == "ccmp" and typed.get("credential_ready") is True
                and typed.get("interface_up") is True and typed.get("vlan_match") is True):
            errors.append("无线认证观测缺少必要条件或互相矛盾")
    if result.get("error") or result.get("ok") is False:
        errors.append("工具执行失败，不能使用其相邻字段宣告成功")
    if result.get("truncated") is True or result.get("incomplete") is True:
        errors.append("设备输出截断/不完整，需补采观测")
    attachments = {k: v for k, v in result.items() if k not in fields}
    if "error" in result:
        data["error"] = str(result["error"])
    if errors:
        data["evidence_errors"] = errors
        # 任何不可解析结果都不可用于宣布完成，不让相邻的 true 绕过未知字段。
        data["_valid_evidence"] = False
    else:
        data["_valid_evidence"] = True
    if attachments:
        data["raw_attachment"] = attachments
    data["_trust"] = "data_only"
    return vault.redact(data)


def rationale(scenario, step_name):
    """可核查的网络原理说明，不读取/展示模型思维链。"""
    if scenario == "tcp":
        concept = "TCP 是字节流；4 字节长度头界定应用消息，逐条回显与 RTT 才能验证业务收发。"
        timing = "在本步骤的前置条件满足后检查对应观测，再推进后续操作；ping 只证 ICMP，不能替代 TCP 业务。"
        omission = "不验证长度头、消息完整回显和实际会话，就可能把连通或建拓扑误当业务成功。"
    else:
        concept = "WPA2 使用约定的认证与 CCMP；企业模式由 802.1X/EAP 与 RADIUS 判定接入，账户锁定属于另一个条件。"
        timing = "先核对本步骤的配置/认证观测，再检查策略效果；SSID 存在不等于认证业务可用。"
        omission = "跳过认证、安全等级或正常账户对照，会把错误配置/拒绝所有用户误当防御成功。"
    return {"network_concept": concept, "why_now": step_name + "：" + timing, "if_omitted": omission}
