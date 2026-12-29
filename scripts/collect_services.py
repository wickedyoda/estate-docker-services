#!/usr/bin/env python3
"""collect_services.py — docker + port census across every estate node.

Writes parsed.json + containers.json into the inv dir. Read-only on the remote hosts
(docker ps / inspect); nothing is started, stopped or recreated.
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

KEY = os.environ.get("FLEET_KEY", "/root/.ssh/id_ed25519_jarvis2")
TAIL = "tail99133.ts.net"
INV = os.environ.get("INV_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
RAW = f"{INV}/raw"

# host: ssh port (fleet convention — 122 on docker*/serv*, 22 elsewhere)
DOCKER_HOSTS = [("docker1", 122), ("docker2", 122), ("docker3", 122), ("serv1", 122), ("serv2", 122),
                ("super-hermes", None), ("perry1", 22), ("mother2", 22)]
# Windows Docker Desktop boxes: OpenSSH on 22, local admin account, cmd.exe as the login shell,
# so the census runs as a base64 UTF-16LE -EncodedCommand (see windows-ansible-user skill).
WIN_HOSTS = [("Brandon-PC", "ansible"), ("dee-pc", "ansible")]
WIN_PS = r'''
$ErrorActionPreference='SilentlyContinue'
Write-Output ("REALHOSTNAME=" + $env:COMPUTERNAME)
$os = (Get-CimInstance Win32_OperatingSystem)
Write-Output ("OS=Windows " + $os.Caption + " " + $os.Version)
$up = (Get-Date) - $os.LastBootUpTime
Write-Output ("UPTIME=up " + [int]$up.TotalDays + "d " + [int]$up.Hours + "h")
$dv = & docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { Write-Output "DOCKER=no"; exit 0 }
Write-Output "DOCKER=yes"
Write-Output ("DOCKERVER=Docker version " + $dv + " (Docker Desktop)")
Write-Output ("COUNT_RUNNING=" + ((& docker ps -q) | Measure-Object).Count)
Write-Output ("COUNT_ALL=" + ((& docker ps -aq) | Measure-Object).Count)
& docker ps -a --format 'C\t{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Status}}\t{{.Ports}}' | ForEach-Object { Write-Output $_ }
foreach ($i in (& docker ps -aq)) {
  & docker inspect --format 'N\t{{.Name}}\t{{.HostConfig.NetworkMode}}\t{{index .Config.Labels "com.docker.compose.project"}}' $i | ForEach-Object { Write-Output $_ }
}
$listen = (Get-NetTCPConnection -State Listen | Select-Object -ExpandProperty LocalPort | Sort-Object -Unique)
Write-Output ("LISTEN: " + ($listen -join ' '))
'''
NO_DOCKER = ["nas:22", "test1:22"]                       # probed, engine absent
UNVERIFIED = ["travers-mac-mini", "mango2", "brume3", "somerandomos", "arr", "travers-macbook-pro-1",
              "sams", "sams-surface", "travers-desk", "desktop-80sl9nb",
              "win11-paralls-vm", "win11-vm-utm", "i-pad", "pixel-11-pro", "pixel-9", "octopus",
              "chromecast-hd", "living-room-chromecast", "secondarylaptop", "sams", "beryl7-ap",
              "flint4", "wickedyoda-home", "john-router", "jenn-router", "gigi-router",
              "comet-5g", "comet-poe", "comet-pro", "comet-x", "kvm-workbench", "macmini-kvm",
              "slate7-pro-travel", "wickedyoda-mother", "wickedyoda-mudi"]   # routers/APs/KVM: no docker

REMOTE = r'''
echo "REALHOSTNAME=$(hostname)"
echo "OS=$(. /etc/os-release 2>/dev/null; echo $PRETTY_NAME)"
echo "UPTIME=$(uptime -p 2>/dev/null)"
if command -v docker >/dev/null 2>&1; then
  echo "DOCKER=yes"
  echo "DOCKERVER=$(docker --version 2>/dev/null)"
  echo "COUNT_RUNNING=$(docker ps -q 2>/dev/null | wc -l)"
  echo "COUNT_ALL=$(docker ps -aq 2>/dev/null | wc -l)"
  docker ps -a --format "C\t{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null
  for id in $(docker ps -aq 2>/dev/null); do
    docker inspect -f "N\t{{.Name}}\t{{.HostConfig.NetworkMode}}\t{{index .Config.Labels \"com.docker.compose.project\"}}" "$id" 2>/dev/null
  done
  echo "LISTEN: $(ss -ltnH 2>/dev/null | awk '{print $4}' | sed 's/.*://' | sort -un | tr '\n' ' ')"
else
  echo "DOCKER=no"
fi
'''

def run(cmd, timeout=70):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")

def probe(spec):
    host, port = spec
    if port is None:                                   # the gateway we are standing on
        txt = subprocess.run(["sh", "-c", REMOTE], capture_output=True, text=True,
                             timeout=70, errors="replace").stdout
        open(f"{RAW}/local-{host}.txt", "w").write(f"HOST={host}\nSSHPORT=local\n{txt}")
        return {"host": host}
    tgt = f"{host}.{TAIL}"
    for pt in dict.fromkeys([p for p in (port, 22, 122) if p]):
        base = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes",
                "-i", KEY, "-p", str(pt), f"root@{tgt}"]
        if subprocess.run(base + ["true"], capture_output=True, timeout=20).returncode == 0:
            txt = subprocess.run(base + ["sh -s"], input=REMOTE, capture_output=True, text=True,
                                 timeout=80, errors="replace").stdout
            open(f"{RAW}/{host}.txt", "w").write(f"HOST={host}\nSSHPORT={pt}\n{txt}")
            return {"host": host}
    open(f"{RAW}/{host}.txt", "w").write(f"HOST={host}\nSSHPORT=none\nNOTE=no ssh with fleet key\n")
    return {"host": host}

def parse():
    hosts = {}
    for fn in sorted(os.listdir(RAW)):
        if not fn.endswith(".txt") or fn.startswith("extra-"): continue
        key = fn[:-4].split(":")[0]
        if key.startswith("local-"): key = key[6:]
        txt = open(f"{RAW}/{fn}", encoding="utf-8", errors="replace").read().splitlines()
        meta, conts, nets, listen = {}, [], {}, []
        for l in txt:
            parts = l.split("\t")
            if parts[0] == "C" and len(parts) >= 6:
                conts.append(dict(name=parts[1], image=parts[2], state=parts[3], status=parts[4], ports=parts[5]))
            elif parts[0] == "N" and len(parts) >= 3:
                nm = parts[1].lstrip("/")
                proj = parts[3] if len(parts) > 3 and parts[3] != "<no value>" else ""
                nets[nm] = {"net": parts[2], "proj": proj}
            elif l.startswith("LISTEN:"):
                listen = l.split(":", 1)[1].split()
            elif "=" in l and re.match(r"^[A-Z_]+=", l):
                meta[l.split("=", 1)[0]] = l.split("=", 1)[1]
        if key in hosts and len(conts) < len(hosts[key]["conts"]): continue
        hosts[key] = dict(meta=meta, conts=conts, nets=nets, listen=listen)
    return hosts

def hports(c):
    # any bind address, not just the wildcard ones: a compose entry like
    # "10.0.86.12:8088->8080/tcp, 100.117.162.55:8088->8080/tcp" is a published port too
    return sorted({(int(a), int(b), p) for a, b, p in
                   re.findall(r"(?:[\d.]+|\[[0-9a-fA-F:]+\]|\*):(\d+)->(\d+)/(\w+)", c.get("ports", ""))})

def probe_windows():
    """Docker Desktop hosts: cmd.exe is the login shell, so the census ships as -EncodedCommand."""
    import base64
    for host, user in WIN_HOSTS:
        enc = base64.b64encode(WIN_PS.encode("utf-16-le")).decode()
        base = ["ssh", "-T", "-o", "StrictHostKeyChecking=accept-new", "-o", "IdentitiesOnly=yes",
                "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-i", KEY, "-p", "22",
                f"{user}@{host}.{TAIL}", f"powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand {enc}"]
        try:
            p = subprocess.run(base, capture_output=True, text=True, timeout=150, errors="replace")
            body = "\n".join(l for l in (p.stdout or "").splitlines()
                             if not l.startswith("#<") and "<Objs" not in l)
        except Exception as e:
            body = ""
            print(f"  windows {host}: {e}")
        if "DOCKER=yes" in body:
            open(f"{RAW}/{host}.txt", "w").write(f"HOST={host}\nSSHPORT=22\n{body}\n")
            print(f"  windows {host}: censused ({body.count(chr(10)+'C')}+ containers)")
        else:
            print(f"  windows {host}: no engine reachable (rc={p.returncode}) — leaving previous dump")


def main():
    os.makedirs(RAW, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(probe, DOCKER_HOSTS))
    probe_windows()
    hosts = parse()
    json.dump(hosts, open(f"{INV}/parsed.json", "w"), indent=1)
    rows = []
    for h, v in hosts.items():
        if v["meta"].get("DOCKER") != "yes": continue
        for c in v["conts"]:
            n = v["nets"].get(c["name"], {})
            rows.append(dict(host=h, name=c["name"], image=c["image"], state=c["state"], status=c["status"],
                             net=n.get("net", ""), proj=n.get("proj", ""), ports_field=c["ports"],
                             published=hports(c)))
    rows.sort(key=lambda r: (r["host"], r["name"]))
    json.dump(rows, open(f"{INV}/containers.json", "w"), indent=1)
    ok = [h for h, v in hosts.items() if v["meta"].get("DOCKER") == "yes"]
    print(f"hosts with docker: {len(ok)} -> {', '.join(sorted(ok))}")
    print(f"containers: {len(rows)} (running {sum(1 for r in rows if r['state']=='running')})")
    for h in sorted(hosts):
        v = hosts[h]
        print(f"  {h:14s} ssh={v['meta'].get('SSHPORT','-'):5s} docker={v['meta'].get('DOCKER','no'):3s} "
              f"all={v['meta'].get('COUNT_ALL','-'):>3s} parsed={len(v['conts']):>3d} listen={len(v['listen'])}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
