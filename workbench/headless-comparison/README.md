# Headless Blender toolchain competition · 2026-12-23

Frozen course: [sink](../../courses/sink/sink.json), master `7e3c305543ef9df0b072aae49a5e59b989414881`. Blender 4.3.2, shared cloud CPU (wall times **not exclusive**, single-run unless noted). Same 560×450×191.2mm target, 14mm lip, Ø90mm open drain, editable 1.2mm Solidify. Reference already existed: this is an execution/observation experiment, **not** an independent AI creative-quality or token-cost benchmark. A also generates 38-step teaching/video/site artifacts; B/C do not. Do not compare their totals as equal-output speedups.

| Lane | Actually executed and measured |
|---|---|
| A, BAMS | Preview 11.897s (native 2.65, geometry 1.71, 40 sample frames 7.43). Full lesson build 126.013s (native 2.17, geometry 1.45, render 119.70, page 2.52); 38 steps, 236 pauses, 3,477 frames, 115.9s. Pack 7.214s, actual audio/silent decode+ZIP pass. |
| B, standalone native bpy/bmesh | Clean startup through save 2.412s; in-process construction, four geometric checkpoints, ray and save 0.033704s. Three 512px Workbench views 4.56s (first 4.145s, then 0.174/0.242s). |
| C, upstream blender-mcp | Pinned MIT upstream `fe5ccc3fd87d7de90e015d40f99c7a8bae5ea9d0`, Rust 1.89.0 release build 50.86s, 141s setup+compile. Original `--job` worker executed B's exact script (2.179s wall, 0.018383s script), independently opened editable .blend. Original functions in one Blender process: 30 calls / 5.693s, scene info 0.7–1.7ms, mesh-check 1.2–5ms. Four-angle 320px Workbench render initial 2.997s, warmed 0.380s; original Rust image sheet 34.4KB/27ms (four source PNGs ~349KB). **AF_UNIX socket denied; CLI help worked but daemon/CLI/MCP transport not tested end-to-end**. No workaround of socket policy. |
| C, Blender Replay | Pinned `7b0474409ebd8c0e6c5f3bbae45391d5f983413e`, 0.4.0, GPL-3.0-or-later, installed in isolated source tree. In 4.3.2 official background smoke test fails at exact edge-endpoint order digest. 11 mixed actions with per-step explicit polling: default bpy.ops records 0 operators/19 events; explicit EXEC_DEFAULT,True records 7 operators/30 events; both 12 checkpoints. 30.6/38KB JSON, 2.99/4.01KB embedded. With checkpoints 11/7 repairs, canonical geometry+transforms+modifier parameters recover (6.50/8.40ms excluding startup); operator-only replay not equivalent. GUI/modal event path not tested. |

A/B/C geometry: common independent world-space oracle passed all six checks; A/B each 572 cage vertices / 520 faces, 1,144 evaluated vertices / 1,144 faces; unique closest vertex mapping, mapped face connectivity all equal, max distance 0.00006664mm. B adds actual steel material; lighting/materials and instructional outputs are not pixel-equivalent. Neither B nor C claims to invent the sink autonomously: B authors the direct native operations using the same course design knowledge, C executes B to isolate execution overhead.

## What actually detects defects?

![Same saved asset with four injected faults, three physical views](../../docs/media/evidence/kitchen-k2/headless-observation-abc.webp)

All five saved files use the actual evaluated mesh. Common oracle uses existing BAMS geometry functions plus explicitly declared external dimensions/height/rear flange ray and cross-object surface intersection. It checked normal intact model and caught all four injected defects in 0.176–0.267s per evaluation (same process, excludes cold Blender startup). These tests are on the finished .blend, not claims that the current chapter checker alone detects everything.

| Defect | Common oracle | Upstream generic mesh-check | Blind visual review |
|---|---|---|---|
| 3.6mm shell | size/center mismatch | no specific diagnosis | not identified |
| +10mm elevation | center/rear height | no specific diagnosis | suspected shift, no exact measurement |
| underside small box crosses shell | 11 exact intersecting cross-object triangle pairs | no specific diagnosis | small extra mark underside; cause uncertain |
| back flange missing (30 cage faces removed) | size/center/rear witness; closed topology still passes | no specific diagnosis | high confidence missing rear |

Blind reviewer had only reference and randomized unlabeled three-view sheet, took ~9s including image reading/reasoning, not a measured general VLM benchmark. No general defect-detection accuracy claim. Four-view contact sheet provides good low-bandwidth visual feedback; generic mesh-check provides useful raw counts, not domain acceptance. Upstream mesh-check emitted the same no-material warning about the formal reference and mutants; this is not identification of injected defects.

![Actual original upstream Rust contact sheet](../../docs/media/evidence/kitchen-k2/headless-mcp-contact.jpg)

