#!/bin/bash
# docker-entrypoint.sh — serve the built service index, optionally re-censusing on a timer.
#   PORT            HTTP port to serve on (default 8080)
#   INV_DIR         data directory holding docker-services.html (default /app/data)
#   REFRESH_HOURS   run the census every N hours; 0 disables (default 0)
#   FLEET_KEY       SSH key for the fleet hosts (default /keys/id_ed25519_jarvis2)
set -uo pipefail

INV="${INV_DIR:-/app/data}"
PORT="${PORT:-8080}"
REFRESH_HOURS="${REFRESH_HOURS:-0}"
KEY="${FLEET_KEY:-/keys/id_ed25519_jarvis2}"

mkdir -p "$INV"
if [ -d /app/assets ]; then
  cp -r /app/assets "$INV/" 2>/dev/null || true
fi

publish() {
  if [ -s "$INV/docker-services.html" ]; then
    cp -f "$INV/docker-services.html" "$INV/index.html"
  fi
}
publish

if [ ! -s "$INV/index.html" ]; then
  cat > "$INV/index.html" <<'HTML'
<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Estate Docker Services</title>
<link rel="icon" href="assets/favicon.ico">
<style>body{margin:0;background:#0b0f14;color:#dbe4ee;font:16px/1.5 system-ui,sans-serif}
main{max-width:640px;margin:12vh auto;padding:0 24px}img{height:64px}a{color:#4cc2ff}</style></head>
<body><main><img src="assets/logo.png" alt="Estate Docker Services">
<h1>No page built yet</h1>
<p>Run the census to build it: <code>REFRESH_HOURS=6</code> with a fleet key mounted at
<code>/keys/id_ed25519_jarvis2</code>, or run <code>scripts/refresh_services_index.sh</code> on a host
that can reach the fleet and drop the resulting <code>docker-services.html</code> into this volume.</p>
</main></body></html>
HTML
  echo "[entrypoint] no docker-services.html in $INV — serving a placeholder page"
fi

if [ "$REFRESH_HOURS" != "0" ] && [ -r "$KEY" ]; then
  (
    while true; do
      echo "[entrypoint] census start $(date -Is)"
      SKIP_DEPLOY=1 INV_DIR="$INV" FLEET_KEY="$KEY" /app/scripts/refresh_services_index.sh \
        || echo "[entrypoint] census failed"
      publish
      sleep $(( REFRESH_HOURS * 3600 ))
    done
  ) &
else
  echo "[entrypoint] REFRESH_HOURS=$REFRESH_HOURS key_readable=$([ -r "$KEY" ] && echo yes || echo no) — serving the existing page only"
fi

exec python3 -m http.server "$PORT" --directory "$INV"
