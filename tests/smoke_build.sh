#!/bin/bash
# Smoke test: build the page from the fixture census and assert the expected output.
set -euo pipefail
cd "$(dirname "$0")/.."
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
cp tests/fixture/*.json "$TMP/"
INV_DIR="$TMP" python3 scripts/build_services_page.py
test -s "$TMP/docker-services.html"
grep -q 'class="card"' "$TMP/docker-services.html"
grep -q 'demo-web' "$TMP/docker-services.html"
grep -q 'assets/logo.png' "$TMP/docker-services.html"
grep -q 'assets/favicon.ico' "$TMP/docker-services.html"
grep -q 'class="host"' "$TMP/docker-services.html"
echo "smoke build OK ($(wc -c < "$TMP/docker-services.html") bytes)"
