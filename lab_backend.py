"""Deterministic, scoped CLI adapters for the supported teaching labs.

The JSON fixtures are authored simulation transcripts, NOT eNSP recordings or
real-device captures. Only explicit tool calls act on an adapter. ``correct``
is an explicit challenge setup operation, never an automatic repair.
"""

from contextvars import ContextVar
from copy import copy, deepcopy
import ipaddress
import json
from pathlib import Path
import re
import socket
import time


BUSINESS_INTERFACE = "GigabitEthernet0/0/1"
SCENARIO_TEMPLATES = json.loads((Path(__file__).resolve().parent / "scenario_templates.json").read_text(encoding="utf-8"))

FAULT_TEMPLATES = {
    "campus_access_wrong": {
        "field": "campus_access_vlan", "bad_value": 191, "device": "SW1",
        "fix_command": "port default vlan 190", "interface": "GigabitEthernet0/0/1",
        "explanation": "接入PVID错误，客户端广播到不了VLAN190网关；先修L2再查中继。",
    },
    "campus_trunk_missing": {
        "field": "campus_trunk_vlans", "bad_value": [1], "device": "SW1",
        "fix_command": "port trunk allow-pass vlan 190", "interface": "GigabitEthernet0/0/2",
        "explanation": "Trunk缺业务VLAN190，保留管理VLAN1后显式补放行。",
    },
    "campus_route_missing": {
        "field": "campus_default_route", "bad_value": False, "device": "R1",
        "fix_command": "ip route-static 0.0.0.0 0.0.0.0 203.0.113.1", "interface": "GigabitEthernet0/0/2",
        "explanation": "本地跨网段可达不代表有外网路由；缺默认路由不能发往模拟Internet1。",
    },
    "campus_acl_missing": {
        "field": "campus_acl_inbound", "bad_value": False, "device": "R1",
        "fix_command": "traffic-filter inbound acl 3000", "interface": "Vlanif190",
        "explanation": "客户端入方向未挂ACL，业务可能通但SSH及错误源HTTPS未受控。",
    },
    "campus_acl_wrong_direction": {
        "field": "campus_acl_outbound", "bad_value": True, "device": "R1",
        "fix_command": "undo traffic-filter outbound acl 3000", "interface": "Vlanif190",
        "explanation": "请求ACL误挂客户端出方向，TCP回复命中固定deny；添加入方向不会移除错误出方向。",
    },
    "campus_nat_selector_wrong": {
        "field": "campus_nat_prefix", "bad_value": "192.168.191.0/24", "device": "R1",
        "fix_command": "rule 5 permit source 192.168.190.0 0.0.0.255", "interface": "GigabitEthernet0/0/2",
        "explanation": "NAT选择器错配191/24，190客户端未转换，远端没有私网回程；NAT ACL不是丢包策略。",
    },
    "campus_nat_missing": {
        "field": "campus_nat_bound", "bad_value": False, "device": "R1",
        "fix_command": "nat outbound 2000", "interface": "GigabitEthernet0/0/2",
        "explanation": "正确选择器未绑定实际GE2出口，不能形成PAT和回程映射。",
    },
    "relay_client_disabled": {
        "field": "relay_client_enabled", "bad_value": False, "device": "R1",
        "fix_command": "dhcp select relay", "interface": "Vlanif190",
        "explanation": "客户端广播进入Vlanif190；该接口未开relay，其他接口启用不能代替。",
    },
    "relay_wrong_interface": {
        "field": "relay_uplink_enabled", "bad_value": True, "device": "R1",
        "fix_command": "undo dhcp select relay", "interface": "GigabitEthernet0/0/2",
        "explanation": "服务侧GE2误开中继；须显式移除，不可只补客户端接口。",
    },
    "relay_server_wrong": {
        "field": "relay_server", "bad_value": "10.20.0.99", "device": "R1",
        "fix_command": "dhcp relay server-ip 10.20.0.2", "interface": "Vlanif190",
        "explanation": "固定单目标槽指向错误服务器，请求不能到DHCP1；缺失目标同样不能转发。",
    },
    "relay_pool_network": {
        "field": "relay_pool_network", "bad_value": "192.168.191.0/24", "device": "DHCP1",
        "fix_command": "network 192.168.190.0 mask 255.255.255.0", "interface": "GigabitEthernet0/0/1",
        "explanation": "DHCP1按giaddr=192.168.190.1选池，错配191/24无匹配池，不能改选服务器直连池。",
    },
    "relay_pool_gateway": {
        "field": "relay_pool_gateway", "bad_value": "192.168.190.254", "device": "DHCP1",
        "fix_command": "gateway-list 192.168.190.1", "interface": "GigabitEthernet0/0/1",
        "explanation": "远端池下发网关错误；ACK和地址存在不能证明终端跨网段业务可用。",
    },
    "wlan_ap_unregistered": {
        "field": "wlan_ap_authorized", "bad_value": False,
        "fix_command": "ap-id 0 ap-mac 0200-0000-1801", "interface": "Wlan-Radio0/0/0",
        "explanation": "AC未登记固定AP0；CAPWAP传输正常也不能上线提供SSID。",
    },
    "wlan_ssid_disabled": {
        "field": "wlan_ssid_enabled", "bad_value": False,
        "fix_command": "undo ssid disable", "interface": "Wlan-Radio0/0/0",
        "explanation": "SSID服务关闭，终端无法发现；不能用已存在的SSID名称代替服务启用。",
    },
    "wlan_radio_disabled": {
        "field": "wlan_radio_enabled", "bad_value": False,
        "fix_command": "undo radio disable", "interface": "Wlan-Radio0/0/0",
        "explanation": "AP上线但射频未启用，终端仍搜不到SSID。",
    },
    "wlan_cipher_mismatch": {
        "field": "wlan_cipher", "bad_value": "tkip",
        "fix_command": "encryption ccmp", "interface": "Wlan-Radio0/0/0",
        "explanation": "终端只接受CCMP，TKIP的RSN套件不兼容使关联失败。",
    },
    "wlan_psk_mismatch": {
        "field": "wlan_psk_ref", "bad_value": "secret:lab-wlan-obsolete",
        "fix_command": "psk secret:lab-wlan-psk", "interface": "Wlan-Radio0/0/0",
        "explanation": "安全配置引用的凭据与终端不一致；关联可成功，PSK认证仍失败，口令只经secret_ref。",
    },
    "wlan_vlan_missing": {
        "field": "wlan_ac_vlans", "bad_value": [1],
        "fix_command": "port trunk allow-pass vlan 180", "interface": BUSINESS_INTERFACE,
        "explanation": "AC上行未放行业务VLAN180；管理VLAN1仍通、认证成功，但DHCP广播到不了服务器。",
    },
    "ps_disabled": {
        "field": "ps_enabled", "bad_value": False, "fix_command": "port-security enable", "interface": BUSINESS_INTERFACE,
        "explanation": "端口安全未启用，合法与额外来源都可进入；绑定存在不能证明准入生效。",
    },
    "ps_wrong_binding": {
        "field": "ps_static_mac", "bad_value": "0200-0000-0099",
        "fix_command": "undo port-security mac-address 0200-0000-0099 vlan 170", "interface": BUSINESS_INTERFACE,
        "explanation": "错误静态MAC占容量，使第二台合法终端触发违规；先显式undo错误绑定，再port-security mac-address 0200-0000-0011 vlan 170，不能隐式覆盖。",
    },
    "ps_capacity_low": {
        "field": "ps_max_mac", "bad_value": 1, "fix_command": "port-security max-mac-num 2", "interface": BUSINESS_INTERFACE,
        "explanation": "静态A已占一个名额，最大数1使合法B无法学习并触发违规动作。",
    },
    "ps_action_wrong": {
        "field": "ps_violation_action", "bad_value": "restrict", "fix_command": "port-security protect-action shutdown", "interface": BUSINESS_INTERFACE,
        "explanation": "restrict丢弃并报告违规但端口仍up；本实验要求首次违规shutdown并阻断后续所有终端。",
    },
    "nat_acl_wide": {
        "field": "nat_acl_prefix", "bad_value": "192.168.160.0/23",
        "fix_command": "rule 5 permit source 192.168.160.0 0.0.0.255", "interface": "GigabitEthernet0/0/2",
        "explanation": "ACL2000源范围过宽，来宾161/24也会被转换；NAT引用ACL只选转换流，不是丢包过滤器。",
    },
    "nat_wan_missing": {
        "field": "nat_wan_bound", "bad_value": False,
        "fix_command": "nat outbound 2000", "interface": "GigabitEthernet0/0/2",
        "explanation": "实际WAN出口GE2未绑定NAT，私有源未转换；测试远端即使收到请求也没有私有源回程路由。",
    },
    "nat_other_bound": {
        "field": "nat_other_bound", "bad_value": True,
        "fix_command": "undo nat outbound 2000", "interface": "GigabitEthernet0/0/3",
        "explanation": "NAT额外挂在其他实验出口GE3，原路由业务被错误转换；添加GE2绑定不会移除GE3绑定。",
    },
    "nat_session_expired": {
        "field": "nat_tcp_aging_s", "bad_value": 1,
        "fix_command": "nat aging-time tcp 300", "interface": "GigabitEthernet0/0/2",
        "explanation": "TCP表项在逻辑t=1老化，t=10的回复到达时查不到映射；正向转换和曾建表不等于回程还原成功。",
    },
    "acl_rule_shadow": {
        "field": "acl_shadow_permit", "bad_value": True,
        "fix_command": "undo rule 5", "interface": BUSINESS_INTERFACE,
        "explanation": "ACL3000的rule5宽放行先命中，遮蔽隔离主机deny和后续精确许可；须显式删除。",
    },
    "acl_inbound_missing": {
        "field": "acl_inbound_bound", "bad_value": False,
        "fix_command": "traffic-filter inbound acl 3000", "interface": BUSINESS_INTERFACE,
        "explanation": "ACL对象存在但未绑定客户端入方向，未绑定的方向不自动过滤请求。",
    },
    "acl_outbound_misapplied": {
        "field": "acl_outbound_bound", "bad_value": True,
        "fix_command": "undo traffic-filter outbound acl 3000", "interface": BUSINESS_INTERFACE,
        "explanation": "只适用于客户端请求的ACL误挂GE1出方向，服务器回复命中末尾deny；添加入绑定不会移除出绑定。",
    },
    "acl_source_wildcard": {
        "field": "acl_source_wildcard", "bad_value": "0.0.1.255",
        "fix_command": "rule 20 permit tcp source 192.168.140.0 0.0.0.255 destination 192.168.150.10 0 destination-port eq 443",
        "interface": BUSINESS_INTERFACE,
        "explanation": "rule20源通配符0.0.1.255误含141网段，越权HTTPS会通过；应精确到140/24。",
    },
    "route_filter_missing": {
        "field": "route_import_policy_bound", "bad_value": False,
        "fix_command": "import-route static cost 20 type 1 route-policy EXT-ONLY", "interface": BUSINESS_INTERFACE,
        "explanation": "前缀列表和策略存在但未绑定到引入，R2会将禁止前缀也发布为Type5。",
    },
    "route_filter_inverted": {
        "field": "route_import_policy_action", "bad_value": "deny",
        "fix_command": "route-policy EXT-ONLY permit node 10", "interface": BUSINESS_INTERFACE,
        "explanation": "唯一策略节点把匹配的许可前缀deny，连同隐式deny使R2不再引入任何前缀。",
    },
    "route_import_disabled": {
        "field": "route_import_enabled", "bad_value": False,
        "fix_command": "import-route static cost 20 type 1 route-policy EXT-ONLY", "interface": BUSINESS_INTERFACE,
        "explanation": "R2静态引入关闭；R3仍能提供业务路由，不能以业务暂通代替R2的ASBR发布目标。",
    },
    "route_import_metric_high": {
        "field": "route_import_metric", "bad_value": 100,
        "fix_command": "import-route static cost 20 type 1 route-policy EXT-ONLY", "interface": BUSINESS_INTERFACE,
        "explanation": "R2的E1总成本10+100高于R3的20+50，外部路由选中非目标出口。",
    },
    "route_import_type_wrong": {
        "field": "route_import_type", "bad_value": "E2",
        "fix_command": "import-route static cost 20 type 1 route-policy EXT-ONLY", "interface": BUSINESS_INTERFACE,
        "explanation": "R2误用E2，即使外部度量更低也不能优于只读R3的E1路径。",
    },
    "ospf_multi_area_mismatch": {
        "field": "ospf_multi_ge1_area", "bad_value": 2,
        "fix_command": "ospf enable 1 area 1", "interface": BUSINESS_INTERFACE,
        "explanation": "R2 GE1误入Area2，与Area1的R1不相容，普通区域不能接入ABR。",
    },
    "ospf_multi_backbone_missing": {
        "field": "ospf_multi_ge2_area", "bad_value": 1,
        "fix_command": "ospf enable 1 area 0", "interface": "GigabitEthernet0/0/2",
        "explanation": "R2骨干接口误入普通区域，Area1失去通往Area0及Area2的路径，不用虚链路绕过。",
    },
    "ospf_multi_summary_suppressed": {
        "field": "ospf_multi_summary_enabled", "bad_value": False,
        "fix_command": "abr-summary 192.168.110.0 255.255.254.0", "interface": BUSINESS_INTERFACE,
        "explanation": "Area1汇总范围被not-advertise抑制；邻居Full仍可能缺少跨区域路由及回程。",
    },
    "ospf_router_id_conflict": {
        "field": "ospf_router_id", "bad_value": "1.1.1.1",
        "fix_command": "ospf 1 router-id 2.2.2.2", "interface": BUSINESS_INTERFACE,
        "explanation": "R2与R1的Router ID冲突，不能以进程已配置代替唯一的Router-LSA身份。",
    },
    "ospf_area_mismatch": {
        "field": "ospf_ge2_area", "bad_value": 1,
        "fix_command": "ospf enable 1 area 0", "interface": "GigabitEthernet0/0/2",
        "explanation": "R2 GE2误入Area1，与只读R3的Area0不一致，接口Up不等于邻居Full。",
    },
    "ospf_network_type_mismatch": {
        "field": "ospf_ge1_network_type", "bad_value": "nbma",
        "fix_command": "ospf network-type p2p", "interface": BUSINESS_INTERFACE,
        "explanation": "R2 GE1的NBMA默认Hello/Dead 30/120与对端p2p 10/40不兼容。",
    },
    "vrrp_priority_inverted": {
        "field": "vrrp_priority", "bad_value": 90,
        "fix_command": "vrrp vrid 1 priority 150", "interface": BUSINESS_INTERFACE,
        "explanation": "R1优先级90低于R2的100；业务暂时可用不能替代预期主备角色。",
    },
    "vrrp_vip_mismatch": {
        "field": "vrrp_wrong_vip_present", "bad_value": True,
        "fix_command": "undo vrrp vrid 1 virtual-ip 192.168.80.254", "interface": BUSINESS_INTERFACE,
        "explanation": "R1误加额外VIP，须显式删除192.168.80.254并保留正确VIP，不把添加当作替换。",
    },
    "vrrp_preempt_disabled": {
        "field": "vrrp_preempt", "bad_value": False,
        "fix_command": "vrrp vrid 1 preempt-mode timer delay 0", "interface": BUSINESS_INTERFACE,
        "explanation": "R1关闭抢占，故障恢复后R2继续任主；必须另验恢复回切，不能只验接管。",
    },
    "ethtrunk_mode_mismatch": {
        "field": "ethtrunk_mode", "bad_value": "manual",
        "fix_command": "mode lacp-static", "interface": "Eth-Trunk1",
        "explanation": "本端手工模式与对端静态LACP不匹配；链路Up不能证明成员已聚合。",
    },
    "ethtrunk_member_missing": {
        "field": "ethtrunk_member2_group", "bad_value": -1,
        "fix_command": "eth-trunk 1", "interface": "GigabitEthernet0/0/2",
        "explanation": "GE2漏加Eth-Trunk1，正常单成员可通但容量与单链路冗余不达标。",
    },
    "ethtrunk_vlan_missing": {
        "field": "ethtrunk_vlans", "bad_value": [1],
        "fix_command": "port trunk allow-pass vlan 70", "interface": "Eth-Trunk1",
        "explanation": "成员继承的聚合口放行列表缺业务VLAN70；Selected不能代替帧交付。",
    },
    "stp_wrong_root": {
        "field": "stp_priority", "bad_value": 0,
        "fix_command": "stp priority 32768", "interface": BUSINESS_INTERFACE,
        "explanation": "SW3优先级0抢占SW1根桥；根桥目标与暂时能转发不能混为一谈。",
    },
    "stp_path_cost": {
        "field": "stp_direct_cost", "bad_value": 60000,
        "fix_command": "stp cost 20000", "interface": BUSINESS_INTERFACE,
        "explanation": "直连根桥开销60000高于经SW2的40000，导致根端口反常。",
    },
    "stp_port_disabled": {
        "field": "stp_backup_enabled", "bad_value": False,
        "fix_command": "undo stp disable", "interface": "GigabitEthernet0/0/2",
        "explanation": "SW3备用端口不参与STP却直接转发，三角链路不能阻断环路。",
    },
    "dhcp_disabled": {
        "field": "dhcp_enabled", "bad_value": False,
        "fix_command": "dhcp enable", "interface": BUSINESS_INTERFACE,
        "explanation": "DHCP 未启用，地址池存在也不会向终端提供租约。",
    },
    "dhcp_network": {
        "field": "pool_network", "bad_value": "192.168.50.0/24",
        "fix_command": "network 192.168.40.0 mask 255.255.255.0", "interface": BUSINESS_INTERFACE,
        "explanation": "地址池网段不属于客户端所在网段，不能给该终端分配本实验地址。",
    },
    "dhcp_range": {
        "field": "pool_range_blocked", "bad_value": True,
        "fix_command": "undo excluded-ip-address 192.168.40.100 192.168.40.199", "interface": BUSINESS_INTERFACE,
        "explanation": "额外排除了全部100–199可分配地址；须删除这一条错误排除项，不能只重复添加正确范围。",
    },
    "dhcp_gateway": {
        "field": "pool_gateway", "bad_value": "192.168.40.254",
        "fix_command": "gateway-list 192.168.40.1", "interface": BUSINESS_INTERFACE,
        "explanation": "租约中的默认网关错误；收到 ACK 不等于网关业务可用。",
    },
    "dhcp_dns": {
        "field": "pool_dns", "bad_value": "192.168.40.54",
        "fix_command": "dns-list 192.168.40.53", "interface": BUSINESS_INTERFACE,
        "explanation": "租约下发了错误 DNS；获取地址与域名解析必须分别核验。",
    },
    "route_next_hop": {
        "field": "wrong_route_present", "bad_value": True,
        "fix_command": "undo ip route-static 192.168.30.0 255.255.255.0 GigabitEthernet0/0/1 10.0.12.99 preference 5",
        "interface": BUSINESS_INTERFACE,
        "explanation": "更优的错误下一跳路由形成黑洞；须显式删除，不能只添加正确路由。",
    },
    "floating_missing": {
        "field": "backup_route_present", "bad_value": False,
        "fix_command": "ip route-static 192.168.30.0 255.255.255.0 GigabitEthernet0/0/2 10.0.13.2 preference 100",
        "interface": "GigabitEthernet0/0/2",
        "explanation": "浮动路由缺失；正常主路可达不能证明主链路失效后仍可达。",
    },
    "floating_priority": {
        "field": "backup_preference", "bad_value": 30,
        "fix_command": "ip route-static 192.168.30.0 255.255.255.0 GigabitEthernet0/0/2 10.0.13.2 preference 100",
        "interface": "GigabitEthernet0/0/2",
        "explanation": "备路preference 30比主路60更优；应改为100，使正常走主路、故障走备路。",
    },
    "vlan_access_mismatch": {
        "field": "access_vlan", "bad_value": 20,
        "fix_command": "port default vlan 10", "interface": BUSINESS_INTERFACE,
        "explanation": "部门10接入口错划 VLAN20；须恢复 PVID10，而不是修改只读对端。",
    },
    "vlan_trunk_missing": {
        "field": "trunk_vlans", "bad_value": [10],
        "fix_command": "port trunk allow-pass vlan 10 20", "interface": "GigabitEthernet0/0/24",
        "explanation": "Trunk 漏放 VLAN20；VLAN10 可达不能证明两个部门均可达。",
    },
    "vlan_port_mode": {
        "field": "trunk_mode", "bad_value": "access",
        "fix_command": "port link-type trunk", "interface": "GigabitEthernet0/0/24",
        "explanation": "交换机上联仍为 Access，不能按本场景要求传递两个 VLAN 的标签。",
    },
    "shutdown": {
        "field": "interface_up", "bad_value": False,
        "fix_command": "undo shutdown",
        "explanation": "业务接口被管理性关闭；恢复接口是 TCP 连通的必要条件，不等于业务验证通过。",
    },
    "vlan_mismatch": {
        "field": "vlan_match", "bad_value": False,
        "fix_command": "port default vlan 10",
        "explanation": "业务接口处于 VLAN 20，与实验要求的 VLAN 10 不匹配。",
    },
    "acl_deny": {
        "field": "acl_allows_tcp", "bad_value": False,
        "fix_command": "acl permit tcp",
        "explanation": "业务 ACL 拒绝 TCP；ICMP ping 通不能证明 TCP 9000 可用。",
    },
    "ssid_missing": {
        "field": "ssid", "bad_value": "",
        "fix_command": "ssid Lab-WPA2-Enterprise",
        "explanation": "缺少实验 SSID，无线客户端无法选择约定的网络。",
    },
    "authentication_open": {
        "field": "authentication", "bad_value": "open",
        "fix_command": "security-policy wpa2",
        "explanation": "开放认证不满足 WPA2-Enterprise 约束，不能以降低安全等级替代修复。",
    },
    "encryption_none": {
        "field": "encryption", "bad_value": "none",
        "fix_command": "encryption ccmp",
        "explanation": "未加密不满足约定的 CCMP 安全要求。",
    },
    "credential_missing": {
        "field": "credential_ready", "bad_value": False,
        "fix_command": "psk secret:lab-wpa2-psk",
        "explanation": "实验凭据尚未就绪；执行时解析秘密引用，模型与记录只保留引用。",
    },
}

