#!/usr/bin/env python3
"""Emit docker-services.html — estate Docker service index, tailnet URLs.

One card per (host, container). A container publishing several TCP ports is listed ONCE: the best
web endpoint becomes the card link, the others appear beneath it; non-browser ports (git-over-SSH,
SFTP, game/agent/edge ports) stay on the card with the reason instead of repeating the row.

Friendly names: $INV_DIR/service-overrides.json holds estate-wide display names keyed
"host::container". The page also lets a reader rename a card in their own browser (localStorage),
export the set, and hand it back to be made estate-wide.

Sources (produced by collect_services.py / probe_urls.py / probe_extra.py):
  containers.json  probed.json  probed_extra.json  parsed.json  [service-overrides.json]
"""
import json, os, html, datetime, collections

INV = os.environ.get("INV_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
OUT = f"{INV}/docker-services.html"
TAIL = "tail99133.ts.net"

rows = json.load(open(f"{INV}/containers.json"))
hosts = json.load(open(f"{INV}/parsed.json"))
probed = json.load(open(f"{INV}/probed.json"))
try:
    extra = json.load(open(f"{INV}/probed_extra.json"))
except Exception:
    extra = []
try:
    OVR = json.load(open(f"{INV}/service-overrides.json"))
except Exception:
    OVR = {}

# docker3: the *arr stack uses network_mode: service:gluetun, so docker ps attributes every port to
# gluetun while each port is actually a DIFFERENT application -> those stay separate cards.
GLUETUN_MAP = {
    6262: ("HolyArrs", "holyarrs", "also published as books.tyates.one through NPM"),
    7878: ("Radarr", "radarr", ""), 8989: ("Sonarr", "sonarr", ""),
    8686: ("Lidarr", "lidarr", ""), 6767: ("Bazarr", "bazarr", ""),
    9117: ("Jackett", "jackett", ""), 9696: ("Prowlarr", "prowlarr", ""),
    7474: ("autobrr", "autobrr", ""), 8080: ("qBittorrent WebUI", "qbittorrent", ""),
    8089: ("Transmission RPC", "transmission", "maps to container port 9091; needs the RPC password"),
    5055: ("Seerr", "seerr", ""), 5056: ("FlareSolverr", "flaresolverr", "maps to container port 80"),
}
NAMES = {
    "Wicked_Yodas_Wiki": "Wiki.js", "arcane": "Arcane", "BaseSQLServer": "MySQL (family history)",
    "apache-map": "Network Map (Apache)", "Nights_craft_critter": "Crafty 4 (Minecraft)",
    "dumbbox-dumbdrop-1": "DumbDrop", "paperless-ngx-webserver-1": "Paperless-ngx",
    "wickedyoda-wp": "WordPress — wickedyoda.com", "youtubedl-material": "YoutubeDL-Material",
    "cenlaheart.net": "CenlaHeart Clinic site", "nics-site": "NicsCreations site",
    "speedtest-tracker-mothers": "SpeedTest Tracker (Mom's)", "bitwarden": "Vaultwarden",
    "discord_role_bot": "GL.iNet Discord bot", "watchtower-gui": "Watchtower GUI",
    "social-media-preview": "Social Post Preview", "bentopdf": "BentoPDF",
    "nginx-app": "Nginx Proxy Manager", "ansible-controller": "Ansible controller",
    "portainer": "Portainer CE", "remmina": "Remmina (Selkies)", "kiosk": "Kiosk display app",
    "palworld-server": "Palworld server", "playwright": "Playwright service",
    "immich_server": "Immich", "gitea": "Gitea forge", "changedetection": "changedetection.io",
    "portainer_agent": "Portainer Agent", "arcane-agent": "Arcane Agent",
    "Speedtest-tracker": "SpeedTest Tracker", "gluetun": "gluetun (VPN namespace)",
}
# ports that exist but are not browsers -> a line on the card, never a second card
PROTO = {
    ("docker1", "portainer", 8000): "edge/agent port — use the UI on :9443",
    ("docker3", "gitea", 2222): "git over SSH — ssh://git@docker3.tail99133.ts.net:2222",
    ("serv2", "sftpgo", 2022): "SFTP/FTP endpoint — sftp://serv2.tail99133.ts.net:2022",
    ("docker2", "palworld-server", 8212): "REST/RCON game port — no browser interface",
    ("serv2", "Nights_craft_critter", 8136): "agent/TLS port — dashboard is :8134",
    ("serv2", "cenlaheart.net", 8897): "second vhost, no HTTP answer — site is :8896",
    ("docker3", "glutun", 6881): "BitTorrent data (tcp+udp) — no UI",
    ("docker2", "BaseSQLServer", 3306): "MySQL — internal to the estate apps",
}
GENERIC_PROTO = {9001: "Portainer agent (signed API, no UI)", 9100: "metrics exporter",
                 9115: "blackbox probe target", 9060: "log shipper", 3306: "database",
                 6881: "torrent data", 2022: "SFTP/SSH endpoint", 2222: "git over SSH"}
FIX = {
    ("serv1", "nginx-app", 443): dict(cls="ok", txt="TLS front door", title="", url=f"https://serv1.{TAIL}/",
                                      note="Reverse proxy entry — apps are addressed by their own public hostnames here"),
    ("docker3", "wickedyoda-wp", 8085): dict(note="301-redirects to the public site wickedyoda.com"),
}
NO_WEB_HINT = {"arcane-agent": "dials out to the manager, publishes nothing",
               "watchtower": "image auto-update", "telegraf": "metrics shipper",
               "duckdns": "DDNS updater", "smtp-relay": "local mail relay",
               "syslog-server": "rsyslog collector", "decluttarr": "arr download janitor",
               "browserless-chrome": "headless browser for internal jobs"}

probe_map = {}
for p in probed:
    probe_map[(p["host"], p["name"], int(p["port"]))] = p
for h, port, name, sch, code, title in extra:
    k = (h, name, int(port))
    if code and code != "000" and probe_map.get(k, {}).get("code", "") in ("", "000"):
        probe_map[k] = dict(host=h, name=name, port=int(port), scheme=sch, code=code, title=title)

def badge(code):
    if not code or code == "000": return ("dead", "no HTTP answer")
    c = int(code) if str(code).isdigit() else 0
    if 200 <= c < 300: return ("ok", f"HTTP {c}")
    if 300 <= c < 400: return ("ok", f"HTTP {c} redirect")
    if c in (401, 403): return ("auth", f"HTTP {c} sign-in")
    if c == 404: return ("warn", "HTTP 404")
    return ("warn", f"HTTP {c}")

RANK = {"ok": 0, "auth": 1, "warn": 2, "dead": 3, "proto": 4, "unknown": 5}
svc = collections.OrderedDict()
internal = collections.defaultdict(list)

def card_for(key, **kw):
    if key not in svc:
        svc[key] = dict(key=f"{key[0]}::{key[1]}", endpoints=[])
        svc[key].update(kw)
    return svc[key]

def endpoint(h, nm, hp, kind, cls, txt, url, title="", reason=""):
    card_for((h, nm))
    svc[(h, nm)]["endpoints"].append(dict(port=hp, kind=kind, cls=cls, txt=txt, url=url,
                                          title=title, reason=reason))

for r in rows:
    h, nm = r["host"], r["name"]
    if r["state"] != "running":
        continue
    tcp = [p for p in r["published"] if p[2] == "tcp"]
    # ---------- gluetun-owned ports: one card per application ----------
    if h == "docker3" and nm == "glutun":
        for (hp, cp, proto) in tcp:
            if (h, nm, hp) in PROTO or hp in (6881,):
                internal[h].append(dict(name="BitTorrent data (gluetun)", image="qbittorrent / transmission",
                                        note=PROTO.get((h, nm, hp), "tcp+udp 6881, no UI")))
                continue
            disp, owner, note = GLUETUN_MAP.get(hp, (f"gluetun :{hp}", nm, ""))
            pr = probe_map.get((h, nm, hp), {})
            code = pr.get("code", "")
            cls, txt = badge(code) if code else ("unknown", "not probed")
            key = (h, disp)
            c = card_for(key, name=disp, host=h, container=owner, image=r["image"],
                         note=(note + " · " if note else "") + "ingress via gluetun namespace")
            endpoint(h, disp, hp, "web", cls, txt,
                     f"{pr.get('scheme','http')}://{h}.{TAIL}:{hp}/", pr.get("title", ""))
        continue
    # ---------- no published port at all ----------
    if not tcp:
        internal[h].append(dict(name=NAMES.get(nm, nm), image=r["image"],
                                note=NO_WEB_HINT.get(nm, "no published port — internal network only")))
        continue
    disp = NAMES.get(nm, nm)
    c = card_for((h, disp), name=disp, host=h, container=nm, image=r["image"], note="")
    if r["net"] and r["net"] not in ("bridge", "host", nm):
        c["note"] = (c["note"] + " · " if c["note"] else "") + f"network: {r['net']}"
    for (hp, cp, proto) in tcp:
        pr = probe_map.get((h, nm, hp), {})
        code = pr.get("code", "")
        cls, txt = badge(code) if code else ("dead", "no HTTP answer")
        fx = FIX.get((h, nm, hp), {})
        url = fx.get("url") or f"{pr.get('scheme','http')}://{h}.{TAIL}:{hp}/"
        if "cls" in fx:
            cls, txt = fx["cls"], fx["txt"]
        if (h, nm, hp) in PROTO:
            endpoint(h, disp, hp, "proto", "proto", "not a browser port", url, "", PROTO[(h, nm, hp)])
        elif code in ("", "000") and hp in GENERIC_PROTO:
            endpoint(h, disp, hp, "proto", "proto", "not a browser port", url, "", GENERIC_PROTO[hp])
        elif code in ("", "000"):
            endpoint(h, disp, hp, "web", "dead", f"port {hp}: no HTTP answer", url)
        else:
            endpoint(h, disp, hp, "web", cls, txt, url, pr.get("title", ""))
        if "note" in fx:
            c["note"] = (c["note"] + " · " if c["note"] else "") + fx["note"]

key_seen = collections.Counter()
# a card whose only ports are non-browser belongs in the internal list, not the grid
for key in list(svc):
    c = svc[key]
    if not any(e["kind"] == "web" for e in c["endpoints"]):
        internal[c["host"]].append(dict(name=c["name"], image=c["image"],
                                        note="; ".join(e["reason"] or f"port {e['port']}" for e in c["endpoints"])))
        del svc[key]
        continue
    web = sorted([e for e in c["endpoints"] if e["kind"] == "web"],
                 key=lambda e: (RANK.get(e["cls"], 9), e["port"]))
    pro = [e for e in c["endpoints"] if e["kind"] == "proto"]
    c["endpoints"] = web + pro
    c["primary"] = web[0] if web else pro[0]
    c["cls"] = c["primary"]["cls"]
    c["txt"] = c["primary"]["txt"]
    # stable identity for overrides: host::container (ports disambiguate the rare collision)
    base_key = f"{c['host']}::{c['container']}"
    c["key"] = base_key if key_seen.setdefault(base_key, 0) == 0 else f"{base_key}@{c['primary']['port']}"
    key_seen[base_key] = key_seen.get(base_key, 0) + 1
    c["display"] = OVR.get(c["key"], {}).get("name", c["name"])
    c["custom"] = c["key"] in OVR and OVR[c["key"]].get("name") not in (None, c["name"])
    c["hidden"] = bool(OVR.get(c["key"], {}).get("hidden"))
    if c["custom"]:
        c["note"] = (c["note"] + " · " if c["note"] else "") + f"container: {c['container']} (renamed estate-wide)"

HOSTMETA = {h: dict(ver=v["meta"].get("DOCKERVER", "").replace("Docker version ", "Docker "),
                    up=v["meta"].get("UPTIME", ""), real=v["meta"].get("REALHOSTNAME", h),
                    total=len(v["conts"])) for h, v in hosts.items() if v["meta"].get("DOCKER") == "yes"}
ORDER = ["serv1", "docker1", "docker2", "docker3", "serv2", "super-hermes", "perry1", "mother2",
         "Brandon-PC", "dee-pc"]
DESC = {"serv1": "Edge / reverse proxy (Nginx Proxy Manager) — public entry point for the estate",
        "docker1": "Paperless-ngx, kiosk, Arcane, Portainer, speedtests",
        "docker2": "Monitoring stack (Grafana/Prometheus/Influx), network map, Palworld, MySQL, reddit-mod",
        "docker3": "Media stack behind gluetun VPN, Immich, Wiki.js, WordPress, HolyArrs",
        "serv2": "Public + hobby sites, Vaultwarden, Gotify, changedetection, Minecraft",
        "super-hermes": "Hermes agent gateway (this host) + Firecrawl/Playwright",
        "perry1": "Perry's site (ex mother1) — speedtest tracker + agent", "mother2": "Mother's site — speedtest tracker + agent",
        "Brandon-PC": "Windows 11 Pro — Docker Desktop (agent host)",
        "dee-pc": "Windows 11 — Docker Desktop, Speedtest Tracker"}

now = datetime.datetime.now(datetime.timezone.utc)
central = now - datetime.timedelta(hours=6)
cards = list(svc.values())
n_ports = sum(len(c["endpoints"]) for c in cards)
n_web = sum(1 for c in cards for e in c["endpoints"] if e["kind"] == "web")
n_multi = sum(1 for c in cards if len(c["endpoints"]) > 1)
ncont = sum(len(v["conts"]) for h, v in hosts.items() if v["meta"].get("DOCKER") == "yes")
n_win = sum(1 for h in HOSTMETA if "Windows" in hosts[h]["meta"].get("OS", ""))

def esc(s): return html.escape(str(s or ""), quote=True)

# ---------- declared services that do not live under a censused Docker engine ----------
# $INV/external-services.json: hosts where the fleet key is not authorised (so `docker ps` is
# unavailable) but a service is known to run. Each one is re-probed live at build time, so the badge
# is a measurement, never a claim carried forward from the file.
try:
    EXTERNAL = json.load(open(f"{INV}/external-services.json"))
except Exception:
    EXTERNAL = []

import urllib.request, urllib.error, ssl
import re as _re
_CTX = ssl.create_default_context(); _CTX.check_hostname = False; _CTX.verify_mode = ssl.CERT_NONE

def live_probe(u):
    """Return (http_code, page_title_or_json_body). Empty code means unreachable."""
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "estate-service-index/1.0"})
        with urllib.request.urlopen(req, timeout=8, context=_CTX) as r:
            body = r.read(30000).decode("utf-8", "replace")
            m = _re.search(r"<title[^>]*>(.*?)</title>", body, _re.S | _re.I)
            if m:
                return str(r.status), _re.sub(r"\s+", " ", m.group(1)).strip()[:70]
            # no <title>: show a short readable preview, never a wall of markup
            txt = _re.sub(r"\s+", " ", _re.sub(r"<[^>]+>", " ", body[:1200])).strip()
            return str(r.status), (txt[:58] + "…") if len(txt) > 58 else txt
    except urllib.error.HTTPError as e:
        return str(e.code), ""
    except Exception:
        return "", ""

