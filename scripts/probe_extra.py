#!/usr/bin/env python3
"""probe_extra.py — second-pass HTTP probes for ports the first pass skipped.

Kept separate because these ports are either monitoring endpoints or published by a
container other than the one that serves them (gluetun owns the *arr namespace on docker3).
Writes probed_extra.json as [[host, port, container_name, scheme, code, title], ...]
"""
import json, os, re, subprocess
TAIL = "tail99133.ts.net"
INV = os.environ.get("INV_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
# host, port, container name as it appears in containers.json
TARGETS = [
    ("docker2", 9090, "prometheus"), ("docker2", 9093, "alertmanager"), ("docker2", 8086, "influxdb"),
    ("docker2", 9060, "promtail"), ("docker2", 9100, "node_exporter"), ("docker2", 9115, "blackbox_exporter"),
    ("docker3", 5055, "glutun"), ("docker3", 5056, "glutun"), ("docker3", 2222, "gitea"),
    ("docker1", 8000, "portainer"), ("serv1", 443, "nginx-app"), ("serv1", 80, "nginx-app"),
    ("serv2", 8136, "Nights_craft_critter"), ("serv2", 8897, "cenlaheart.net"), ("serv2", 2022, "sftpgo"),
]

def hit(scheme, host, port):
    p = subprocess.run(["curl", "-sk", "-m", "7", "-o", "-", "-w", "\n@@%{http_code}",
                        f"{scheme}://{host}.{TAIL}:{port}/"], capture_output=True, text=True, timeout=14,
                       errors="replace")
    body, _, code = (p.stdout or "").rpartition("@@")
    t = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = re.sub(r"\s+", " ", t.group(1)).strip()[:46] if t else body.strip()[:46].replace("\n", " ")
    return code.strip(), title

out = []
for h, port, name in TARGETS:
    code = "000"; title = ""; sch = "tcp"
    for s in ("https", "http"):
        c, ti = hit(s, h, port)
        if c and c != "000" and "plain HTTP" not in ti:
            code, title, sch = c, ti, s
            break
        code, title = c, ti
    out.append([h, port, name, sch, code, title])
    print(f"  {h:12s} :{port:<6} {name:20s} {sch:5s} {code:>3s}  {title[:44]}")
json.dump(out, open(f"{INV}/probed_extra.json", "w"), indent=1)
print(f"wrote {len(out)} extra probe results")