CAPABILITIES = {
    "tcp": {
        "required": ["interface_up", "vlan_match", "acl_allows_tcp", "business_available"],
        "mock": {"supported": True, "source_level": "模拟", "capabilities": ["scoped_cli", "tcp_probe", "fault_injection"]},
        "manual": {"supported": True, "source_level": "人工采集", "requires": ["business_interface_configuration", "tcp_9000_observation"]},
        "real": {"supported": "conditional", "source_level": "实时设备", "requires": ["reachable_console", "recognized_complete_cli", "tcp_9000_probe"]},
        "unsupported": ["wpa3", "arbitrary_devices", "arbitrary_commands", "host_network_changes"],
        "conflicts": [{"requirements": ["business_available=true", "acl_allows_tcp=false"], "explanation": "实验 TCP 成功判据不能与拒绝业务 TCP 同时成立。"}],
    },
    "wpa2": {
        "required": ["ssid", "authentication", "encryption", "credential_ready", "authentication_available"],
        "mock": {"supported": True, "source_level": "模拟", "authentication": ["wpa2-enterprise", "wpa2-psk"], "capabilities": ["scoped_cli", "wlan_authentication_probe", "secret_reference", "fault_injection"]},
        "manual": {"supported": True, "source_level": "人工采集", "requires": ["wireless_security_configuration", "authentication_observation"]},
        "real": {"supported": "conditional", "verified": False, "source_level": "实时设备", "requires": ["reachable_console", "recognized_complete_cli", "authentication_probe"], "limitations": ["both WPA2 modes require explicit real-device evidence; live path untested", "fixture PSK readiness is not a real WPA2-Enterprise/RADIUS implementation"]},
        "authentication": ["wpa2-enterprise", "wpa2-psk"],
        "encryption": ["ccmp"],
        "unsupported": ["wpa3", "real_radius_provisioning", "arbitrary_devices", "arbitrary_commands", "host_network_changes"],
        "conflicts": [
            {"requirements": ["authentication=wpa2-enterprise", "authentication=open"], "explanation": "开放认证违反约定的 WPA2 安全等级，不自动放宽。"},
            {"requirements": ["encryption=ccmp", "encryption=none"], "explanation": "关闭加密违反 CCMP 约束，不自动放宽。"},
        ],
    },
}
CAPABILITIES.update({name: {
    "required": list(template["target_state"]),
    "mock": {"supported": True, "source_level": "模拟", "capabilities": ["scoped_cli", "typed_business_probe", "fault_injection"]},
    "real": {"supported": False, "verified": False, "limitations": ["本场景只有人工编写的模拟 fixture；eNSP 真机未验"]},
    "unsupported": ["arbitrary_devices", "arbitrary_commands", "host_network_changes"],
} for name, template in SCENARIO_TEMPLATES.items()})


