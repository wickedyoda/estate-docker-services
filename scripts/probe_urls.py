#!/usr/bin/env python3
"""Probe each published container port over Tailscale; record scheme, status, title."""
import json, os, subprocess, re, sys
from concurrent.futures import ThreadPoolExecutor
INV = os.environ.get("INV_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
TAILNET = "tail99133.ts.net"
rows = json.load(open(f"{INV}/containers.json"))

def curl(url):
    try:
        p = subprocess.run(["curl", "-sk", "-m", "7", "-o", "-", "-w", "\n@@%{http_code} %{redirect_url}",
                            "--", url], capture_output=True, text=True, timeout=12)
        out = p.stdout or ""
        code, _, redir = out.rpartition("@@")[2].partition(" ")
        body = out.rpartition("@@")[0]
        t = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
        title = re.sub(r"\s+", " ", t.group(1)).strip()[:70] if t else ""
        server = ""
        return dict(code=code.strip(), title=title, redir=redir.strip()[:60], len=len(body))
    except Exception as e:
        return dict(code="", title="", redir="", len=0, err=str(e)[:40])

def probe(job):
    h, port = job["host"], job["port"]
    base = f"{h}.{TAILNET}"
    for scheme in ("https", "http"):
        r = curl(f"{scheme}://{base}:{port}/")
        if r["code"] and r["code"] not in ("000",):
            if r["code"] in ("400", "502", "503") and scheme == "https":
                continue   # TLS on a plaintext port
            r["scheme"] = scheme
            return {**job, **r}
    return {**job, "code": "000", "scheme": "tcp", "title": "", "redir": "", "len": 0}

jobs = []
for r in rows:
    if r["state"] != "running": continue
    for (hp, cp, proto) in r["published"]:
        if proto != "tcp": continue
        if hp in (2375, 9001, 9100, 9090, 9093, 9060, 9115, 8086, 3306, 2222, 2022, 6881, 5055, 5056, 111, 513, 465, 25, 587, 8384):
            jobs.append(dict(host=r["host"], name=r["name"], port=hp, internal=r["image"], skip=True))
            continue
        jobs.append(dict(host=r["host"], name=r["name"], port=hp, internal=r["image"], skip=False))
need = [j for j in jobs if not j["skip"]]
print(f"probing {len(need)} endpoints (skipping {len(jobs)-len(need)} non-web)", file=sys.stderr)
with ThreadPoolExecutor(max_workers=16) as ex:
    res = list(ex.map(probe, need))
json.dump(res, open(f"{INV}/probed.json", "w"), indent=1)
for r in sorted(res, key=lambda x: (x["host"], x["name"], x["port"])):
    print(f"  {r['host']:13s} {r['name']:26s} :{r['port']:<6} {r['scheme']}s? {r['code']:>3s}  {r['title'][:46]:46s} {r['redir'][:28]}")
print(f"skipped: {[(j['host'],j['name'],j['port']) for j in jobs if j['skip']]}", file=sys.stderr)
