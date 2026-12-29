#!/bin/bash
# daily_services_sync.sh — once a day: re-census every Docker host and record which
# containers were added or removed since the previous daily snapshot.
#
#   cron:  12 4 * * *  .../daily_services_sync.sh >> /var/log/docker-services-index-daily.log 2>&1
#   output: $INV/changelog.jsonl  (one JSON line per day: added[], removed[], containers)
#           $INV/snapshots/<date>.json (sorted host::container list)
set -uo pipefail
SKILL=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
INV=${INV_DIR:-$SKILL/../data}
SNAP="$INV/snapshots"
mkdir -p "$SNAP"

echo "[$(date -Is)] daily sync start"
flock -w 800 /run/lock/docker-services-index.lock /bin/bash "$SKILL/refresh_services_index.sh"
echo "[$(date -Is)] refresh rc=$?"

python3 - "$INV" "$SNAP" <<'PY'
import datetime, json, os, sys

inv, snap = sys.argv[1], sys.argv[2]
cur = json.load(open(f"{inv}/containers.json"))
cur_keys = sorted({f"{c['host']}::{c['name']}" for c in cur})
today = datetime.date.today().isoformat()
prev_files = sorted(f for f in os.listdir(snap) if f.endswith(".json") and f != f"{today}.json")
prev = json.load(open(f"{snap}/{prev_files[-1]}")) if prev_files else []

added = sorted(set(cur_keys) - set(prev))
removed = sorted(set(prev) - set(cur_keys))
json.dump(cur_keys, open(f"{snap}/{today}.json", "w"), indent=1)

entry = {"date": today, "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
         "containers": len(cur_keys), "added": added, "removed": removed}
with open(f"{inv}/changelog.jsonl", "a") as f:
    f.write(json.dumps(entry) + "\n")

print(f"daily delta {today}: containers={len(cur_keys)} added={len(added)} removed={len(removed)}"
      + (f" (baseline vs {prev_files[-1]})" if prev_files else " (first snapshot)"))
for a in added:
    print("  + " + a)
for r in removed:
    print("  - " + r)
PY