DESCRIPTION_SCOPE = ContextVar("lab_command_descriptions", default=None)


class _FixtureAdapter:
    def __init__(self, scenario):
        path = Path(__file__).resolve().parent / "fixtures" / f"{scenario}-cli.json"
        if scenario not in CAPABILITIES or not path.is_file():
            raise ValueError(f"缺少 CLI fixture：不支持场景 {scenario!r}")
        with path.open(encoding="utf-8") as stream:
            self._fixture = json.load(stream)
        self.scenario = scenario
        self.device = self._fixture["device"]
        self.devices = self._fixture.get("devices", [self.device])
        self.interface = self._fixture["interface"]
        self.interfaces = self._fixture.get("interfaces", [self.interface])
        self._exact, self._patterns = {}, {}
        for entry in self._fixture["commands"]:
            device = entry.get("device", self.device)
            self._exact.setdefault((device, entry["command"]), entry)
            if entry.get("pattern"):
                self._patterns.setdefault(device, []).append((re.compile(entry["pattern"]), entry))

    def _entry(self, command, device=None):
        device = self.device if device is None else device
        entry = self._exact.get((device, command))
        if entry is not None:
            return entry
        for pattern, entry in self._patterns.get(device, ()):
            if pattern.fullmatch(command):
                return entry
        return None

    def describe(self, device, command):
        result = {"ok": False, "read_only": False, "device": device,
                  "interface": None, "fields": [], "patch": {}}
        if device not in self.devices:
            result["error"] = f"目标设备不在实验范围内；只允许 {', '.join(self.devices)}"
        elif not isinstance(command, str) or not command or "\n" in command or "\r" in command:
            result["error"] = "CLI 入口只接受单条非空命令，不允许嵌入换行"
        else:
            scope = DESCRIPTION_SCOPE.get()
            if scope is not None:
                key = (self, device, command, self._state.version if self.backend == "mock" else None)
                if key in scope:
                    return scope[key]
            self._describe_command(device, command, result)
            if scope is not None:
                scope[key] = result
        return result

    def _describe_command(self, device, command, result):
        entry = self._entry(command, device)
        if entry is None:
            result["error"] = f"缺少 CLI fixture：场景 {self.scenario} 不支持该命令"
        else:
            patch = deepcopy(entry.get("patch", {}))
            result.update(ok=True, read_only=entry["read_only"],
                          interface=entry.get("interface", self.interface) if entry["business_interface"] else None,
                          fields=list(patch), patch=patch)


def _state_write(method):
    def write(self, *args, **kwargs):
        result = method(self, *args, **kwargs)
        self._owner.version += 1
        return result
    return write


class _StateDict(dict):
    @_state_write
    def __setitem__(self, key, value):
        super().__setitem__(key, self._owner.track(value))

    @_state_write
    def update(self, *args, **kwargs):
        super().update({key: self._owner.track(value) for key, value in dict(*args, **kwargs).items()})

    def setdefault(self, key, default=None, /):
        if key not in self:
            self[key] = default
        return self[key]

    def __ior__(self, other):
        self.update(other)
        return self

    __delitem__ = _state_write(dict.__delitem__)
    clear = _state_write(dict.clear)
    pop = _state_write(dict.pop)
    popitem = _state_write(dict.popitem)

    def __deepcopy__(self, memo):
        return deepcopy(dict(self), memo)


class _StateList(list):
    @_state_write
    def __setitem__(self, index, value):
        super().__setitem__(index, [self._owner.track(item) for item in value] if isinstance(index, slice)
                            else self._owner.track(value))

    @_state_write
    def append(self, value):
        super().append(self._owner.track(value))

    @_state_write
    def extend(self, values):
        super().extend([self._owner.track(value) for value in values])

    @_state_write
    def insert(self, index, value):
        super().insert(index, self._owner.track(value))

    def __iadd__(self, values):
        self.extend(values)
        return self

    def sort(self, *, key=None, reverse=False):
        self[:] = sorted(self, key=key, reverse=reverse)

    __delitem__ = _state_write(list.__delitem__)
    __imul__ = _state_write(list.__imul__)
    clear = _state_write(list.clear)
    pop = _state_write(list.pop)
    remove = _state_write(list.remove)
    reverse = _state_write(list.reverse)

    def __deepcopy__(self, memo):
        return deepcopy(list(self), memo)


class _LabState:
    """One version for the whole JSON state, including nested simulator edits."""

    def __init__(self, values, version):
        self.version = version
        self.derived = None
        self.data = self.track(values)

    def track(self, value):
        if isinstance(value, dict):
            tracked = _StateDict((key, self.track(item)) for key, item in value.items())
        elif isinstance(value, list):
            tracked = _StateList(self.track(item) for item in value)
        else:
            return value
        tracked._owner = self
        return tracked

    def __deepcopy__(self, memo):
        # Clarification trials own their version and do not inherit the live cache.
        return _LabState(self.data, self.version)


