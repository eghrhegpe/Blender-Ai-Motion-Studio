#!/bin/bash
set -euo pipefail
: "${CHROME:?set path to Chromium}"
z="$(pwd)"
for s in globe2 studio2 maple; do
  a="${s%2}"
  time python capture_repeat.py --root submission --transformed "$s-browser" --trace "$s.json" --groups "$a-auto.json" --browser "$CHROME" --sha-js node_modules/js-sha256/build/sha256.min.js --renderer render_trace.mjs --out "$a-auto-captures" >"$a-auto-capture.log" 2>&1 &
  pids+=("$!")
done
for p in "${pids[@]}"; do wait "$p"; done
cat {globe,studio,maple}-auto-capture.log