Replay conversion: verified first four recorded operator contexts/inputs, translated `PLANE`, `S X 0.280`, `S Y 0.225`, `G Z 0.900` into existing BAMS JSON, exported and reopened: coordinates, edges, faces, location, scale match exactly. Fifth `OBJECT_OT_transform_apply` has empty recorded properties; cannot infer location=False/rotation=False/scale=True from that record. Do not invent or silently repair the operation/teaching intent from geometry. Record intent at the known invocation boundary; checkpoint as verification/recovery, not teaching substitute.

## Reproduce

All files here are independent experiment scripts; nothing is imported in production. Dependencies are external separate checkouts, **not vendored**. Use fresh output directories and an isolated Blender environment. Absolute paths below are examples, not required.

```bash
w="$PWD/workbench/headless-comparison"
out=$(mktemp -d)
# A: formal asset and full playback (unmodified course engine)
python studio.py preview sink
python studio.py build sink
python studio.py pack sink --version V01 --dest "$out/releases"
# B: native operations and zero-default-object startup
BAMS_OUTPUT="$out/native" blender -b --factory-startup -t 2 --python-exit-code 1 \
  --python-expr 'import bpy; bpy.ops.wm.read_factory_settings(use_empty=True)' -P "$w/sink_native.py"
blender -b -t 2 --python-exit-code 1 -P "$w/compare_native.py" -- \
  "$out/releases/sink-V01/model.blend" "$out/native/model.blend" "$out/compare.json"
blender -b -t 2 --python-exit-code 1 -P "$w/make_faults.py" -- \
  "$PWD/build/sink/preview/output/sink/model.blend" "$out/faults"
blender -b -t 2 --python-exit-code 1 -P "$w/probe_geometry.py" -- "$out/geometry.json" "$out/faults/"*.blend
blender -b -t 2 --python-exit-code 1 -P "$w/observe_workbench.py" -- "$out/views" "$out/faults/"*.blend

# Separate upstream checkouts; review manifests/license and pin before executing external code.
git clone https://github.com/sabetAI/blender-replay "$out/replay-src"
git -C "$out/replay-src" checkout 7b0474409ebd8c0e6c5f3bbae45391d5f983413e
# Expected known local failure on Blender 4.3.2, do not conceal it:
blender -b --factory-startup -t 1 --python-exit-code 1 -P "$out/replay-src/scripts/test_blender.py"
for mode in default undo; do
  blender -b --factory-startup -t 1 --python-exit-code 1 -P "$w/probe_replay.py" -- "$out/replay-src" "$out/recordings" record "$mode"
  for checkpoints in no yes; do
    blender -b --factory-startup -t 1 --python-exit-code 1 -P "$w/probe_replay.py" -- "$out/replay-src" "$out/recordings" play "$mode" "$checkpoints"
  done
done

git clone https://github.com/pilshchikov/blender-mcp "$out/mcp-src"
git -C "$out/mcp-src" checkout fe5ccc3fd87d7de90e015d40f99c7a8bae5ea9d0
# Requires Rust >=1.89.0. Build in isolated workspace; no daemon needed to test help.
(cd "$out/mcp-src" && cargo build --locked --release && target/release/blender-cli help render-views)
# Official job mode executes the same script in a fresh process without a daemon.
python - "$out" "$w" <<'PYJOB'
import json, pathlib, sys
o,w=map(pathlib.Path,sys.argv[1:]); d=o/'job';d.mkdir()
source=w/'sink_native.py';dest=o/'worker-native'
code=f"bpy.ops.wm.read_homefile(use_empty=True,use_factory_startup=True)\nexec(compile(open({str(source)!r}).read(),{str(source)!r},'exec'),{{'BAMS_OUTPUT':{str(dest)!r},'__name__':'__main__'}})\nresult={{'output':{str(dest/'model.blend')!r}}}"
(d/'spec.json').write_text(json.dumps({'code':code}))
PYJOB
blender -b --factory-startup -t 2 --python "$out/mcp-src/python/worker.py" -- --job "$out/job"
# Direct in-process function probe (not transport); no changes to external repository.
blender -b --factory-startup -t 2 --python-exit-code 1 -P "$w/observe_worker.py" -- \
  "$out/mcp-src" "$out/faults" "$out/observed" "$out/worker-native/model.blend"
```

The results JSON is a frozen receipt of measured original runs. Reproducible timings depend on host/workload. No production-chain dependency, format or renderer change. Recommendation: use stock headless bpy and existing course semantics; consider upstream CLI for observation and session workflow when a supported environment permits daemon transport. Do not replace native export or pedagogical JSON based on this study. No evidence of recorder+MCP direct interaction or general visual/AI ability yet.