ext_sections = []
for grp in EXTERNAL:
    eh = grp["host"]
    ecards = []
    for s in grp.get("services", []):
        dev = s.get("device", eh)          # a category group can span many devices
        code, title = live_probe(s["url"])
        cls, txt = badge(code)
        pm = _re.search(r":(\d+)", s["url"])
        port = int(pm.group(1)) if pm else (443 if s["url"].startswith("https") else 80)
        note = s.get("note", "")
        if s.get("info_url"):
            ic, ib = live_probe(s["info_url"])
            try:
                j = json.loads(ib)
                if isinstance(j, dict) and j.get("Version"):
                    note = f"{j.get('ServerName', s['name'])} · {j.get('ProductName', s['name'])} {j['Version']}"
            except Exception:
                pass
        endpoints = [dict(port=port, kind="web", cls=cls, txt=txt, url=s["url"], title=title, reason="")]
        # every alternative port is probed too — a badge that was never measured is not a badge
        for a in s.get("alts", []):
            ac, at = live_probe(a["url"])
            acls, atxt = badge(ac)
            am = _re.search(r":(\d+)", a["url"])
            aport = int(am.group(1)) if am else (443 if a["url"].startswith("https") else 80)
            endpoints.append(dict(port=aport, kind="web", cls=acls, txt=atxt, url=a["url"],
                                  title=at, reason=a.get("label", "")))
        if dev != eh:
            note = (note + " · " if note else "") + f"device: {dev}"
        c = dict(name=s["name"], host=dev, container=s.get("container", s["name"]), image=s.get("image", "declared"),
                 note=note, evidence=s.get("evidence", ""),
                 endpoints=endpoints)
        c["primary"] = c["endpoints"][0]
        c["cls"], c["txt"] = cls, txt
        c["key"] = f"{dev}::{s.get('container', s['name'])}"
        c["display"] = OVR.get(c["key"], {}).get("name", s["name"])
        c["custom"] = bool(OVR.get(c["key"], {}).get("name")) and c["display"] != s["name"]
        c["hidden"] = bool(OVR.get(c["key"], {}).get("hidden"))
        ecards.append(c)
    if ecards:
        ext_sections.append((grp.get("title", f"{eh}.{TAIL}"), grp.get("meta", ""), grp.get("desc", ""), ecards))
