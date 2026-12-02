#!/usr/bin/env python3
"""Verify GNS3 v3 REST API: project -> nodes with x/y placement -> links -> start.

This is the proof-of-concept for replacing the hand-written eNSP .topo path
in the intent-network project with API-driven topology management.
No auth needed: server runs with --local on 127.0.0.1:3080.
"""
import json
import sys
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:3080/v3"
RESULTS = {}
TOKEN = None


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def check(name, ok, detail=""):
    RESULTS[name] = {"ok": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


def main():
    global TOKEN
    # 0. authenticate (default first-run admin/admin)
    status, tok = call("POST", "/access/users/authenticate",
                       {"username": "admin", "password": "admin"})
    TOKEN = tok.get("access_token")
    check("authenticate_admin", status == 200 and bool(TOKEN), f"HTTP {status}")

    # 1. version
    status, ver = call("GET", "/version")
    check("server_version", status == 200, f"HTTP {status} version={ver.get('version')}")

    # 2. create project (delete leftover first if any)
    status, projects = call("GET", "/projects")
    for p in projects if isinstance(projects, list) else []:
        if p.get("name") == "intent-gns3-verify":
            call("DELETE", f"/projects/{p['project_id']}")
    status, proj = call("POST", "/projects", {"name": "intent-gns3-verify"})
    check("create_project", status in (200, 201) and "project_id" in proj,
          f"HTTP {status} id={proj.get('project_id')}")
    if "project_id" not in proj:
        finish(1)
        return
    pid = proj["project_id"]

    # 3. templates
    status, templates = call("GET", "/templates")
    by_name = {t.get("name"): t for t in templates if isinstance(templates, list)}
    check("list_templates", status == 200 and "Ethernet switch" in by_name,
          f"HTTP {status} templates={sorted(by_name)[:12]}")
    sw_tid = by_name.get("Ethernet switch", {}).get("template_id")
    vpcs_tid = by_name.get("VPCS", {}).get("template_id")
    check("vpcs_template_present", bool(vpcs_tid), f"template_id={vpcs_tid}")

    # 4. create nodes with explicit x/y placement
    nodes = {}
    specs = [
        ("SW1", "ethernet_switch", sw_tid, 100, 100),
        ("PC1", "vpcs", vpcs_tid, 300, 100),
        ("PC2", "vpcs", vpcs_tid, 500, 100),
    ]
    for name, ntype, tid, x, y in specs:
        if not tid:
            check(f"create_node_{name}", False, "no template id")
            continue
        status, node = call("POST", f"/projects/{pid}/nodes", {
            "name": name, "node_type": ntype, "template_id": tid,
            "compute_id": "local", "x": x, "y": y,
        })
        ok = status in (200, 201) and node.get("x") == x and node.get("y") == y
        check(f"create_node_{name}_at_{x},{y}", ok,
              f"HTTP {status} id={node.get('node_id')} x={node.get('x')} y={node.get('y')}")
        if ok:
            nodes[name] = node

    # 5. read back placement
    status, got = call("GET", f"/projects/{pid}/nodes")
    placed = {n["name"]: (n.get("x"), n.get("y")) for n in got} if isinstance(got, list) else {}
    check("placement_readback", placed.get("SW1") == (100, 100)
          and placed.get("PC1") == (300, 100)
          and placed.get("PC2") == (500, 100),
          f"readback={placed}")

    # 6. create links (switch port 0 <-> PC1 eth0, switch port 1 <-> PC2 eth0)
    links = {}
    for link_name, a, aport, b, bport in [
        ("SW1-PC1", "SW1", 0, "PC1", 0),
        ("SW1-PC2", "SW1", 1, "PC2", 0),
    ]:
        if a not in nodes or b not in nodes:
            check(f"create_link_{link_name}", False, "missing node")
            continue
        status, link = call("POST", f"/projects/{pid}/links", {"nodes": [
            {"adapter_number": 0, "port_number": aport, "node_id": nodes[a]["node_id"]},
            {"adapter_number": 0, "port_number": bport, "node_id": nodes[b]["node_id"]},
        ]})
        ok = status in (200, 201) and "link_id" in link
        check(f"create_link_{link_name}", ok, f"HTTP {status} id={link.get('link_id')}")
        if ok:
            links[link_name] = link

    # 7. read back links
    status, got_links = call("GET", f"/projects/{pid}/links")
    check("links_readback", isinstance(got_links, list) and len(got_links) == 2,
          f"HTTP {status} count={len(got_links) if isinstance(got_links, list) else got_links}")

    # 8. start nodes
    for name, node in nodes.items():
        status, res = call("POST", f"/projects/{pid}/nodes/{node['node_id']}/start", {})
        st, cur = call("GET", f"/projects/{pid}/nodes/{node['node_id']}")
        check(f"start_node_{name}", status in (200, 201, 204) or cur.get("status") == "started",
              f"start HTTP {status} status={cur.get('status')} console={cur.get('console')} "
              f"console_host={cur.get('console_host')}")

    # 9. project summary
    status, summary = call("GET", f"/projects/{pid}")
    check("project_open", status == 200, f"HTTP {status} status={summary.get('status')}")

    with open("/home/hatch/workspace/gns3-verify/verify-results.json", "w") as f:
        json.dump({"project_id": pid, "checks": RESULTS}, f, indent=2, ensure_ascii=False)
    fails = [k for k, v in RESULTS.items() if not v["ok"]]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
    if fails:
        print("FAILED:", ", ".join(fails))
    finish(0 if not fails else 1)


def finish(code):
    sys.exit(code)


if __name__ == "__main__":
    main()