class MockEnspAdapter(_FixtureAdapter):
    backend = "mock"
    source_level = "模拟"

    def __init__(self, scenario):
        super().__init__(scenario)
        self._state = _LabState(self._fixture["initial_state"], 1)
        self._relay = MockEnspAdapter("dhcp-relay") if scenario == "campus" else None
        self._addresses, self._networks = {}, {}

    def _address_int(self, address):
        if address not in self._addresses:
            self._addresses[address] = int(ipaddress.IPv4Address(address))
        return self._addresses[address]

    def _network(self, prefix):
        if prefix not in self._networks:
            self._networks[prefix] = ipaddress.ip_network(prefix)
        return self._networks[prefix]

    def _acl_matchers(self, rules):
        # Keep parsed inputs separate from JSON facts; clarification can replace the ordered rule list.
        return [(rule, self._address_int(rule["source"]), 0xffffffff ^ self._address_int(rule["source_wildcard"]),
                 self._address_int(rule["destination"]), 0xffffffff ^ self._address_int(rule["destination_wildcard"]))
                for rule in rules]

    def trial(self):
        trial = copy(self)
        trial._state = deepcopy(self._state)
        # Parsed inputs can grow on a cold trial. Do not populate the live adapter's caches.
        trial._addresses, trial._networks = {}, {}
        return trial

    @property
    def state(self):
        return self._state.data

    @state.setter
    def state(self, values):
        self._state = _LabState(values, self._state.version + 1)

    def snapshot(self):
        return deepcopy(self.state)

    def _describe_command(self, device, command, result):
        super()._describe_command(device, command, result)
        if self.scenario == "port-security" and result["ok"] and "ps_static_mac" in result["patch"]:
            requested, current = result["patch"]["ps_static_mac"], self.state["ps_static_mac"]
            if requested and current not in ("", requested):
                result.update(ok=False, error="本实验只声明一个静态绑定槽；先显式undo错误MAC，不能覆盖或增加第二个静态绑定")
            elif not requested and current not in ("", "0200-0000-0099"):
                result.update(ok=False, error="该undo只删除0200-0000-0099；不能删除已有合法绑定")

    def _values(self):
        state = self._state
        version = state.version
        cached = state.derived
        if cached is None or cached[0] != version:
            cached = (version, self._compute_values(dict(state.data)))
            state.derived = cached
        return cached[1]

    def _compute_values(self, values):
        if self.scenario == "campus":
            vlan = (values["campus_access_up"] and values["campus_trunk_up"]
                    and values["campus_access_vlan"] == 190 and 190 in values["campus_trunk_vlans"])
            matchers = self._acl_matchers(self._fixture["rules"])
            decisions = {}
            for name, packet in self._fixture["test_packets"].items():
                src, dst = self._address_int(packet["source"]), self._address_int(packet["destination"])
                decisions[name] = {}
                for direction in ("inbound", "outbound"):
                    rule_id, action = 0, "permit"
                    source, destination, port = (src, dst, packet["destination_port"]) if direction == "inbound" else (dst, src, 50000)
                    if values["campus_acl_" + direction]:
                        for rule, rule_src, src_mask, rule_dst, dst_mask in matchers:
                            if (rule["protocol"] in ("ip", packet["protocol"]) and rule["destination_port"] in (0, port)
                                    and (source ^ rule_src) & src_mask == 0 and (destination ^ rule_dst) & dst_mask == 0):
                                rule_id, action = rule["id"], rule["action"]
                                break
                    decisions[name][direction] = (rule_id, action)
            # Reuse the existing relay probe with this topology's effective L2/ACL path; never mutate campus state.
            relay = self._relay
            relay_values = {key: values.get(key, initial) for key, initial in relay.state.items()}
            relay_values["relay_client_up"] &= vlan
            relay_values["relay_service_forwarding"] &= decisions["service"]["inbound"][1] == "permit"
            relay_values["relay_service_return_ready"] &= decisions["service"]["outbound"][1] == "permit"
            observed = relay._compute_values(relay_values)
            values.update({key: value for key, value in observed.items() if key.startswith("relay_") or key == "dhcp_relay_available"})
            lease = values["relay_lease"]
            ready = bool(lease) and lease["gateway"] == "192.168.190.1"
            route = values["campus_default_route"] and values["campus_wan_up"]
            outbound = ready and route and values["campus_wan_forwarding"] and decisions["internet"]["inbound"][1] == "permit"
            translated = (outbound and values["campus_nat_bound"] and values["campus_nat_state_ready"]
                          and ipaddress.ip_address(lease["address"]) in self._network(values["campus_nat_prefix"]))
            sessions = ([{"protocol": "tcp", "inside_ip": lease["address"], "inside_port": 50000, "public_ip": "203.0.113.2",
                          "public_port": 40000, "remote_ip": "198.51.100.10", "remote_port": 443,
                          "interface": "GigabitEthernet0/0/2"}] if translated else [])
            wire_ip, wire_port = ("203.0.113.2", 40000) if translated else (lease.get("address", ""), 50000)
            request = outbound and values["campus_external_up"]
            arrived = request and translated and values["campus_external_return_ready"]
            session = next((item for item in sessions if arrived and (item["protocol"], item["public_ip"], item["public_port"],
                            item["remote_ip"], item["remote_port"], item["interface"]) ==
                           ("tcp", wire_ip, wire_port, "198.51.100.10", 443, "GigabitEthernet0/0/2")), None)
            reply = session is not None and decisions["internet"]["outbound"][1] == "permit"
            internet = {"source": lease.get("address", ""), "source_port": 50000, "destination": "198.51.100.10",
                        "destination_port": 443, "protocol": "tcp", "translated": translated,
                        "wire_source": wire_ip, "wire_source_port": wire_port, "request_delivered": request,
                        "reply_arrived": arrived, "session_hit": session is not None,
                        "return_destination": session["inside_ip"] if session else "", "return_port": session["inside_port"] if session else 0,
                        "reply_delivered": reply}
            flows = {}
            for name, packet in self._fixture["test_packets"].items():
                rule_id, action = decisions[name]["inbound"] if ready else (0, "not-reached")
                delivered = (request if name == "internet" else ready and action == "permit"
                             and self.state["relay_service_up"] and self.state["relay_service_forwarding"])
                back_rule, back_action = decisions[name]["outbound"] if delivered else (0, "not-reached")
                back = reply if name == "internet" else delivered and back_action == "permit" and self.state["relay_service_return_ready"]
                flows[name] = {key: value for key, value in packet.items() if key != "expected_action"}
                flows[name].update(reached=ready, inbound_rule=rule_id, inbound_action=action, outbound_rule=back_rule,
                                   outbound_action=back_action, request_delivered=delivered, reply_delivered=back)
            policy = ready and all(flows[name]["inbound_action"] == packet["expected_action"]
                                   for name, packet in self._fixture["test_packets"].items())
            values.update(campus_vlan_passes=vlan,
                          campus_routes=[{"destination": "0.0.0.0/0", "next_hop": "203.0.113.1", "interface": "GigabitEthernet0/0/2"}] if route else [],
                          campus_nat_sessions=sessions, campus_internet_flow=internet, campus_acl_flows=flows,
                          campus_acl_policy_enforced=policy,
                          campus_business_available=values["dhcp_relay_available"] and reply and policy,
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "dhcp-relay":
            forwarded = values["relay_client_up"] and values["relay_client_enabled"]
            giaddr = "192.168.190.1" if forwarded else ""
            received = (forwarded and values["relay_server"] == "10.20.0.2" and values["relay_transport_up"]
                        and values["relay_request_allowed"] and values["relay_server_up"])
            # DHCP1 selects by the relay's giaddr, never its own receiving interface's subnet.
            pools = {"CLIENT190": values["relay_pool_network"], "SERVER": "10.20.0.0/24"}
            pool = next((name for name, network in pools.items()
                         if received and ipaddress.ip_address(giaddr) in ipaddress.ip_network(network)), "")
            offered = pool == "CLIENT190" and values["relay_pool_free"]
            returned = offered and values["relay_server_return_ready"] and values["relay_offer_allowed"]
            ack = returned and values["relay_ack_allowed"]
            lease = ({"address": str(ipaddress.ip_network(values["relay_pool_network"])[100]), "prefix": 24,
                      "gateway": values["relay_pool_gateway"], "dns": "10.20.0.53", "hours": 24} if ack else {})
            request = (ack and values["relay_pool_gateway"] == "192.168.190.1"
                       and values["relay_service_up"] and values["relay_service_forwarding"])
            reply = request and values["relay_service_return_ready"]
            flow = {"source": lease.get("address", ""), "destination": "10.20.0.10", "protocol": "tcp",
                    "destination_port": 443, "request_delivered": request, "reply_delivered": reply}
            values.update(relay_giaddr=giaddr, relay_request_received=received, relay_selected_pool=pool,
                          relay_offer_returned=returned, relay_ack_delivered=ack, relay_lease=lease, relay_flow=flow,
                          dhcp_relay_available=reply, device=self.device, interface=self.interface,
                          provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "wlan":
            online = values["wlan_ap_authorized"] and values["wlan_control_up"] and values["wlan_ap_uplink_up"]
            visible = online and values["wlan_ssid_enabled"] and values["wlan_radio_enabled"]
            association = ("not-visible" if not visible else "cipher-mismatch" if values["wlan_cipher"] != "ccmp"
                           else "rejected" if not values["wlan_client_ready"] else "associated")
            authentication = ("not-associated" if association != "associated" else "success"
                              if values["wlan_psk_ref"] == "secret:lab-wlan-psk" else "psk-mismatch")
            vlan = values["wlan_ap_uplink_up"] and all(180 in values[field] for field in ("wlan_ac_vlans", "wlan_ap_vlans"))
            discover = authentication == "success" and vlan
            offer = discover and values["wlan_dhcp_server_up"]
            bound = offer and values["wlan_dhcp_ack_allowed"]
            lease = ({"address": "192.168.180.100", "prefix": 24, "gateway": "192.168.180.1",
                      "dns": "192.168.180.53", "hours": 24} if bound else {})
            request = bound and values["wlan_service_up"]
            reply = request and values["wlan_return_ready"]
            flow = {"source": lease.get("address", ""), "destination": "192.168.180.10", "protocol": "tcp",
                    "destination_port": 443, "request_delivered": request, "reply_delivered": reply}
            values.update(wlan_ap_state="online" if online else "offline", wlan_ssid_visible=visible,
                          wlan_association=association, wlan_authentication=authentication, wlan_vlan_passes=vlan,
                          wlan_address_state="bound" if bound else "no-ack" if offer else "no-offer" if discover else "no-discover",
                          wlan_lease=lease, wlan_flow=flow, wlan_business_available=reply,
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "port-security":
            secure = ([{"mac": values["ps_static_mac"], "type": "static"}]
                      if values["ps_enabled"] and values["ps_static_mac"] else [])
            port = "up" if values["ps_access_up"] else "down"
            frames, counters = {}, {"reported_violations": 0, "notifications": 0, "dropped_frames": 0}
            # One explicit probe owns one ordered sequence; shutdown is never reset inside it.
            for name, mac in self._fixture["frames"].items():
                arrived, admitted, violation = values["ps_access_up"], False, False
                if port != "up":
                    decision = port
                elif not values["ps_enabled"]:
                    decision, admitted = "unsecured", True
                elif any(entry["mac"] == mac for entry in secure):
                    decision, admitted = "secure", True
                elif len(secure) < values["ps_max_mac"]:
                    secure.append({"mac": mac, "type": "dynamic"})
                    decision, admitted = "learned", True
                else:
                    decision, violation = values["ps_violation_action"], True
                    if decision in ("restrict", "shutdown"):
                        counters["reported_violations"] += 1
                        counters["notifications"] += 1
                    if decision == "shutdown":
                        port = "error-down"
                counters["dropped_frames"] += int(arrived and not admitted)
                frames[name] = {"mac": mac, "arrived": arrived, "decision": decision, "violation": violation,
                                "admitted": admitted, "delivered": admitted and values["ps_uplink_up"] and values["ps_forwarding"]
                                and values["ps_receiver_ready"] and values["ps_reply_ready"], "port_state": port}
            values.update(ps_secure_macs=secure, ps_frames=frames, ps_port_state=port, ps_counters=counters,
                          port_security_legitimate_available=all(frames[name]["delivered"] for name in ("legal-a", "legal-b")),
                          port_security_enforced=frames["rogue-first"]["decision"] == "shutdown"
                              and all(frames[name]["decision"] == "error-down" for name in ("rogue-repeat", "legal-after")),
                          ps_enable_cli=" port-security enable" if values["ps_enabled"] else " # port-security disabled",
                          ps_static_cli=(" port-security mac-address " + values["ps_static_mac"] + " vlan 170") if values["ps_static_mac"] else " # no static secure MAC",
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "nat":
            prefix = ipaddress.ip_network(values["nat_acl_prefix"])
            bindings = {"GigabitEthernet0/0/2": 2000 if values["nat_wan_bound"] else 0,
                        "GigabitEthernet0/0/3": 2000 if values["nat_other_bound"] else 0}
            matches, created, flows = {}, [], {}
            for name, packet in self._fixture["test_packets"].items():
                flow = {key: packet[key] for key in ("source", "source_port", "destination", "destination_port", "protocol", "egress")}
                matches[name] = ipaddress.ip_address(packet["source"]) in prefix
                link = "wan" if packet["egress"] == "GigabitEthernet0/0/2" else "lab"
                reached = values["nat_links_up"]["clients"] and values["nat_links_up"][link] and values["nat_request_forwarding"]
                translated = reached and matches[name] and bool(bindings[packet["egress"]])
                wire_ip, wire_port = packet["source"], packet["source_port"]
                if translated:
                    wire_ip = self._fixture["outbound_addresses"][packet["egress"]]
                    wire_port = 40000 + len(created)
                    created.append({"flow": name, "protocol": packet["protocol"], "inside_ip": packet["source"],
                                    "inside_port": packet["source_port"], "public_ip": wire_ip, "public_port": wire_port,
                                    "remote_ip": packet["destination"], "remote_port": packet["destination_port"],
                                    "interface": packet["egress"], "expires_at_s": values["nat_tcp_aging_s"]})
                flow.update(acl_match=matches[name], translated=translated, wire_source=wire_ip, wire_source_port=wire_port,
                            request_delivered=reached and values["nat_receivers_ready"])
                flows[name] = flow
            # Each explicit probe owns an isolated logical clock, not persistent sessions or a timer thread.
            active = [session for session in created if session["expires_at_s"] > 10]
            expired = [session["flow"] for session in created if session["expires_at_s"] <= 10]
            for flow in flows.values():
                wan = flow["egress"] == "GigabitEthernet0/0/2"
                arrived = (flow["request_delivered"] and values["nat_reply_forwarding"]
                           and (flow["translated"] and values["nat_upstream_return_route"] if wan else True))
                # Reverse lookup uses the external tuple; the inside endpoint comes from the found entry.
                session = next((entry for entry in active if arrived and flow["translated"]
                                and (entry["protocol"], entry["public_ip"], entry["public_port"], entry["remote_ip"],
                                     entry["remote_port"], entry["interface"]) == (flow["protocol"], flow["wire_source"],
                                     flow["wire_source_port"], flow["destination"], flow["destination_port"], flow["egress"])), None)
                return_ip, return_port = "", 0
                if session:
                    return_ip, return_port = session["inside_ip"], session["inside_port"]
                elif arrived and not flow["translated"]:
                    return_ip, return_port = flow["source"], flow["source_port"]
                flow.update(reply_arrived=arrived, session_hit=session is not None,
                            return_destination=return_ip, return_port=return_port,
                            delivered=arrived and return_ip == flow["source"] and return_port == flow["source_port"]
                                      and values["nat_lan_return_ready"] and values["nat_links_up"]["clients"])
            unsolicited = {"protocol": "tcp", "source": "198.51.100.10", "source_port": 443,
                           "destination": "203.0.113.2", "destination_port": 49999, "interface": "GigabitEthernet0/0/2",
                           "arrived": values["nat_links_up"]["wan"] and values["nat_reply_forwarding"] and values["nat_upstream_return_route"]}
            session = next((entry for entry in active if unsolicited["arrived"]
                            and (entry["protocol"], entry["public_ip"], entry["public_port"], entry["remote_ip"],
                                 entry["remote_port"], entry["interface"]) == (unsolicited["protocol"], unsolicited["destination"],
                                 unsolicited["destination_port"], unsolicited["source"], unsolicited["source_port"], unsolicited["interface"])), None)
            unsolicited.update(session_hit=session is not None,
                               return_destination=session["inside_ip"] if session else "", return_port=session["inside_port"] if session else 0,
                               delivered=session is not None and values["nat_lan_return_ready"] and values["nat_links_up"]["clients"])
            values.update(nat_acl_matches=matches, nat_bindings=bindings, nat_created_sessions=created, nat_sessions=active,
                          nat_expired_sessions=expired, nat_flows=flows, nat_unsolicited_reply=unsolicited,
                          nat_forwarding_available=all(flows[name]["delivered"] for name, packet in self._fixture["test_packets"].items()
                                                       if packet["required_exchange"]),
                          nat_scope_enforced=all(flows[name]["translated"] == packet["expected_translated"]
                                                 for name, packet in self._fixture["test_packets"].items())
                                             and not unsolicited["session_hit"] and not unsolicited["delivered"],
                          nat_acl_address=str(prefix.network_address), nat_acl_wildcard=str(prefix.hostmask),
                          nat_wan_cli=" nat outbound 2000" if values["nat_wan_bound"] else " # no NAT binding",
                          nat_other_cli=" nat outbound 2000" if values["nat_other_bound"] else " # no NAT binding",
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "acl":
            rules = deepcopy(self._fixture["rules"])
            if values["acl_shadow_permit"]:
                rules.insert(0, deepcopy(self._fixture["shadow_rule"]))
            for rule in rules:
                if rule["id"] == 20:
                    rule["source_wildcard"] = values["acl_source_wildcard"]
            matchers = self._acl_matchers(rules)
            bindings = {direction: 3000 if values["acl_" + direction + "_bound"] else 0
                        for direction in ("inbound", "outbound")}
            hits = {direction: {str(rule["id"]): 0 for rule in rules} for direction in bindings}
            flows = {}
            for name, packet in self._fixture["test_packets"].items():
                flow = {key: packet[key] for key in ("source", "destination", "protocol", "destination_port")}
                src, dst = self._address_int(packet["source"]), self._address_int(packet["destination"])
                request_delivered = False
                for direction in ("inbound", "outbound"):
                    reached = values["acl_links_up"]["clients"] if direction == "inbound" else request_delivered
                    rule_id, action = 0, "permit" if reached else "not-reached"
                    source, destination, port = (src, dst, packet["destination_port"]) if direction == "inbound" else (dst, src, 50000)
                    if reached and bindings[direction]:
                        # First match wins. The fixed final rule explicitly denies all IP.
                        for rule, rule_src, src_mask, rule_dst, dst_mask in matchers:
                            if (rule["protocol"] in ("ip", packet["protocol"])
                                    and rule["destination_port"] in (0, port)
                                    and (source ^ rule_src) & src_mask == 0 and (destination ^ rule_dst) & dst_mask == 0):
                                rule_id, action = rule["id"], rule["action"]
                                hits[direction][str(rule_id)] += 1
                                break
                    flow[direction + "_rule"], flow[direction + "_action"] = rule_id, action
                    if direction == "inbound":
                        request_delivered = (action == "permit" and values["acl_links_up"]["servers"]
                                             and values["acl_request_forwarding"] and values["acl_receivers_ready"])
                        flow["request_delivered"] = request_delivered
                    else:
                        flow["delivered"] = request_delivered and action == "permit" and values["acl_reply_forwarding"]
                flows[name] = flow
            rules_cli = []
            for rule in rules:
                line = " rule {id} {action} {protocol} source {source} {source_wildcard} destination {destination} {destination_wildcard}".format_map(rule)
                if rule["destination_port"]:
                    line += " destination-port eq " + str(rule["destination_port"])
                rules_cli.append(line)
            values.update(acl_rules=rules, acl_bindings=bindings, acl_rule_hits=hits, acl_flows=flows,
                          acl_forwarding_available=all(flows[name]["delivered"] for name, packet in self._fixture["test_packets"].items()
                                                       if packet["expected_action"] == "permit"),
                          acl_policy_enforced=all(flows[name]["inbound_action"] == packet["expected_action"]
                                                  for name, packet in self._fixture["test_packets"].items()),
                          acl_rules_cli="\n".join(rules_cli),
                          acl_bindings_cli="\n".join(" traffic-filter " + direction + " acl 3000" for direction in bindings if bindings[direction]),
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "route-import":
            routers = ("R1", "R2", "R3")
            allowed = ("198.51.100.0/24", "203.0.113.0/24")
            ids = {"R2": "2.2.2.2", "R3": "3.3.3.3"}
            neighbors, graph = {}, {router: [] for router in routers}
            for peer, local_port in (("R2", "R1-GE1"), ("R3", "R1-GE2")):
                link = "R1-" + peer
                state = ("Down" if not values["route_import_links_up"][link]
                         else "Exchange" if not values["route_import_db_exchange_ready"][link] else "Full")
                neighbors[local_port] = neighbors[peer + "-GE1"] = state
                if state == "Full":
                    graph["R1"].append(peer)
                    graph[peer].append("R1")
            paths = {}
            for source in routers:
                shortest, queue = {source: [source]}, [source]
                for current in queue:
                    for peer in graph[current]:
                        if peer not in shortest:
                            shortest[peer] = shortest[current] + [peer]
                            queue.append(peer)
                paths[source] = shortest
            sources = {router: [{"prefix": prefix, "protocol": "Static", "next_hop": hop,
                                 "interface": "GigabitEthernet0/0/2", "preference": 60}
                                for prefix, present in sorted(values["route_import_static_present"][router].items())
                                if present and values["route_import_links_up"][router + "-X1"]]
                       for router, hop in (("R2", "192.0.2.2"), ("R3", "192.0.2.6"))}
            decisions = {prefix: "permit" if not values["route_import_policy_bound"] or (
                            values["route_import_policy_action"] == "permit" and prefix in allowed) else "deny"
                         for prefix in sorted(values["route_import_static_present"]["R2"])}
            peer = values["route_import_peer"]
            roles = {"R1": False, "R2": values["route_import_enabled"], "R3": peer["enabled"]}
            originated = {router: [{"prefix": route["prefix"], "advertising_router": ids[router],
                                    "route_type": route_type, "metric": metric}
                                   for route in sources[router] if roles[router]
                                   and (router == "R3" or decisions[route["prefix"]] == "permit")]
                          for router, route_type, metric in (("R2", values["route_import_type"], values["route_import_metric"]),
                                                            ("R3", peer["route_type"], peer["metric"]))}
            lsdb = {observer: sorted([lsa for router in paths[observer] for lsa in originated.get(router, [])],
                                     key=lambda lsa: (lsa["prefix"], lsa["advertising_router"]))
                    for observer in routers}
            candidates = []
            for lsa in lsdb["R1"]:
                asbr = next(router for router, rid in ids.items() if rid == lsa["advertising_router"])
                internal = sum(values["route_import_internal_costs"]["-".join(sorted((left, right)))]
                               for left, right in zip(paths["R1"][asbr], paths["R1"][asbr][1:]))
                candidates.append({**lsa, "protocol": "OSPF", "internal_cost": internal,
                                   "cost": lsa["metric"] + internal if lsa["route_type"] == "E1" else lsa["metric"],
                                   "next_hop": "10.0.12.2" if asbr == "R2" else "10.0.13.2",
                                   "interface": "GigabitEthernet0/0/1" if asbr == "R2" else "GigabitEthernet0/0/2"})
            # Type outranks metric: E1 uses total cost; E2 uses external then internal cost.
            selected = {}
            for route in sorted(candidates, key=lambda item: (item["route_type"] != "E1", item["cost"],
                                                               item["internal_cost"], item["advertising_router"])):
                selected.setdefault(route["prefix"], route)
            routes = [selected[prefix] for prefix in sorted(selected)]
            leaked = {router: sorted({lsa["prefix"] for lsa in entries if lsa["prefix"] not in allowed}
                                     | {route["prefix"] for route in routes if router == "R1" and route["prefix"] not in allowed})
                      for router, entries in lsdb.items()}
            # Return reachability is computed separately, not inferred by reversing the request.
            returning = ["X1"]
            if values["route_import_return_ready"] and values["route_import_links_up"]["R2-X1"]:
                returning.append("R2")
                if values["route_import_client_advertised"] and "R1" in paths["R2"]:
                    returning.append("R1")
            flows = {}
            for name, address in (("service-a-low", "198.51.100.10"), ("service-a-high", "198.51.100.200"),
                                  ("service-b", "203.0.113.10")):
                destination, path, matched = ipaddress.ip_address(address), ["R1"], ""
                matches = [route for route in routes if destination in self._network(route["prefix"])]
                if matches:
                    route = max(matches, key=lambda item: self._network(item["prefix"]).prefixlen)
                    matched = route["prefix"]
                    asbr = next(router for router, rid in ids.items() if rid == route["advertising_router"])
                    path.extend(paths["R1"][asbr][1:])
                    if any(destination in self._network(source["prefix"]) for source in sources[asbr]):
                        path.append("X1")
                delivered = (path[-1] == "X1" and returning[-1] == "R1" and values["route_import_client_up"]
                             and values["route_import_services_up"][name]
                             and all(values["route_import_forwarding_allows"]["-".join(sorted((left, right)))]
                                     for walked in (path, returning) for left, right in zip(walked, walked[1:])))
                flows[name] = {"destination": address, "matched_prefix": matched, "path": path,
                               "return_path": list(returning), "delivered": delivered}
            import_line = "import-route static cost {} type {}{}".format(
                values["route_import_metric"], 1 if values["route_import_type"] == "E1" else 2,
                " route-policy EXT-ONLY" if values["route_import_policy_bound"] else "")
            values.update(route_import_asbr_roles=roles, route_import_neighbors=neighbors, route_import_source_routes=sources,
                          route_import_filter_decisions=decisions, route_import_type5_lsdb=lsdb,
                          route_import_candidates=candidates, route_import_routes=routes, route_import_leaked_prefixes=leaked,
                          route_import_flows=flows, route_import_forwarding_available=all(flow["delivered"] for flow in flows.values()),
                          route_import_no_leak=not any(leaked.values()),
                          route_import_line=import_line if values["route_import_enabled"] else "# disabled; saved inactive " + import_line,
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "ospf-multi":
            routers = ("R1", "R2", "R3", "R4")
            ids = values["ospf_multi_router_ids"]
            areas = {"R1-GE1": 1, "R2-GE1": values["ospf_multi_ge1_area"],
                     "R2-GE2": values["ospf_multi_ge2_area"], "R3-GE1": 0, "R3-GE2": 2, "R4-GE1": 2}
            attached = {router: {area for port, area in areas.items() if port.startswith(router + "-")}
                        for router in routers}
            graphs = {area: {router: [] for router in routers if area in attached[router]} for area in (0, 1, 2)}
            neighbors, next_hops, ip_routers = {}, {}, {}
            for left, right, lport, rport, lip, rip in (
                    ("R1", "R2", "R1-GE1", "R2-GE1", "10.0.12.1", "10.0.12.2"),
                    ("R2", "R3", "R2-GE2", "R3-GE1", "10.0.23.1", "10.0.23.2"),
                    ("R3", "R4", "R3-GE2", "R4-GE1", "10.0.34.1", "10.0.34.2")):
                link = left + "-" + right
                state = ("Down" if not values["ospf_multi_links_up"][link] or areas[lport] != areas[rport]
                         else "Exchange" if not values["ospf_multi_db_exchange_ready"][link] else "Full")
                neighbors[lport] = neighbors[rport] = state
                if state == "Full":
                    graphs[areas[lport]][left].append(right)
                    graphs[areas[rport]][right].append(left)
                next_hops[left, right] = ("GigabitEthernet0/0/" + lport.split("GE")[1], rip)
                next_hops[right, left] = ("GigabitEthernet0/0/" + rport.split("GE")[1], lip)
                ip_routers[lip], ip_routers[rip] = left, right
            lans = {"LAN110": ("R1", 1, "192.168.110.0/24"), "LAN111": ("R1", 1, "192.168.111.0/24"),
                    "LAN120": ("R4", 2, "192.168.120.0/24")}
            paths, intra = {}, {router: {} for router in routers}
            type1 = {router: {} for router in routers}
            type3 = {router: {str(area): [] for area in sorted(attached[router])} for router in routers}
            # Type1 flooding and SPF are confined to each area, never the combined chain.
            for area, graph in graphs.items():
                paths[area] = {}
                for source in graph:
                    shortest, queue = {source: [source]}, [source]
                    for current in queue:
                        for peer in graph[current]:
                            if peer not in shortest:
                                shortest[peer] = shortest[current] + [peer]
                                queue.append(peer)
                    paths[area][source] = shortest
                    intra[source][area] = {prefix: (10 * (len(shortest[owner]) - 1) + 1, shortest[owner])
                                           for lan, (owner, lan_area, prefix) in lans.items()
                                           if lan_area == area and owner in shortest and values["ospf_multi_lan_advertised"][lan]}
                    type1[source][str(area)] = {"router_ids": sorted(ids[peer] for peer in shortest),
                                               "prefixes": sorted(intra[source][area])}
            roles = {router: 0 in attached[router] and len(attached[router]) > 1 for router in routers}
            originated = []
            for abr, area in (("R2", 1), ("R3", 2)):
                if not roles[abr] or area not in intra[abr]:
                    continue
                entries = intra[abr][area]
                if abr == "R2":
                    costs = [cost for prefix, (cost, _) in entries.items()
                             if prefix in ("192.168.110.0/24", "192.168.111.0/24")]
                    if values["ospf_multi_summary_enabled"] and costs:
                        originated.append((area, {"prefix": "192.168.110.0/23", "advertising_router": ids[abr], "metric": max(costs)}))
                else:
                    originated.extend((area, {"prefix": prefix, "advertising_router": ids[abr], "metric": cost})
                                      for prefix, (cost, _) in entries.items())
            by_id = {rid: router for router, rid in ids.items()}
            for origin_area, lsa in originated:
                abr = by_id[lsa["advertising_router"]]
                for observer in paths[0][abr]:
                    type3[observer]["0"].append(lsa)
                for exit_abr in ("R2", "R3"):
                    if exit_abr == abr or not roles[exit_abr] or exit_abr not in paths[0][abr]:
                        continue
                    for area in sorted(attached[exit_abr] - {0, origin_area}):
                        regenerated = {"prefix": lsa["prefix"], "advertising_router": ids[exit_abr],
                                       "metric": lsa["metric"] + 10 * (len(paths[0][abr][exit_abr]) - 1)}
                        for observer in paths[area][exit_abr]:
                            type3[observer][str(area)].append(regenerated)
            routes = {}
            for source in routers:
                candidates = []
                for area, entries in intra[source].items():
                    for prefix, (cost, path) in entries.items():
                        if len(path) > 1:
                            interface, next_hop = next_hops[source, path[1]]
                            candidates.append({"prefix": prefix, "protocol": "OSPF", "route_type": "intra-area",
                                               "area": area, "next_hop": next_hop, "interface": interface, "cost": cost})
                for area, entries in type3[source].items():
                    entries.sort(key=lambda lsa: (lsa["prefix"], lsa["advertising_router"]))
                    for lsa in entries:
                        abr = by_id[lsa["advertising_router"]]
                        if abr == source:
                            continue
                        path = paths[int(area)][source][abr]
                        interface, next_hop = next_hops[source, path[1]]
                        candidates.append({"prefix": lsa["prefix"], "protocol": "OSPF", "route_type": "inter-area",
                                           "area": int(area), "next_hop": next_hop, "interface": interface,
                                           "cost": lsa["metric"] + 10 * (len(path) - 1)})
                selected = {}
                for route in sorted(candidates, key=lambda item: (item["route_type"] != "intra-area", item["cost"], item["area"])):
                    selected.setdefault(route["prefix"], route)
                routes[source] = [selected[prefix] for prefix in sorted(selected)]
            flow_paths = {}
            for source in lans:
                for destination in lans:
                    if source == destination:
                        continue
                    path = [lans[source][0]]
                    destination_net = self._network(lans[destination][2])
                    while path[-1] != lans[destination][0]:
                        matches = [route for route in routes[path[-1]]
                                   if destination_net.subnet_of(self._network(route["prefix"]))]
                        if not matches:
                            break
                        route = max(matches, key=lambda item: self._network(item["prefix"]).prefixlen)
                        peer = ip_routers[route["next_hop"]]
                        if peer in path:
                            break
                        path.append(peer)
                    flow_paths[source, destination] = path
            flows = {}
            for (source, destination), path in flow_paths.items():
                returning = flow_paths[destination, source]
                delivered = (path[-1] == lans[destination][0] and returning[-1] == lans[source][0]
                             and values["ospf_multi_lan_links_up"][source] and values["ospf_multi_lan_links_up"][destination]
                             and all(values["ospf_multi_forwarding_allows"]["-".join(sorted((left, right)))]
                                     for walked in (path, returning) for left, right in zip(walked, walked[1:])))
                flows[source + "-to-" + destination] = {"path": path, "return_path": returning, "delivered": delivered}
            values.update(
                ospf_multi_interface_areas=areas, ospf_multi_abr_roles=roles, ospf_multi_neighbors=neighbors,
                ospf_multi_all_full=all(state == "Full" for state in neighbors.values()),
                ospf_multi_backbone_connected=neighbors["R2-GE2"] == "Full",
                ospf_multi_type1_lsdb=type1, ospf_multi_type3_lsdb=type3, ospf_multi_routes=routes, ospf_multi_flows=flows,
                ospf_multi_forwarding_available=all(flow["delivered"] for flow in flows.values()),
                ospf_multi_summary_suffix="" if values["ospf_multi_summary_enabled"] else " not-advertise",
                device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "ospf-single":
            routers = ("R1", "R2", "R3")
            ids = {"R1": values["ospf_peer_router_ids"]["R1"], "R2": values["ospf_router_id"],
                   "R3": values["ospf_peer_router_ids"]["R3"]}
            unique = len(set(ids.values())) == len(routers)
            areas = {"R1-GE1": 0, "R2-GE1": 0, "R2-GE2": values["ospf_ge2_area"], "R3-GE1": 0}
            networks = {"R1-GE1": "p2p", "R2-GE1": values["ospf_ge1_network_type"],
                        "R2-GE2": "p2p", "R3-GE1": "p2p"}
            neighbors, graph, next_hops = {}, {router: [] for router in routers}, {}
            for left, right, lport, rport, lip, rip in (
                    ("R1", "R2", "R1-GE1", "R2-GE1", "10.0.12.1", "10.0.12.2"),
                    ("R2", "R3", "R2-GE2", "R3-GE1", "10.0.23.1", "10.0.23.2")):
                link = left + "-" + right
                # This fixture's NBMA/p2p mismatch also has incompatible default Hello timers.
                state = ("Down" if not unique or not values["ospf_links_up"][link]
                         or areas[lport] != areas[rport] or networks[lport] != networks[rport]
                         else "Exchange" if not values["ospf_db_exchange_ready"][link] else "Full")
                neighbors[lport] = neighbors[rport] = state
                if state == "Full":
                    graph[left].append(right)
                    graph[right].append(left)
                next_hops[left, right] = ("GigabitEthernet0/0/" + lport.split("GE")[1], rip)
                next_hops[right, left] = ("GigabitEthernet0/0/" + rport.split("GE")[1], lip)
            prefixes = {"R1": "192.168.10.0/24", "R2": "192.168.20.0/24", "R3": "192.168.30.0/24"}
            lsdb_ids, lsdb_prefixes, paths, routes = {}, {}, {}, {}
            for source in routers:
                shortest, queue = {source: [source]}, [source]
                for current in queue:
                    for peer in graph[current]:
                        if peer not in shortest:
                            shortest[peer] = shortest[current] + [peer]
                            queue.append(peer)
                paths[source] = shortest
                lsdb_ids[source] = sorted(ids[router] for router in shortest)
                lsdb_prefixes[source] = sorted(prefixes[router] for router in shortest
                                               if values["ospf_lan_advertised"][router])
                routes[source] = []
                for destination in routers:
                    if destination == source or destination not in shortest or not values["ospf_lan_advertised"][destination]:
                        continue
                    path = shortest[destination]
                    interface, next_hop = next_hops[source, path[1]]
                    routes[source].append({"prefix": prefixes[destination], "protocol": "OSPF",
                                           "route_type": "intra-area", "area": 0, "next_hop": next_hop,
                                           "interface": interface, "cost": 10 * (len(path) - 1) + 1})
            flows = {}
            for source in routers:
                for destination in routers:
                    if source == destination:
                        continue
                    path = (paths[source].get(destination, []) if any(
                        route["prefix"] == prefixes[destination] for route in routes[source]) else [])
                    return_route = any(route["prefix"] == prefixes[source] for route in routes[destination])
                    delivered = (bool(path) and return_route and values["ospf_lan_links_up"][source]
                                 and values["ospf_lan_links_up"][destination] and all(
                                     values["ospf_forwarding_allows"]["-".join(sorted((left, right)))]
                                     for left, right in zip(path, path[1:])))
                    flows[source + "-to-" + destination] = {"path": path, "delivered": delivered}
            values.update(
                ospf_router_ids=ids, ospf_router_ids_unique=unique, ospf_interface_areas=areas,
                ospf_network_types=networks, ospf_neighbors=neighbors,
                ospf_all_full=all(state == "Full" for state in neighbors.values()),
                ospf_lsdb_router_ids=lsdb_ids, ospf_lsdb_prefixes=lsdb_prefixes,
                ospf_lsdb_synced=all(lsdb_ids[router] == lsdb_ids["R1"]
                                     and lsdb_prefixes[router] == lsdb_prefixes["R1"] for router in routers),
                ospf_routes=routes, ospf_flows=flows,
                ospf_forwarding_available=all(flow["delivered"] for flow in flows.values()),
                device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "vrrp":
            vips = {"R1": ["192.168.80.1"] + (["192.168.80.254"] if values["vrrp_wrong_vip_present"] else []),
                    "R2": values["vrrp_peer_virtual_ips"]}
            priorities = {"R1": values["vrrp_priority"], "R2": values["vrrp_peer_priority"]}
            forwarding = {"R1": values["vrrp_r1_forwarding_allows"], "R2": values["vrrp_r2_forwarding_allows"]}
            consistent = vips["R1"] == vips["R2"]
            for probe in ("normal", "failover", "recovery"):
                active = [router for router in ("R1", "R2") if values["vrrp_links_up"][router]
                          and not (probe == "failover" and router == "R1")]
                masters = active
                if len(active) == 2 and consistent and values["vrrp_vrid"] == values["vrrp_peer_vrid"]:
                    # Cold start elects by priority then fixed interface address; recovery retains an incumbent.
                    master = max(active, key=lambda router: (priorities[router], {"R1": 2, "R2": 3}[router]))
                    if probe == "recovery":
                        master = "R1" if values["vrrp_preempt"] and priorities["R1"] > priorities["R2"] else "R2"
                    masters = [master]
                roles = {router: "Initialize" if router not in active else "Master" if router in masters else "Backup"
                         for router in ("R1", "R2")}
                owners = [router for router in masters if "192.168.80.1" in vips[router]]
                gateway = owners[0] if len(owners) == 1 else "none"
                delivered = (gateway != "none" and values["vrrp_client_gateway"] == "192.168.80.1"
                             and values["vrrp_client_link_up"] and forwarding[gateway])
                values.update({f"vrrp_{probe}_roles": roles, f"vrrp_{probe}_vip_owners": owners,
                               f"vrrp_{probe}_active_gateway": gateway, f"vrrp_{probe}_delivered": bool(delivered)})
            values.update(
                vrrp_virtual_ips=vips["R1"], vrrp_vip_consistent=consistent,
                vrrp_owner_transition=[values[f"vrrp_{probe}_active_gateway"] for probe in ("normal", "failover", "recovery")],
                vrrp_forwarding_available=all(values[f"vrrp_{probe}_delivered"] for probe in ("normal", "failover", "recovery")),
                vrrp_wrong_vip_cli=" vrrp vrid 1 virtual-ip 192.168.80.254\n" if values["vrrp_wrong_vip_present"] else "",
                vrrp_preempt_cli="vrrp vrid 1 preempt-mode timer delay 0" if values["vrrp_preempt"] else "undo vrrp vrid 1 preempt-mode",
                device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "ethtrunk":
            groups = {"GE1": values["ethtrunk_member1_group"], "GE2": values["ethtrunk_member2_group"]}
            member_vlans = {member: list(values["ethtrunk_vlans"]) if group == 1 else []
                            for member, group in groups.items()}
            forwarding = {"GE1": values["ethtrunk_member1_forwarding_allows"],
                          "GE2": values["ethtrunk_member2_forwarding_allows"]}
            for probe, failed in (("normal", None), ("ge1_down", "GE1"), ("ge2_down", "GE2")):
                selected = [member for member, group in groups.items()
                            if group == 1 and values["ethtrunk_peer_members"][member] == 1
                            and values["ethtrunk_mode"] == values["ethtrunk_peer_mode"]
                            and values["ethtrunk_links_up"][member] and member != failed]
                flows = {}
                for bucket, flow in enumerate(("flow1", "flow2")):
                    member = selected[bucket % len(selected)] if selected else "none"
                    delivered = (member != "none" and 70 in member_vlans[member]
                                 and 70 in values["ethtrunk_peer_vlans"] and forwarding[member])
                    flows[flow] = {"member": member, "delivered": bool(delivered)}
                values.update({
                    f"ethtrunk_{probe}_members": selected,
                    f"ethtrunk_{probe}_capacity_mbps": 1000 * len(selected),
                    f"ethtrunk_{probe}_flows": flows,
                    f"ethtrunk_{probe}_delivered": all(flow["delivered"] for flow in flows.values()),
                })
            values.update(
                ethtrunk_member_vlans=member_vlans,
                ethtrunk_vlan_consistent=all(vlans == values["ethtrunk_peer_vlans"] and 70 in vlans
                                            for vlans in member_vlans.values()),
                ethtrunk_forwarding_available=all(values[f"ethtrunk_{probe}_delivered"]
                                                 for probe in ("normal", "ge1_down", "ge2_down")),
                ethtrunk_mode_cli="mode lacp-static" if values["ethtrunk_mode"] == "lacp-static" else "mode manual load-balance",
                ethtrunk_vlan_cli=" ".join(map(str, values["ethtrunk_vlans"])),
                ethtrunk_member2_cli=("eth-trunk " + str(values["ethtrunk_member2_group"]))
                    if values["ethtrunk_member2_group"] >= 0 else "# not an Eth-Trunk member",
                device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "stp":
            priorities = {**values["stp_peer_priorities"], "SW3": values["stp_priority"]}
            bridge_ids = {node: (priority, node) for node, priority in priorities.items()}
            modes = {**values["stp_peer_modes"], "SW3": values["stp_mode"]}
            disabled = set() if values["stp_backup_enabled"] else {"SW3-GE2"}
            for probe, direct_up in (("normal", values["stp_direct_link_up"]), ("failover", False)):
                links = [("SW1-GE1", "SW3-GE1", direct_up), ("SW1-GE2", "SW2-GE1", True),
                         ("SW2-GE2", "SW3-GE2", True)]
                # Three bridges: two hops suffice; compare root ID, cost, sender ID and port ID.
                paths = {node: (bridge_ids[node], 0, None) for node in bridge_ids}
                for _ in range(3):
                    candidates = {node: [(bridge_ids[node], 0, bridge_ids[node], "", "")]
                                  for node in bridge_ids}
                    for left, right, up in links:
                        if not up or left in disabled or right in disabled:
                            continue
                        for local, peer in ((left, right), (right, left)):
                            node, neighbor = local.split("-")[0], peer.split("-")[0]
                            cost = values["stp_direct_cost"] if local == "SW3-GE1" else 20000
                            candidates[node].append((paths[neighbor][0], paths[neighbor][1] + cost,
                                                     bridge_ids[neighbor], peer, local))
                    paths = {node: (best[0], best[1], best[4])
                             for node, options in candidates.items() for best in [min(options)]}
                roles, states, forwarding = {}, {}, []
                for left, right, up in links:
                    for local, peer in ((left, right), (right, left)):
                        node, neighbor = local.split("-")[0], peer.split("-")[0]
                        if not up:
                            role, state = "disabled", "down"
                        elif local in disabled:
                            role, state = "disabled", "forwarding"
                        elif peer in disabled:
                            role, state = "designated", "forwarding"
                        elif paths[node][2] == local:
                            role, state = "root", "forwarding"
                        elif (paths[node][:2], bridge_ids[node], local) < (paths[neighbor][:2], bridge_ids[neighbor], peer):
                            role, state = "designated", "forwarding"
                        else:
                            role, state = "alternate", "blocking" if modes[node] == "stp" else "discarding"
                        roles[local], states[local] = role, state
                    if states[left] == states[right] == "forwarding":
                        forwarding.append((left.split("-")[0], right.split("-")[0]))
                # In this fixed triangle all three forwarding links form a cycle.
                loop_free = len(forwarding) < 3
                reached = {"SW3"}
                for _ in range(3):
                    for left, right in forwarding:
                        allowed = (values["stp_direct_forwarding_allows"] if (left, right) == ("SW1", "SW3")
                                   else values["stp_backup_forwarding_allows"] if (left, right) == ("SW2", "SW3") else True)
                        if allowed and (left in reached or right in reached):
                            reached.update((left, right))
                prefix = "stp_" if probe == "normal" else "stp_failover_"
                values.update({prefix + "root_bridge": paths["SW3"][0][1], prefix + "root_cost": paths["SW3"][1],
                               prefix + ("port_roles" if probe == "normal" else "roles"): roles,
                               prefix + ("port_states" if probe == "normal" else "states"): states,
                               prefix + "loop_free": loop_free,
                               "stp_" + probe + "_delivered": loop_free and "SW1" in reached})
            transition = [values["stp_port_states"]["SW3-GE2"]]
            after = values["stp_failover_states"]["SW3-GE2"]
            if after != transition[0]:
                if after == "forwarding":
                    transition.extend(["listening", "learning"] if values["stp_mode"] == "stp" else ["learning"])
                transition.append(after)
            values.update(stp_failover_transition=transition,
                          stp_forwarding_available=values["stp_normal_delivered"] and values["stp_failover_delivered"],
                          stp_backup_cli="undo stp disable" if values["stp_backup_enabled"] else "stp disable",
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "vlan":
            trunk = values["trunk_mode"] == values["peer_trunk_mode"] == "trunk" and values["frame_filter_allows"]
            delivered = {}
            for vlan, mode, pvid in ((10, values["access_mode"], values["access_vlan"]),
                                     (20, values["department20_mode"], values["department20_vlan"])):
                delivered["vlan" + str(vlan) + "_delivered"] = bool(trunk and mode == "access" and pvid == vlan
                    and values["peer_access" + str(vlan) + "_vlan"] == vlan
                    and all(vlan in values[field] for field in ("vlans", "peer_vlans", "trunk_vlans", "peer_trunk_vlans")))
            isolated = values["access_mode"] == values["department20_mode"] == "access" and values["access_vlan"] != values["department20_vlan"]
            values.update(delivered, cross_vlan_isolated=isolated,
                          vlan_forwarding_available=all(delivered.values()) and isolated,
                          vlans_cli=" ".join(map(str, values["vlans"])), trunk_vlans_cli=" ".join(map(str, values["trunk_vlans"])),
                          device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                          management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                          other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "routing":
            for probe, primary_up in (("normal", values["primary_link_up"]), ("failover", False)):
                candidates = []
                for path, present, preference, link_up in (
                        ("wrong-next-hop", "wrong_route_present", "wrong_preference", primary_up),
                        ("primary", "primary_route_present", "primary_preference", primary_up),
                        ("backup", "backup_route_present", "backup_preference", values["backup_link_up"])):
                    if values[present] and link_up:
                        candidates.append((values[preference], path))
                active = min(candidates)[1] if candidates else "none"
                delivered = values["peer_return_ready"] and (
                    active == "primary" and values["primary_forwarding_allows"]
                    or active == "backup" and values["backup_forwarding_allows"])
                values.update({probe + "_active_path": active, probe + "_delivered": bool(delivered)})
            routes = []
            for name, interface in (("wrong", self.interface), ("primary", self.interface),
                                    ("backup", "GigabitEthernet0/0/2")):
                if values[name + "_route_present"]:
                    routes.append("ip route-static 192.168.30.0 255.255.255.0 " + interface + " "
                                  + values[name + "_next_hop"] + " preference " + str(values[name + "_preference"]))
            values.update(
                routing_forwarding_available=(values["normal_active_path"] == "primary"
                    and values["failover_active_path"] == "backup"
                    and values["normal_delivered"] and values["failover_delivered"]),
                routes_cli="\n".join(routes), device=self.device, interface=self.interface,
                provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        if self.scenario == "dhcp":
            network = ipaddress.IPv4Network(values["pool_network"])
            offer = (values["dhcp_enabled"] and values["dhcp_select"] == "global"
                     and values["client_link_up"] and values["dhcp_discover_allowed"] and not values["pool_range_blocked"]
                     and network == ipaddress.IPv4Network(values["lan_network"])
                     and 1 <= values["pool_first_host"] <= values["pool_last_host"] < network.num_addresses - 1
                     and values["pool_lease_hours"] > 0)
            bound = offer and values["dhcp_ack_allowed"]
            gateway = bound and values["pool_gateway"] == values["lan_gateway"] and values["gateway_forwarding_allows"]
            dns = bound and values["pool_dns"] == values["dns_server"] and values["dns_service_available"]
            values.update(
                lease_status="bound" if bound else "no_ack" if offer else "no_offer",
                leased_address=str(network.network_address + values["pool_first_host"]) if bound else "",
                leased_prefix=network.prefixlen if bound else 0,
                leased_gateway=values["pool_gateway"] if bound else "",
                leased_dns=values["pool_dns"] if bound else "", leased_hours=values["pool_lease_hours"] if bound else 0,
                gateway_reachable=bool(gateway), dns_resolved=bool(dns), dhcp_service_available=bool(gateway and dns),
                network_cli=str(network.network_address), mask_cli=str(network.netmask),
                excluded_low_start=str(network.network_address + 1),
                excluded_low_end=str(network.network_address + values["pool_first_host"] - 1),
                excluded_high_start=str(network.network_address + values["pool_last_host"] + 1),
                excluded_high_end=str(network.broadcast_address - 1),
                blocked_range_cli=(" excluded-ip-address " + str(network.network_address + values["pool_first_host"])
                    + " " + str(network.network_address + values["pool_last_host"]) + "\n") if values["pool_range_blocked"] else "",
                lease_days=values["pool_lease_hours"] // 24, lease_hour=values["pool_lease_hours"] % 24,
                dhcp_enable_cli="dhcp enable" if values["dhcp_enabled"] else "# DHCP disabled",
                dhcp_select_cli="dhcp select global" if values["dhcp_select"] == "global" else "# DHCP selection absent",
                device=self.device, interface=self.interface, provenance=self._fixture["provenance"],
                management_configuration=json.dumps(values["management_configuration"], ensure_ascii=False, sort_keys=True),
                other_experiments=json.dumps(values["other_experiments"], ensure_ascii=False, sort_keys=True))
            return values
        values.update(
            device=self.device, interface=self.interface,
            provenance=self._fixture["provenance"],
            interface_state="UP" if self.state["interface_up"] else "DOWN",
            shutdown_command="undo shutdown" if self.state["interface_up"] else "shutdown",
            vlan_id=10 if self.state["vlan_match"] else 20,
            acl_disposition="PERMIT" if self.state["acl_allows_tcp"] else "DENY",
            acl_command="acl permit tcp" if self.state["acl_allows_tcp"] else "acl deny tcp",
            icmp_reachable=self.state["interface_up"] is True and self.state["vlan_match"] is True,
            business_available=all(self.state[field] is True for field in ("interface_up", "vlan_match", "acl_allows_tcp")),
            management_configuration=json.dumps(self.state["management_configuration"], ensure_ascii=False, sort_keys=True),
            other_experiments=json.dumps(self.state["other_experiments"], ensure_ascii=False, sort_keys=True),
        )
        if self.scenario == "wpa2":
            values.update(
                ssid_cli=json.dumps(self.state["ssid"], ensure_ascii=False),
                security_policy="wpa2" if self.state["authentication"] == "wpa2-enterprise" else self.state["authentication"],
                credential_command=f"psk {self.state['secret_ref']}" if self.state["credential_ready"] else f"# credential not configured; reference {self.state['secret_ref']}",
                authentication_available=(self.state["interface_up"] is True and self.state["vlan_match"] is True
                                          and self.state["ssid"] == "Lab-WPA2-Enterprise"
                                          and self.state["authentication"] in ("wpa2-enterprise", "wpa2-psk")
                                          and self.state["encryption"] == "ccmp"
                                          and self.state["credential_ready"] is True),
            )
        return values

    def configuration(self, device=None):
        template = self._fixture.get("configuration_templates", {}).get(device or self.device,
                                                                       self._fixture["configuration_template"])
        return template.format_map(self._values())

    def execute(self, device, command, secret_value=None):
        description = self.describe(device, command)
        result = {"ok": description["ok"], "device": device,
                  "command": _redact(command) if isinstance(command, str) else None,
                  "read_only": description["read_only"], "facts": {},
                  "raw_attachment": "", "source_level": self.source_level}
        if not description["ok"]:
            result.update(error=description["error"], raw_attachment=description["error"])
            return result
        if (description["patch"].get("credential_ready") or "wlan_psk_ref" in description["patch"]) and not (isinstance(secret_value, str) and secret_value):
            result.update(ok=False, error="凭据引用未解析：执行时需提供非空秘密值", raw_attachment="凭据未就绪，未执行配置")
            return result
        if not description["read_only"]:
            self.state.update(description["patch"])
        entry = self._entry(command, device)
        values = {**self._values(), "device": device, "command": command,
                  "configuration": self.configuration(device)}
        observations = {**values, **self.state}
        if self.scenario == "campus":
            for field in ("relay_client_up", "relay_service_forwarding", "relay_service_return_ready"):
                observations[field] = values[field]
        result["facts"] = {field: deepcopy(observations[field]) for field in entry["facts"]}
        result["raw_attachment"] = entry["output"].format_map(values)
        return result

    def inject_faults(self, ids):
        baseline = self._fixture["correct_state"]
        if not isinstance(ids, list) or not 1 <= len(ids) <= 3:
            raise ValueError("故障注入要求包含 1–3 个已知故障 ID 的列表")
        if any(not isinstance(fault_id, str) or fault_id not in FAULT_TEMPLATES for fault_id in ids):
            raise ValueError("故障注入包含未知 ID；未修改状态")
        if any(FAULT_TEMPLATES[fault_id]["field"] not in baseline for fault_id in ids):
            raise ValueError(f"故障不适用于场景 {self.scenario}；未修改状态")
        for fault_id in ids:
            template = FAULT_TEMPLATES[fault_id]
            self.state[template["field"]] = deepcopy(template["bad_value"])
        return [{"id": fault_id, "field": FAULT_TEMPLATES[fault_id]["field"],
                 "detected": self.state.get(FAULT_TEMPLATES[fault_id]["field"]) != baseline[FAULT_TEMPLATES[fault_id]["field"]],
                 "fix_command": FAULT_TEMPLATES[fault_id]["fix_command"],
                 "explanation": FAULT_TEMPLATES[fault_id]["explanation"]} for fault_id in ids]

    def detected_faults(self):
        baseline = self._fixture["correct_state"]
        return [{"id": fault_id, "field": template["field"], "detected": True,
                 "fix_command": template["fix_command"], "explanation": template["explanation"]}
                for fault_id, template in FAULT_TEMPLATES.items()
                if template["field"] in baseline and self.state.get(template["field"]) != baseline[template["field"]]]

    def correct(self):
        """Seed the approved challenge starting point; never called implicitly."""
        self.state.update(deepcopy(self._fixture["correct_state"]))
        return self.snapshot()


def _redact(text, secret_value=None):
    if secret_value:
        text = text.replace(secret_value, "secret:lab-wpa2-psk")
    return re.sub(
        r"(?im)^(.*?\b(?:psk|wpa-pre-shared-key|pre-shared-key|password|passphrase|shared-key|radius-server key)\b)\s+(.+)$",
        lambda match: match[1] + " " + (match[2] if re.fullmatch(r"secret:[\w.:-]+", match[2]) else "secret:redacted-device"),
        text,
    )


class ConsoleEnspAdapter(_FixtureAdapter):
    """Plain TCP console; unfamiliar CLI is incomplete, never simulated success.

    No real device has been tested here. The lab whitelist is not an assertion
    that its authored commands are supported by a particular eNSP/VRP image.
    """

    backend = "real"
    source_level = "实时设备"

    def __init__(self, scenario, host="127.0.0.1", port=2000):
        super().__init__(scenario)
        self.host, self.port = host, port

    def _exchange(self, command, secret_value=None):
        raw = ""
        sent = False
        prompt = re.compile(r"(?m)^[<\[]([*~]?[A-Za-z0-9_.-]+)[>\]]\s*$")
        try:
            with socket.create_connection((self.host, self.port), timeout=0.5) as connection:
                connection.settimeout(0.5)
                connection.sendall(b"\r\n")
                for stage in ("prompt", "command"):
                    data = bytearray()
                    deadline = time.monotonic() + 2.0
                    while time.monotonic() < deadline:
                        try:
                            part = connection.recv(4096)
                        except socket.timeout:
                            continue
                        if not part:
                            return raw + _redact(data.decode("utf-8", errors="replace"), secret_value), "控制台连接关闭，输出不完整", sent
                        data.extend(part)
                        text = data.decode("utf-8", errors="replace")
                        if len(data) >= 131072 or re.search(r"--\s*More\s*--", text, re.I):
                            return raw + _redact(text, secret_value), "控制台输出截断或分页；缺少完整事实", sent
                        match = prompt.search(text)
                        if match:
                            name = match[1].lstrip("*~")
                            if name != self.device and not name.startswith(self.device + "-"):
                                return raw + _redact(text, secret_value), f"控制台设备与目标 {self.device} 不符", sent
                            break
                    else:
                        return raw + _redact(data.decode("utf-8", errors="replace"), secret_value), "控制台等待超时；输出不完整", sent
                    if stage == "prompt":
                        wire_command = command
                        if secret_value is not None:
                            wire_command = re.sub(r"secret:lab-wpa2-psk$", lambda _: secret_value, command)
                        sent = True
                        connection.sendall((wire_command + "\r\n").encode("utf-8"))
                    else:
                        raw = _redact(text, secret_value)
                if re.search(r"(?:Error:|Unrecognized command|Incomplete command|Wrong parameter|Unknown command)", raw, re.I):
                    return raw, "设备拒绝命令；未确认配置效果", sent
                if "�" in raw:
                    return raw, "控制台输出编码无法识别；事实不完整", sent
                return raw, None, sent
        except OSError as error:
            return raw, f"实时控制台不可用：{type(error).__name__}；未回退模拟", sent

    def _parse(self, command, raw):
        facts = {}
        # Accept only explicit, scoped observations; do not infer from unrelated
        # VLANs/ACL rules or from an absent field in an unfamiliar CLI dialect.
        patterns = {
            "interface_up": rf"^{re.escape(self.interface)} current state[ \t]*:[ \t]*(UP|DOWN|Administratively DOWN)[ \t]*$",
            "vlan_id": rf"^{re.escape(self.interface)} default VLAN[ \t]*:[ \t]*(\d+)[ \t]*$",
            "acl_allows_tcp": r"^Business TCP ACL[ \t]*:[ \t]*(PERMIT|DENY)[ \t]*$",
            "ssid": r'^SSID[ \t]*:[ \t]*(.*?)[ \t]*$',
            "authentication": r"^Authentication[ \t]*:[ \t]*(wpa2-enterprise|wpa2-psk|open)[ \t]*$",
            "encryption": r"^Encryption[ \t]*:[ \t]*(ccmp|none)[ \t]*$",
            "credential_ready": r"^Credential ready[ \t]*:[ \t]*(True|False|true|false)[ \t]*$",
            "business_available": r"^TCP 9000 business available[ \t]*:[ \t]*(True|False|true|false)[ \t]*$",
            "authentication_available": r"^WLAN authentication available[ \t]*:[ \t]*(True|False|true|false)[ \t]*$",
            "icmp_reachable": r"^ICMP 192\.168\.10\.253 reachable[ \t]*:[ \t]*(True|False|true|false)[ \t]*$",
        }
        for field, pattern in (patterns.items() if command != "display current-configuration" else ()):
            matches = re.findall(pattern, raw, re.M)
            if len(matches) != 1:
                continue
            value = matches[0].strip()
            if field == "interface_up":
                facts[field] = value == "UP"
            elif field == "vlan_id":
                facts.update(vlan_id=int(value), vlan_match=int(value) == 10)
            elif field == "acl_allows_tcp":
                facts[field] = value == "PERMIT"
            elif field in ("credential_ready", "business_available", "authentication_available", "icmp_reachable"):
                facts[field] = value.lower() == "true"
            else:
                facts[field] = value.strip('"') if field == "ssid" else value
        if command == "display current-configuration":
            # A complete Huawei-style configuration must have a terminal return.
            # Only the designated interface block is interpreted as mutable.
            lines = [line for line in raw.splitlines() if line.strip()]
            if lines and re.fullmatch(r"[<\[][*~]?[A-Za-z0-9_.-]+[>\]]", lines[-1].strip()):
                lines.pop()
            if lines and lines[-1].strip() == "return":
                business, protected = [], []
                in_business = False
                interface_blocks = 0
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith("interface "):
                        in_business = stripped == "interface " + self.interface
                        interface_blocks += int(in_business)
                    elif stripped in ("#", "return"):
                        in_business = False
                    (business if in_business else protected).append(line)
                block = "\n".join(business)
                if interface_blocks == 1:
                    shutdown = re.findall(r"(?m)^\s*(shutdown|undo shutdown)\s*$", block)
                    if len(shutdown) == 1:
                        facts["interface_up"] = shutdown[0] == "undo shutdown"
                    vlan = re.findall(r"(?m)^\s*port default vlan (\d+)\s*$", block)
                    if len(vlan) == 1:
                        facts.update(vlan_id=int(vlan[0]), vlan_match=int(vlan[0]) == 10)
                    acl = re.findall(r"(?m)^\s*acl (permit|deny) tcp\s*$", block)
                    if len(acl) == 1:
                        facts["acl_allows_tcp"] = acl[0] == "permit"
                    ssid = re.findall(r'(?m)^\s*ssid (.+)\s*$', block)
                    if len(ssid) == 1:
                        facts["ssid"] = ssid[0].strip().strip('"')
                    authentication = re.findall(r"(?m)^\s*security-policy (\S+)\s*$", block)
                    if len(authentication) == 1 and authentication[0] in ("wpa2", "wpa2-psk", "open"):
                        facts["authentication"] = "wpa2-enterprise" if authentication[0] == "wpa2" else authentication[0]
                    encryption = re.findall(r"(?m)^\s*encryption (\S+)\s*$", block)
                    if len(encryption) == 1 and encryption[0] in ("ccmp", "none"):
                        facts["encryption"] = encryption[0]
                    reference = re.findall(r"(?m)^\s*psk (secret:[\w.-]+)\s*$", block)
                    if len(reference) == 1:
                        facts.update(secret_ref=reference[0], credential_ready=True)
                facts["management_configuration"] = "\n".join(protected)
                facts["other_experiments"] = "\n".join(protected)
        if command.startswith("ping ") and "icmp_reachable" not in facts:
            if re.search(r"(?:Reply from|bytes from) 192\.168\.10\.253\b", raw, re.I):
                facts["icmp_reachable"] = True
            elif re.search(r"(?:Request time out|Destination host unreachable)", raw, re.I):
                facts["icmp_reachable"] = False
        return facts

    def execute(self, device, command, secret_value=None):
        description = self.describe(device, command)
        result = {"ok": False, "device": device,
                  "command": _redact(command) if isinstance(command, str) else None,
                  "read_only": description["read_only"], "facts": {},
                  "raw_attachment": "", "source_level": self.source_level, "sent": False}
        if not description["ok"]:
            result.update(error=description["error"], raw_attachment=description["error"])
            return result
        needs_secret = description["patch"].get("credential_ready") is True
        if needs_secret and not (isinstance(secret_value, str) and secret_value and "\r" not in secret_value and "\n" not in secret_value):
            result.update(error="凭据引用未解析或值含换行；未发送命令", raw_attachment="凭据未就绪，未执行配置")
            return result
        canonical = self._entry(command)["command"]
        raw, error, sent = self._exchange(canonical, secret_value if needs_secret else None)
        result.update(raw_attachment=raw, sent=sent)
        result["facts"] = self._parse(canonical, raw)
        expected = self._entry(command)["facts"]
        if not error and not description["read_only"]:
            readback, error, _ = self._exchange("display current-configuration")
            result["raw_attachment"] += "\n--- read-only configuration verification ---\n" + readback
            result["facts"] = self._parse("display current-configuration", readback)
            if not error and any(result["facts"].get(field) != value for field, value in description["patch"].items()):
                error = "回读未确认预期配置；效果未知，不可盲目重发"
        result["facts"] = {field: result["facts"][field] for field in expected if field in result["facts"]}
        missing = [field for field in expected if field not in result["facts"]]
        if missing and not error:
            error = "实时 CLI 缺少或无法识别字段：" + ", ".join(missing)
        if not error and canonical == "test tcp server 9000" and result["facts"]["business_available"]:
            if not all(result["facts"][field] for field in ("interface_up", "vlan_match", "acl_allows_tcp")):
                error = "实时 TCP 观测与接口/VLAN/ACL 条件矛盾，无法确认业务"
        if not error and canonical == "test wlan authentication" and result["facts"]["authentication_available"]:
            if not (result["facts"]["ssid"] == "Lab-WPA2-Enterprise" and result["facts"]["authentication"] == "wpa2-enterprise"
                    and result["facts"]["encryption"] == "ccmp" and result["facts"]["credential_ready"]):
                error = "实时认证观测与约定无线安全条件矛盾，无法确认认证"
        result.update(ok=error is None)
        if error:
            result.update(error=error, incomplete=True, effect_unknown=sent and not description["read_only"])
        return result

    def snapshot(self):
        result = self.execute(self.device, "display current-configuration")
        state = deepcopy(result["facts"])
        if not result["ok"]:
            state.update(incomplete=True, error=result["error"])
        return state

    def configuration(self):
        result = self.execute(self.device, "display current-configuration")
        if not result["ok"]:
            return "# 实时配置回读不完整：" + result["error"] + "\n" + result["raw_attachment"]
        return result["raw_attachment"]


def select_adapter(scenario, mode="auto", port=2000):
    if mode == "mock":
        return MockEnspAdapter(scenario)
    if mode not in ("auto", "real"):
        raise ValueError(f"未知适配器模式：{mode!r}")
    if scenario in SCENARIO_TEMPLATES:
        if mode == "real":
            raise ValueError("当前场景只支持模拟 fixture；eNSP 真机适配与端到端业务未验")
        return MockEnspAdapter(scenario)
    adapter = ConsoleEnspAdapter(scenario, port=port)
    if mode == "real":
        return adapter
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return adapter
    except OSError:
        return MockEnspAdapter(scenario)