n_ext = sum(len(x[3]) for x in ext_sections)

out = [f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Estate Docker Services · Tailscale index</title>
<link rel="icon" href="assets/favicon.ico" sizes="any">
<link rel="icon" type="image/png" href="assets/favicon.png" sizes="64x64">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<meta name="theme-color" content="#0b0f14">
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f151e;--line:#1e2937;--tx:#dbe4ee;--dim:#8b9bb0;
--acc:#4cc2ff;--ok:#3ddc97;--auth:#ffc861;--warn:#ff8f6b;--dead:#6f7d8f;--proto:#7ea6c9;--mine:#c9a6ff;
--mono:ui-monospace,SFMono-Regular,Menlo,monospace}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
header{{padding:26px 22px 16px;border-bottom:1px solid var(--line);background:linear-gradient(180deg,#0e1620,#0b0f14)}}
header .logo{{display:block;height:64px;width:auto;margin:0 0 12px}}
h1{{margin:0 0 6px;font-size:21px;letter-spacing:.2px}}
.sub{{color:var(--dim);font-size:13.5px;max-width:100ch}}
.stats{{display:flex;flex-wrap:wrap;gap:14px;margin-top:14px}}
.stat{{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:8px 13px;font-size:13px}}
.stat b{{display:block;font-size:19px;color:var(--acc);font-family:var(--mono)}}
main{{padding:18px 22px 60px}}
.toolbar{{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:14px}}
input[type=search]{{flex:1;min-width:220px;background:var(--panel);border:1px solid var(--line);color:var(--tx);
border-radius:9px;padding:9px 12px;font-size:14px}}
.legend{{display:flex;gap:12px;font-size:12.5px;color:var(--dim);flex-wrap:wrap}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:1px}}
.editbar{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:var(--panel2);border:1px solid var(--line);
border-radius:10px;padding:8px 12px;font-size:12.5px;color:var(--dim);margin-bottom:16px}}
.btn{{cursor:pointer;border:1px solid var(--line);background:#0b131c;color:#c8d6e6;border-radius:7px;padding:3px 10px;font-size:12.5px}}
.btn:hover{{border-color:var(--acc);color:var(--acc)}}
.host{{margin:22px 0 8px;padding:11px 14px;background:var(--panel2);border:1px solid var(--line);border-radius:11px;
display:flex;flex-wrap:wrap;gap:12px;align-items:baseline}}
.host h2{{margin:0;font-size:16.5px;font-family:var(--mono);color:var(--acc)}}
.host .meta{{color:var(--dim);font-size:12.5px;font-family:var(--mono)}}
.host .desc{{width:100%;color:var(--dim);font-size:13px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:12px;margin:0 0 6px;align-items:start}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:12px 13px;display:flex;
flex-direction:column;gap:6px;overflow-wrap:anywhere}}
.card.multi{{border-color:#24405a}}
.card.mine{{border-color:#3d2f56}}
.card.off{{opacity:.62}}
.top{{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}}
.nm{{font-weight:650;font-size:15px}}
.tags{{display:flex;gap:6px;align-items:center;flex-wrap:wrap;justify-content:flex-end}}
.badge{{font:600 11px/1.6 var(--mono);padding:1px 7px;border-radius:20px;white-space:nowrap;border:1px solid transparent}}
.ok{{color:#062;background:rgba(61,220,151,.16);border-color:rgba(61,220,151,.35)}}
.auth{{color:#63440a;background:rgba(255,200,97,.16);border-color:rgba(255,200,97,.35)}}
.warn{{color:#5a2416;background:rgba(255,143,107,.16);border-color:rgba(255,143,107,.35)}}
.dead,.unknown{{color:#5a6a7d;background:rgba(111,125,143,.14);border-color:rgba(111,125,143,.3)}}
.proto{{color:#3d5a70;background:rgba(126,166,201,.10);border-color:rgba(126,166,201,.28)}}
.multi-tag,.custom-tag{{font:600 10.5px/1.5 var(--mono);color:var(--proto);border:1px solid #24405a;border-radius:20px;padding:0 7px}}
.custom-tag{{color:var(--mine);border-color:#3d2f56}}
a.url{{font:13.5px/1.45 var(--mono);color:var(--acc);text-decoration:none;word-break:break-all}}
a.url:hover{{text-decoration:underline}} a.url.sec{{font-size:12.5px;color:#8fc7ee}}
.row{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12px;color:var(--dim)}}
.port{{font:600 11.5px/1.5 var(--mono);background:#0b131c;border:1px solid var(--line);border-radius:6px;padding:0 6px;color:#9fd7ff}}
.copy,.edit{{cursor:pointer;border:1px solid var(--line);background:#0b131c;color:var(--dim);border-radius:6px;
padding:1px 7px;font-size:11.5px}}.copy:hover,.edit:hover{{color:var(--tx);border-color:var(--acc)}}
.hide{{cursor:pointer;border:1px solid var(--line);background:#0b131c;color:var(--dim);border-radius:6px;
padding:1px 7px;font-size:11.5px}}.hide:hover{{color:var(--warn);border-color:var(--warn)}}
.rename[hidden]{{display:none}}
.hidetag{{font:600 10.5px/1.5 var(--mono);color:var(--warn);border:1px solid #5a3a2a;border-radius:20px;padding:0 7px}}
.card.is-hidden{{border-style:dashed;border-color:#5a3a2a}}
#userhiddenblk{{display:none}}
.ttl{{color:var(--dim);font-style:italic}}
.ep{{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;padding:4px 0;border-top:1px dashed #17212d}}
.ep.first{{border-top:none;padding-top:1px}}
.ep .code{{font:600 10.5px/1.5 var(--mono)}}
.ep.proto-line .code{{color:var(--proto)}}
.rename{{display:flex;gap:6px;margin-top:2px}}
.rename input{{flex:1;background:#0b131c;border:1px solid var(--acc);color:var(--tx);border-radius:7px;padding:4px 8px;font-size:13px}}
ul.int{{list-style:none;padding:0;margin:6px 0 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:4px 14px}}
ul.int li{{font-size:12.5px;color:var(--dim);border-bottom:1px dashed #17212d;padding:3px 0}}
ul.int b{{color:#b9c8da;font-weight:600}}
.note{{margin:14px 0;padding:12px 14px;border:1px solid var(--line);border-radius:11px;background:var(--panel2);font-size:13.5px}}
.note h3{{margin:0 0 7px;font-size:14px;color:#c8d6e6}}
.bad{{color:var(--warn)}} .hold{{color:var(--auth)}}
footer{{padding:18px 22px;border-top:1px solid var(--line);color:var(--dim);font-size:12.5px}}
code{{font-family:var(--mono);background:#0b131c;border-radius:4px;padding:1px 5px;border:1px solid var(--line)}}
#toast{{position:fixed;right:16px;bottom:16px;background:#16212e;border:1px solid var(--acc);color:var(--tx);
padding:9px 13px;border-radius:9px;font-size:13px;opacity:0;transition:.2s;pointer-events:none;max-width:60ch}}
#toast.show{{opacity:1}}
</style></head><body>
<header>
<img class="logo" src="assets/logo.png" alt="Estate Docker Services" height="64" width="274">
<h1>Estate Docker Services — Tailscale index</h1>
<div class="sub">Every container with a published port on every Docker host in the estate, probed live from the tailnet.
Links use Tailscale MagicDNS names on <code>{TAIL}</code>; your machine must be on the tailnet for them to open.
<b>One card per container:</b> a container publishing several ports lists them all on that card — the working web
endpoint first, the rest beneath it, and non-browser ports (git-over-SSH, SFTP, agent and game ports) shown with the
reason rather than repeated as duplicate rows. A closing section lists declared services that are <b>not</b> under a
censused Docker engine — those are re-probed live at every build, so their badges are measurements too.</div>
<div class="stats">
<div class="stat"><b>{len(HOSTMETA)}</b>Docker hosts</div>
<div class="stat"><b>{n_win}</b>Windows Desktop</div>
<div class="stat"><b>{ncont}</b>containers</div>
<div class="stat"><b>{len(cards)}</b>service cards</div>
<div class="stat"><b>{n_ports}</b>endpoints</div>
<div class="stat"><b>{n_multi}</b>multi-port</div>
<div class="stat"><b>{n_ext}</b>declared services</div>
<div class="stat"><b>{sum(1 for c in cards if c['cls']=='ok')}</b>answering 200/3xx</div>
<div class="stat"><b>{central.strftime('%Y-%m-%d %H:%M')} CT</b>generated</div>
</div></header>
<main>
<div class="toolbar"><input type="search" id="q" placeholder="filter: name, host, port, container, image, page title…" autocomplete="off">
<div class="legend"><span><span class="dot" style="background:var(--ok)"></span>answering</span>
<span><span class="dot" style="background:var(--auth)"></span>needs sign-in</span>
<span><span class="dot" style="background:var(--warn)"></span>unexpected</span>
<span><span class="dot" style="background:var(--dead)"></span>no HTTP</span>
<span><span class="dot" style="background:var(--proto)"></span>not a browser port</span></div></div>
<div class="editbar"><b style="color:#c8d6e6">Make it yours:</b> <span class="custom-tag">✎</span> renames a card,
<b style="color:var(--warn)">✕ hide</b> dismisses one into a "Hidden by you" section at the bottom.
Names live in this browser's storage, hides live in a cookie — nothing on the server changes and other people's views are untouched.
<button class="btn" id="exp">Export my names</button><button class="btn" id="imp">Import</button>
<button class="btn" id="unhide">Unhide all</button><button class="btn" id="rst">Reset mine</button>
<span id="mine-count"></span><span id="hidden-count" style="color:var(--warn)"></span></div>"""]

def card_block(c):
    """One service card. Used for Docker containers and for declared non-Docker services alike."""
    eps = c["endpoints"]; prim = c["primary"]
    search = " ".join([c["name"], c["display"], c["container"], c["image"], c["host"],
                       c.get("evidence", "")] +
                      [f"{e['port']} {e['url']} {e['title']} {e['reason']}" for e in eps]).lower()
    tags = []
    if len(eps) > 1: tags.append(f'<span class="multi-tag">{len(eps)} ports</span>')
    if c["custom"]: tags.append('<span class="custom-tag">renamed</span>')
    tags.append(f'<span class="badge {c["cls"]}">{esc(c["txt"])}</span>')
    tags.append('<button class="edit" title="rename in this browser">✎</button>')
    tags.append('<button class="hide" title="hide this card in this browser">✕ hide</button>')
    if c.get("hidden"):
        tags.insert(0, '<span class="hidetag">hidden estate-wide</span>')
    head = f'<a class="url" href="{esc(prim["url"])}" target="_blank" rel="noopener">{esc(prim["url"])}</a>'
    lines = [f'<div class="ep first"><span class="port">:{prim["port"]}</span><span>{esc(c["container"])}</span>'
             + (f'<span class="ttl">{esc(prim["title"])}</span>' if prim["title"] else "")
             + f'<button class="copy" data-u="{esc(prim["url"])}">copy</button></div>']
    for e in eps[1:]:
        chip = f'<span class="code {e["cls"]}">{esc(e["txt"])}</span>'
        if e["kind"] == "proto":
            lines.append(f'<div class="ep proto-line"><span class="port">:{e["port"]}</span>{chip}'
                         f'<span>{esc(e["reason"] or "not a browser port")}</span></div>')
        else:
            lines.append(f'<div class="ep"><span class="port">:{e["port"]}</span>{chip}'
                         f'<a class="url sec" href="{esc(e["url"])}" target="_blank" rel="noopener">{esc(e["url"])}</a>'
                         f'<button class="copy" data-u="{esc(e["url"])}">copy</button>'
                         + (f'<span class="ttl">{esc(e["title"])}</span>' if e["title"] else "") + '</div>')
    note = f'<div class="row"><span>{esc(c["note"])}</span></div>' if c["note"] else ""
    ev = (f'<div class="row"><span class="ttl">verified: {esc(c["evidence"])}</span></div>'
          if c.get("evidence") else "")
    return f"""<div class="card{' multi' if len(eps)>1 else ''}{' mine' if c['custom'] else ''}{' off' if c.get('hidden') else ''}" data-key="{esc(c['key'])}" data-base="{esc(c['name'])}" data-hidden="{'1' if c.get('hidden') else '0'}" data-s="{esc(search)}">
<div class="top"><span class="nm">{esc(c['display'])}</span><span class="tags">{''.join(tags)}</span></div>
{head}{''.join(lines)}{note}{ev}<div class="row"><span>{esc(c['image'][:52])}</span></div>
<div class="rename" hidden><input type="text" placeholder="friendly name for this browser" value=""><button class="btn ok-save">save</button><button class="btn clr">clear</button></div></div>"""


for h in ORDER:
    if h not in HOSTMETA: continue
    items = [c for c in cards if c["host"] == h and not c.get("hidden")]
    items.sort(key=lambda c: (RANK.get(c["cls"], 9), c["display"].lower()))
    ints = sorted(internal.get(h, []), key=lambda c: c["name"].lower())
    out.append(f"""<section class="hostblk" data-host="{esc(h)}">
<div class="host"><h2>{esc(h)}.{TAIL}</h2><span class="meta">{esc(HOSTMETA[h]['real'])} · {esc(HOSTMETA[h]['ver'])} · {HOSTMETA[h]['total']} containers · {esc(HOSTMETA[h]['up'])}</span>
<div class="desc">{esc(DESC.get(h, ''))}</div></div><div class="grid">""")
    for c in items:
        out.append(card_block(c))
    out.append("</div>")
    if ints:
        lis = "".join(f"<li><b>{esc(i['name'])}</b> — {esc(i['note'])}</li>" for i in ints)
        out.append(f'<details style="margin:4px 0 10px"><summary style="color:var(--dim);font-size:13px;cursor:pointer">{len(ints)} internal / non-browser containers</summary><ul class="int">{lis}</ul></details>')
    out.append("</section>")

for etitle, emeta, edesc, ecards in ext_sections:
    eslug = _re.sub(r"[^a-z0-9]+", "-", etitle.lower()).strip("-")
    out.append(f"""<section class="hostblk" data-host="{esc(eslug)}">
<div class="host"><h2>{esc(etitle)}</h2><span class="meta">{esc(emeta)}</span>
<div class="desc">{esc(edesc)}</div></div><div class="grid">""")
    for c in ecards:
        out.append(card_block(c))
    out.append("</div></section>")

estate_hidden = [c for c in cards if c.get("hidden")] + [c for g in ext_sections for c in g[3] if c.get("hidden")]
if estate_hidden:
    out.append(f"""<section class="hostblk" data-host="estatehidden">
<div class="host"><h2>Hidden estate-wide</h2><span class="meta">{len(estate_hidden)} card(s) · set in service-overrides.json</span>
<div class="desc">These still exist and still answer — they are kept out of the main grid for <b>everyone</b> who opens this page.
Ask F.R.I.D.A.Y. to un-hide one, or tick it in your own copy of the overrides file.</div></div><div class="grid">""")
    for c in estate_hidden:
        out.append(card_block(c))
    out.append("</div></section>")

out.append("""<section class="hostblk" id="userhiddenblk" data-host="userhidden">
<div class="host"><h2>Hidden by you</h2><span class="meta" id="hidden-meta"></span>
<div class="desc">Cards you dismissed with <b>✕ hide</b> land here instead of vanishing. Stored in a cookie in this browser
only — nobody else's view changes, and nothing on the server is touched.</div></div>
<div class="grid" id="hidden-zone"></div></section>

""")

out.append("""<section class="hostblk" data-host="held"><div class="host"><h2>Held offline — do not start</h2>
<div class="desc">Per standing instruction; deliberately omitted from the link grid above.</div></div>
<div class="grid"><div class="card off"><div class="top"><span class="nm">Recipe app (docker3)</span>
<span class="badge dead">offline by request</span></div>
<div class="row"><span>recipe-app-frontend / backend / mysql — containers and images removed 2026-12-10;
the three volumes (<code>recipe-app_mysql_data</code>, <code>recipe-app_media</code>, <code>recipe-app_backend_media</code>)
and <code>/root/docker/recipe-app</code> are intact.</span></div>
<div class="row"><span class="hold">No link is published and the roster guard no longer lists them.</span></div></div></div></section>

<div class="note"><h3>Hosts and nodes deliberately not listed (checked, not guessed)</h3>
<ul class="int">
<li><b>nas</b> — Docker answers <code>no</code> by design (SMB only); verified over ssh:22.</li>
<li><b>test1</b> — reachable over tailnet, no Docker engine installed.</li>
<li><b>desktop-80sl9nb</b> (nights-desktop) — shares a Portainer agent and an Arcane environment, but it sits on a
<span class="bad">different Tailscale account</span>, so neither the fleet key nor the retired flint4 key is authorised
there; container list unverified.</li>
<li><b>Sams, sams-surface, travers-desk</b> — Windows nodes, port 22 open, key refused; no Docker agent answering.</li>
<li><b>mango2, brume3, somerandomos, arr, i-pad, and the VMs</b> — key not authorised or node offline.</li>
<li><b>travers-mac-mini</b> — no Docker engine reachable from here (<code>ssh:22</code> publickey denied,
<code>:122</code> refused, fleet key not installed), so its container list is not censused; the services it hosts are
listed in the section above from a live probe instead.</li>
<li><b>flint4 / wickedyoda-home, john-velica-7, jenn-router, gigi-router, beryl7-ap, comet-5g / poe / pro / x,
macmini-kvm, kvm-workbench, slate7-pro-travel, wickedyoda-mother, wickedyoda-mudi</b> — routers, APs and KVM gadgets on
OpenWrt/vendor firmware, no Docker.</li>
</ul></div></main><footer>""")

out.append(f"""Generated {now.strftime('%Y-%m-%d %H:%M:%S UTC')} ({central.strftime('%H:%M US Central')} on {central.strftime('%Y-%m-%d')}) from
<code>docker ps -a</code> + <code>docker inspect</code> on {len(HOSTMETA)} hosts (Linux over ssh:122/22, Windows Docker Desktop
over ssh:22 + PowerShell) and a live HTTP probe of every published TCP port from a tailnet node; refreshed every 2 hours.
Badges show the real response code: <b>200/3xx</b> open, <b>401/403</b> up but sign-in gated, <b>no HTTP answer</b> means the
port serves something other than a browser page. Your renames live in this browser's localStorage; the estate-wide set is
<code>service-overrides.json</code> next to the build on the gateway.</footer>
<div id="toast"></div>""")

out.append("""<div id="refreshbar" style="margin:18px 22px 0;padding:12px 14px;border:1px solid var(--line);border-radius:11px;background:var(--panel2);display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:12.5px;color:var(--dim)">
  <b style="color:#c8d6e6">Live inventory</b>
  <span id="rb-last">last build: ?</span>
  <button class="btn" id="refreshbtn">↻ Refresh now</button>
  <span id="rb-msg"></span>
  <span style="margin-left:auto">runs the same census + probe + build as the 2-hour cron, now</span>
</div>""")

out.append(r"""<script>
const LS='svcIndexNames.v1';
function enc(o){try{return btoa(unescape(encodeURIComponent(JSON.stringify(o)))).replace(/=+$/,'').replace(/\+/g,'-').replace(/\//g,'_')}catch(e){return ''}}
function dec(s){try{return JSON.parse(decodeURIComponent(escape(atob(s.replace(/-/g,'+').replace(/_/g,'/')))))}catch(e){return null}}
let mine={}; try{mine=JSON.parse(localStorage.getItem(LS)||'{}')}catch(e){mine={}}
// a #names=… fragment wins over storage, so a renamed view can be bookmarked or handed to someone
const hm=location.hash.match(/names=([A-Za-z0-9_\-]+)/); if(hm){const o=dec(hm[1]); if(o&&typeof o==='object')mine=Object.assign(mine,o);}
// ---- hidden cards: a cookie, because this page has no accounts — the cookie IS the preference ----
const CK='svcHidden';
function getCookie(n){const m=document.cookie.match(new RegExp('(?:^|; )'+n+'=([^;]*)'));return m?decodeURIComponent(m[1]):'';}
function setCookie(n,v){document.cookie=n+'='+encodeURIComponent(v)+'; path=/; max-age='+(365*24*3600)+'; SameSite=Lax';}
let hidden=new Set();
try{(JSON.parse(dec(getCookie(CK))||'[]')||[]).forEach(k=>hidden.add(k));}catch(e){}
const hH=location.hash.match(/hidden=([A-Za-z0-9_\-]+)/);
if(hH){try{(JSON.parse(dec(hH[1]))||[]).forEach(k=>hidden.add(k));}catch(e){}}
// remember where every card started so un-hiding puts it back in place, not at the end
const home=new Map();
document.querySelectorAll('.card[data-key]').forEach(c=>home.set(c.dataset.key,{p:c.parentElement,n:c.nextElementSibling}));
function syncHidden(){
  const zone=document.getElementById('hidden-zone');
  document.querySelectorAll('.card[data-key]').forEach(c=>{
    const want=hidden.has(c.dataset.key);
    if(want&&zone&&c.parentElement!==zone)zone.appendChild(c);
    else if(!want&&zone&&c.parentElement===zone){
      const h=home.get(c.dataset.key);
      if(h&&h.p){if(h.n&&h.n.parentElement===h.p)h.p.insertBefore(c,h.n);else h.p.appendChild(c);}
    }
    c.classList.toggle('is-hidden',want);
    const b=c.querySelector('.hide'); if(b)b.textContent=want?'show':'✕ hide';
  });
  const n=hidden.size, blk=document.getElementById('userhiddenblk');
  if(blk)blk.style.display=n?'block':'none';
  const meta=document.getElementById('hidden-meta'); if(meta)meta.textContent=n?n+' card(s) hidden in this browser':'';
  const hc=document.getElementById('hidden-count'); if(hc)hc.textContent=n?' · '+n+' hidden by you':'';
  setCookie(CK,enc(JSON.stringify([...hidden])));
  const h='#names='+enc(mine)+(n?'&hidden='+enc(JSON.stringify([...hidden])):'');
  if(location.hash!==h)history.replaceState(null,'',h);
  doFilter();
}
const toast=(m)=>{const t=document.getElementById('toast');t.textContent=m;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600);};
function applyNames(){
  let n=0;
  document.querySelectorAll('.card').forEach(c=>{
    if(!c.dataset.key)return;
    const k=c.dataset.key, base=c.dataset.base, inp=c.querySelector('.rename input');
    const v=mine[k];
    if(v){c.querySelector('.nm').textContent=v;c.classList.add('mine');n++;}
    else{c.querySelector('.nm').textContent=base;c.classList.remove('mine');}
    if(inp)inp.value=v||'';
    c.dataset.s=(c.dataset.s.split(' § ')[0]+' § '+(v||'')).toLowerCase();
  });
  const el=document.getElementById('mine-count'); if(el)el.textContent=n?`${n} renamed by you`:'';
}
function save(){
  localStorage.setItem(LS,JSON.stringify(mine));
  applyNames();
  syncHidden();
}
document.querySelectorAll('.card').forEach(c=>{
  const box=c.querySelector('.rename'); if(!box)return;
  const inp=box.querySelector('input');
  c.querySelector('.edit').addEventListener('click',()=>{box.hidden=!box.hidden;if(!box.hidden)inp.focus();});
  box.querySelector('.ok-save').addEventListener('click',()=>{const v=inp.value.trim();if(v)mine[c.dataset.key]=v;else delete mine[c.dataset.key];box.hidden=true;save();toast(v?'Renamed in this browser — Export or the URL bar to share it':'Name cleared');});
  box.querySelector('.clr').addEventListener('click',()=>{delete mine[c.dataset.key];box.hidden=true;save();});
  inp.addEventListener('keydown',e=>{if(e.key==='Enter')box.querySelector('.ok-save').click();if(e.key==='Escape')box.hidden=true;});
  const hb=c.querySelector('.hide');
  if(hb)hb.addEventListener('click',()=>{
    const k=c.dataset.key;
    if(hidden.has(k)){hidden.delete(k);syncHidden();toast('Shown again — the card went back where it belongs');}
    else{hidden.add(k);syncHidden();toast('Hidden in this browser only. It waits in "Hidden by you" at the bottom.');}
  });
});
const be=document.getElementById('exp'); if(be)be.addEventListener('click',()=>{
  const t=JSON.stringify(mine,null,1);
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(()=>toast('Copied — send it to F.R.I.D.A.Y. to make the names estate-wide'),()=>prompt('Copy these names:',t));}
  else prompt('Copy these names:',t);
});
const bi=document.getElementById('imp'); if(bi)bi.addEventListener('click',()=>{
  const t=prompt('Paste a names block (JSON) exported from this page:');if(!t)return;
  try{const o=JSON.parse(t);Object.keys(o).forEach(k=>{if(o[k])mine[k]=o[k];});save();toast('Imported '+Object.keys(o).length+' names');}catch(e){toast('That was not valid JSON');}
});
const br=document.getElementById('rst'); if(br)br.addEventListener('click',()=>{mine={};save();toast('Your renames cleared');});
const bu=document.getElementById('unhide'); if(bu)bu.addEventListener('click',()=>{hidden=new Set();syncHidden();toast('Nothing hidden any more');});
function doFilter(){
  const el=document.getElementById('q'); const v=(el?el.value:'').trim().toLowerCase();
  document.querySelectorAll('.card').forEach(c=>{c.style.display=(!v||(c.dataset.s||'').includes(v))?'':'none';});
  document.querySelectorAll('.hostblk').forEach(s=>{
    if(s.id==='userhiddenblk'){s.style.display=hidden.size?'block':'none';return;}
    const vis=[...s.querySelectorAll('.card')].some(c=>c.style.display!=='none');
    s.style.display=vis?'':'none';});
}
applyNames();
syncHidden();
const q=document.getElementById('q');
q.addEventListener('input',doFilter);
document.addEventListener('click',e=>{if(!e.target.classList.contains('copy'))return;
const t=e.target;navigator.clipboard&&navigator.clipboard.writeText(t.dataset.u).then(()=>{t.textContent='copied';setTimeout(()=>t.textContent='copy',1200);});});
const rb=document.getElementById('refreshbtn'), rbm=document.getElementById('rb-msg'), rbl=document.getElementById('rb-last');
const RAPI='http://super-hermes.tail99133.ts.net:8095';
function rbTime(s){try{return new Date(s).toLocaleString();}catch(e){return s||'';}}
if(rbl){fetch(RAPI+'/status',{cache:'no-store'}).then(r=>r.json()).then(j=>{rbl.textContent='last build: '+rbTime(j.last_build)+(j.running?' · refreshing…':'');}).catch(()=>{rbl.textContent='last build: unknown (gateway API unreachable)';});}
if(rb){rb.addEventListener('click',async()=>{
  rb.disabled=true; rbm.textContent='asking the gateway…';
  try{
    const j=await (await fetch(RAPI+'/refresh',{cache:'no-store'})).json();
    rbm.textContent=j.started?'refresh started — re-censusing hosts…':'a refresh is already running — waiting…';
    for(let i=0;i<90;i++){
      await new Promise(s=>setTimeout(s,2000));
      const st=await (await fetch(RAPI+'/status',{cache:'no-store'})).json();
      if(!st.running){rbm.textContent='done — reloading…'; location.reload(); return;}
      rbm.textContent='refreshing… '+(st.elapsed?st.elapsed+'s':'');
    }
    rbm.textContent='still running — reload in a minute';
  }catch(e){rbm.textContent='gateway API unreachable: '+e;}
  rb.disabled=false;
});}
</script></body></html>""")

open(OUT, "w", encoding="utf-8").write("\n".join(out))
print(f"wrote {OUT} — {os.path.getsize(OUT)} bytes")
print(f"hosts={len(HOSTMETA)} cards={len(cards)} endpoints={n_ports} web_urls={n_web} multi-port={n_multi} internal={sum(len(v) for v in internal.values())}")
for h in ORDER:
    cs = [c for c in cards if c["host"] == h]
    if cs or h in HOSTMETA:
        print(f"  {h:13s} {len(cs):2d} cards, {sum(len(c['endpoints']) for c in cs):2d} endpoints, {len(internal.get(h,[])):2d} internal")
