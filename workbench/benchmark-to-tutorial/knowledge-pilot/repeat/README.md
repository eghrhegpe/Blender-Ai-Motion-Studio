# Repeat construction experiment (A)

Isolated **workbench**, extending BAMS `37797c4ee1bbedeb299b2da7587b5f347fd17be4`. No catalogue, course DSL, production renderer or publish changes. The experiment manipulates only copies of original sources. Original Opus 5.6 work: [Autumn Starlit Atelier](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission). Use exact files, vendor and digests pinned by `source-manifest.json`. The evidence archive does not redistribute original assets or vendor dependencies.

## Real results

| original source | original events | observed loop-body entries | new verified checkpoints | final visible triangles |
| --- | ---: | ---: | ---: | ---: |
| starglobe.js | 43 | 1,004 | 347 | 52,372 |
| studio.js | 105 | 422 | 371 | 91,362 |

All original observable events, final states, flushed buffers, warnings and animation callback counts match the previous observer exactly. A separate run with **all instrumentation disabled** returns at the end of the real first iteration; three separate first-event states match their recorded checkpoints exactly. Browser reruns the original instrumented sources from a local-only allowlist and checks exact Node equality before any educational layout is assembled. Browser measures real emitted draw counts. Actual SHA-256 receipts and dimensions: capture visual.json.

| selected source loop | iteration records | visible parts / groups | teaching close-ups | actual assembly triangles |
| --- | ---: | ---: | ---: | ---: |
| rotating rings starglobe L33 | 4 | 4 | 2 | 23,152 |
| foundation rock and posts studio L17 col22 | 36 | 36 | 1 | 13,104 |
| previously untargeted tatami inner loop studio L36 col4 | 32 | 32 | 2 | 1,152 |

Headless Chromium 145.0.7632.6 capture wall times 43.686s and 41.225s (in parallel; software renderer; includes independent browser tracing), compared with ~2.4s each for Node observation. Original Node observer 0.57 / 1.00s. Full checkpoints remain available; lesson only shows five teaching close-ups and three assemblies. HTML under 550 KB. Actual file:// browser checks cover desktop 1280 and phone 390px.

## What the data means

- Source selection, human-readable lesson titles, teaching note and parameter key names are editorial. The actual first iteration, deterministic alternative representative, parameters, meshes, draws and world AABB dimensions come from execution. All iteration entries are retained even if they produce no geometry. Scope is loops lexically in top-level synchronous function bodies; callbacks and other modules are uninstrumented.
- A representative is grouped by observed operation sequence and geometry envelope orientation; this is **not** proof that identical silhouettes, branch semantics or metrically congruent geometry are present. Each family is selected by shared source call site and caller stack. Mat orientation variants are seen without adding a tatami operation to the observer. The table includes all visible additions and marks local world-scene coordinates rather than guessing physical units.
- Replay only uses proven prefix ranges, or already captured direct independent mesh identities. If a delta reaches earlier vertices, disagrees with the prefix, or requires GPU instanced transforms, the teaching view fails rather than implying complete history. Geometry is exact; simplified material and lighting are not original cinematic effects. Signed ring speeds use the original angle formula nπ/48.
- Continue/break fixture preserves branch flow and distinguishes iterations with no geometry. A transient POSITION mutation restored by the loop tail passes the old whole-loop verifier but now produces an explicit rejection. Full mutation playback belongs to the separate experiment, not this prefix path.
- Full hashing at every observed checkpoint is intentionally an evidence-heavy pilot. Large source loops need bounded sampling/streaming signals or independent live-capture rather than silent frame generation across all assets.

## Reproduction

In an isolated copy of the original `workbench/benchmark-to-tutorial/atelier/opus/auto-trace` directory at 37797c4, place this patch alongside the base files, and use `npm ci --ignore-scripts`. Fetch and verify the pinned upstream files listed in `source-manifest.json` under `submission/` including `vendor/three.{module,core}.js` from locked npm Three.js build. Run `python extend_trace.py` to recreate the extension from the base trace scripts. Source bindings are manifest checked. Set `CHROME` to the executable (tested Arachne-distributed headless Chrome). Use a fresh output area to avoid mixing old and new results.

```sh
node --experimental-vm-modules trace.mjs submission src/scene/starglobe.js buildStarGlobe globe-base.json source-manifest.json
node --experimental-vm-modules trace.mjs submission src/scene/studio.js buildStudio studio-base.json source-manifest.json
node --experimental-vm-modules repeat_trace.mjs submission src/scene/starglobe.js buildStarGlobe globe.json source-manifest.json globe-browser
node --experimental-vm-modules repeat_trace.mjs submission src/scene/studio.js buildStudio studio.json source-manifest.json studio-browser
python repeat_plan.py globe.json submission globe-plan.json --choose '33=四重观星环 · 参数变化与构造分支'
python repeat_plan.py studio.json submission studio-plan.json --choose '17:22=础石与短柱 · 二维布置' --choose '36:4=榻榻米 · 交替方向'
python verify_repeat.py
python test_repeat_controls.py
for x in globe studio; do
  python capture_repeat.py --root submission --transformed "$x-browser" --trace "$x.json" --groups "$x-plan.json" --browser "$CHROME" --sha-js node_modules/js-sha256/build/sha256.min.js --renderer render_trace.mjs --out "$x-captures"
done
python make_repeat_lesson.py --out opus-repeat.html globe-plan.json:globe-captures studio-plan.json:studio-captures
python test_repeat_ui.py --browser "$CHROME"
```
