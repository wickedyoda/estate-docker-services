#!/bin/bash
# refresh_services_index.sh — rebuild and republish the estate Docker service index.
# Stages: census -> probe every published port -> build HTML -> deploy -> verify.
# Safe to re-run; read-only against the fleet (no container is started or stopped).
set -euo pipefail
S="${SKILL_SCRIPTS:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
INV="${INV_DIR:-$S/../data}"
K="${FLEET_KEY:-/root/.ssh/id_ed25519_jarvis2}"
OUT_HTML="$INV/docker-services.html"
DOCROOT="/root/docker/apache-map/htdocs/docker-services.html"
URL="http://docker2.tail99133.ts.net:8090/docker-services.html"
mkdir -p "$INV/raw"
echo "[1/4] census (ssh sweep over tailnet)"
python3 "$S/collect_services.py"
echo "[2/4] HTTP probe of published ports"
python3 "$S/probe_urls.py" >/dev/null 2>"$INV/probe.log" || { echo "probe failed"; tail -3 "$INV/probe.log"; exit 1; }
python3 "$S/probe_extra.py" >/dev/null 2>&1 || echo "  (extra probes skipped)"
echo "[3/4] build page"
python3 "$S/build_services_page.py"
test -s "$OUT_HTML" || { echo "FAIL: empty html"; exit 1; }
if [ "${SKIP_DEPLOY:-0}" = "1" ]; then
  echo "  SKIP_DEPLOY=1 — build only: $OUT_HTML"
  echo "  $(grep -c 'class=\"url\"' "$OUT_HTML") service links, $(grep -c 'class=\"host\"' "$OUT_HTML") host sections"
  exit 0
fi
echo "[4/4] deploy to docker2 + NAS"
timeout 60 ssh -T -o StrictHostKeyChecking=no -o IdentitiesOnly=yes -p 122 -i "$K" \
  root@docker2.tail99133.ts.net "cat > $DOCROOT && chmod 644 $DOCROOT" < "$OUT_HTML" 2>/dev/null
if mkdir -p /mnt/nashermes/service-index 2>/dev/null; then
  cp "$OUT_HTML" /mnt/nashermes/service-index/ 2>/dev/null || true
fi
# mirror what DEFINES the page, not just the output: the two override inputs and the pipeline itself
cp "$INV/service-overrides.json" "$INV/external-services.json" /mnt/nashermes/service-index/ 2>/dev/null || true
cp "$S"/build_services_page.py "$S"/collect_services.py "$S"/probe_urls.py "$S"/probe_extra.py \
   "$S"/refresh_services_index.sh /mnt/nashermes/service-index/ 2>/dev/null || true
L=$(md5sum "$OUT_HTML" | cut -d' ' -f1)
R=$(timeout 40 ssh -T -o StrictHostKeyChecking=no -o IdentitiesOnly=yes -p 122 -i "$K" \
  root@docker2.tail99133.ts.net "md5sum $DOCROOT" 2>/dev/null | cut -d' ' -f1)
CODE=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "$URL")
SERVED=$(curl -s -m 15 "$URL" | wc -c)
echo "  local md5 $L"
echo "  served md5 $R"
if [ "$L" = "$R" ]; then echo "  DEPLOY OK (md5 match)"; else echo "  FAIL: md5 mismatch"; exit 1; fi
echo "  HTTP $CODE, $SERVED bytes, $(grep -c 'class=\"url\"' "$OUT_HTML") service links, $(grep -c 'class=\"host\"' "$OUT_HTML") host sections"
[ "$CODE" = "200" ] && [ "$SERVED" -gt 10000 ] && echo "ALL GOOD: $URL"
