#!/bin/bash
set -euo pipefail
export NODE_NO_WARNINGS=1
node --experimental-vm-modules auto_trace.mjs stripped/submission src/scene/starglobe.js buildStarGlobe ablation-output/globe.json stripped/source-manifest.json >ablation-output/globe.log 2>&1 &
a=$!
node --experimental-vm-modules auto_trace.mjs stripped/submission src/scene/studio.js buildStudio ablation-output/studio.json stripped/source-manifest.json >ablation-output/studio.log 2>&1 &
b=$!
node --experimental-vm-modules auto_trace.mjs stripped/submission src/scene/trees.js maple ablation-output/maple.json stripped/source-manifest.json ablation-output/maple-browser maple-options.json >ablation-output/maple.log 2>&1 &
c=$!
wait "$a"; wait "$b"; wait "$c"
for s in globe studio maple; do python auto_plan.py "ablation-output/$s.json" stripped/submission "ablation-output/$s-auto.json"; done
