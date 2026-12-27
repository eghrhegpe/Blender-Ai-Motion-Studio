# Director capture hold experiment — N19 bookcase

Read-only planning experiment. It does not alter the production renderer, camera
plan, timing or existing proof contract. A proposed held frame must reference a
real capture of the same source state. It may change the effective camera from
the original slow orbit, never claim an unperformed observation. Reject special
shots, changes in optics, target, elevation or distance and preserve boundaries.
No publication eligibility.

Real reference: [N19 chapter proof run 52054293069](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/actions/runs/52054293069),
artifact 17956151718 SHA256 `3fbb093850d3cbeac30f03b04fed4f21e68d9359a198b6794c7c249b63bd480e`,
camera-plan SHA256 `ab2c75d9eaf2cd9cf10c2758fc32950194ba78d93cd59400b9f420740529f0fe`.

- 290 states / 4696 encoded frames preserved, 2348→1943 planned real captures.
- 405 proposed held frames (-17.25%); sum of their old nativeMs 493.949s
  (15.23% of old measured 3242.87s rendering). This is an estimate, not a
  measured new render.
- Old decoded-pixel approximation at 640×360: 405 original/held pairs, full
  RGB MAE median 0.188, p95 0.365, max 0.836; middle 80% ROI max 1.010.
  Maximum planned camera difference 0.02168°. This does not certify a different
  actual renderer, native captures or changed visibility.

```sh
python scripts/arachne_capture_hold.py director-camera-plan.json hold.json
python scripts/arachne_capture_hold.py director-camera-plan.json hold.json --verify-existing
python workbench/director-capture-hold/test_arachne_capture_hold.py
```

Before production: run a small actual native A/B render and independently
verify per-capture versus held frame lineage. Do not weaken the existing
per-camera readback verifier or publish this sidecar as actual replay proof.

## Bounded actual native A/B (proof-only)

The existing native renderer has an explicit `--hold-ab-probe <schedule>`
mode. It refuses normal production/detail/anchor/intro flags. The complete
original V2 chapter and independently regenerated hold sidecar are required.
The experiment chooses one significant eligible focus key group, one repeated
growth group when available, and two protected boundary control frames. It
opens the same original archive and really captures A's original cameras,
then independently captures B's camera keys. B held rows are references to
B's own earlier PNGs, not extra native captures. One warm-up per pass is
explicitly recorded separately. The short-subset timing is not full-film
speedup; execution order can benefit B from warm renderer caches.

Use the existing proof-only GitHub workflow:
`scene=n19-all-chapters`, `chapter_start=255`,
`hold_ab_probe=true`, `render_all=false`. This schedules exactly one
bounded A/B job, no movie, combine or publication. It retains the original
plan, hold sidecar, actual raw RGBA PNGs, native report and independent report.
No new native capture is claimed for a hold.

Local independent recheck of that bundle requires the same verified input
directory and unchanged source archive:

```sh
python workbench/director-capture-hold/arachne_capture_hold_ab.py verify \
  camera-plan.json hold-ab-schedule.json INPUT scene.arcd BUNDLE
python workbench/director-capture-hold/test_arachne_capture_hold_ab.py
```

The verifier recomputes plan/schedule/selection, checks exact official runtime
tuple, complete original prefix names and GLB triangle counts, real camera
readbacks, native PNG bytes, and pixel-based quality budgets for same-camera
repeatability versus held-camera approximation. The fixture tests exercise
forged camera, state, hash, reference, runtime, and rehashed-wrong-image
controls; they do not certify a native render. Genuine cloud A/B results
remain to be measured.

## Encoded chapter proof (same native renderer)

The schedule now lives in `scripts/arachne_capture_hold.py`; the old command
is a compatibility entry point. Dispatch `arachne-directed-preview.yml` with
one exact opaque V2 chapter and `capture_hold=true`. It uses the same
`compositeNative` path on **every** logical frame (including progress, native
dimensions, labels, and detail), but only the key frames perform native
capture. Raw held RGBA and its spatial measurements are copied from a prior
actual capture of the same state; original planned camera is unchanged,
`effectiveCamera` identifies the real key camera and held `actualCamera` is
null. The original duration, teaching sequence and protected special views
are unchanged. Independent verification recomputes the schedule, checks raw
key hashes, effective camera, true capture counts, dimensions and composited
opaque model pixels, then checks the decoded MP4 against every composed frame.

This is still an isolated proof, not a Release shard or production publish
path. Normal full previews and publishing remain unchanged until a complete
actual chapter demonstrates acceptable visuals. No additional course DSL.

## Local Windows verification, 2026-12-27

The [N19 measurements and reproduction settings](../../docs/PERFORMANCE-LOG.md#2026-12-27--arachne-预览计划与-n19-书柜原生实测)
cover a fresh render of steps 255–544. The independent verifier checked all 405
held frames, 1943 camera readbacks and the 4696-frame MP4. A separate native
10-frame A/B probe passed its pixel budgets. These local results leave 11
representative steps without reliable target anchors. Inspect their visibility
before any decision to use this capture schedule for public lessons.

## Dense chapter HUD fit (proof-only)

When the first actual 720p native proof capture has ≥95% nonzero alpha in the
measured popup canvas, a single chapter-wide 1024×576 complete-image fit
reserves a separate right teaching rail (196px wrapped V8 card, 15px glyphs).
The original camera/geometry/hold lineage and 24fps timeline are unchanged.
Existing detail transitions ease from and back to that same base, rather than
a full-screen jump. Representative steps show the original dimensions and
source object name; repeated growth does not repeat the same card. Raw key
images and display fits remain separate, with independent affine, alpha,
composite and dimension checks. Visibility-close and non-hold release paths
keep their existing policy until validated separately.

## Exact work reuse and timing

The static header is rasterized once per render only after checking the exact
current pinned header prefix. Each later logical output verifies that prefix
and dimension before reusing the mask. Byte-identical background SVGs and
unchanged fitted native key alpha occupancy reuse their exact buffers. The
logical frame still gets its current HUD, clock, geometry and independent
video comparison. The dense raw proof now aliases the canonical native-hold
PNG when it is already present (a raw key is one real file, not two copies).
The verifier validates the alias against actual captureRef and digest; it
accepts the previous proof storage schema too. All actual fitted PNGs and
per-logical-frame comparisons remain required during verification.

Reports include host timing (raster/cache hits, writes, bytes) and native
phase timing (camera, prefix/readback, synchronous capture, ray/alpha,
auxiliary capture, host wait and observed interactive frame counts).
Auxiliary captures are included in the detail branch; host wait includes
IPC and the host callback. Do not sum nested buckets or infer causality
from wall time across unrelated cloud runners.

Local microbenchmark: `node workbench/director-capture-hold/benchmark-hud-cache.mjs <dense-proof-dir> <pinned-lesson-visuals.mjs>`. It alternates uncached/cached/cached/uncached across the same retained fitted key and held rows, checks output PNG, mask and header hashes, and measures exact header/background/occupancy reuse. Its isolated background is grid-free; it does not benchmark native capture or the complete semantic HUD. On the N19 118-row sample at 8050bf9, local runs were 13.63/11.83s uncached versus 6.50/6.16s cached, with identical output hashes in all four passes. The actual proof ZIP contained 59 duplicate native PNGs (25,358,957 uncompressed bytes). These are bounded observations, not a whole-film speed guarantee.

## Native capture cost diagnostic (opt-in, proof only)

Use the directed preview workflow for a single opaque chapter with
`hold_ab_probe=true` and `capture_cost_probe=true`; no full film or release.
The additional probe selects 6 representative and 4 growth original wide
cameras evenly across the verified plan (N19 545–583: 545, 550, 552, 557,
561, 568, 569, 574, 577, 583). It does not replace or sample the independent
close-view camera. Existing hold A/B is still independently verified.

Each selected camera executes A (original PNG), B (fence then original PNG),
C (fence, twice read native RGBA, original PNG, separately encode fixed CPU
RGBA in a 2D canvas), and A2 (original PNG) in the same native viewport and
runner. The exact instance serialization method is temporarily wrapped and
restored; pinned upstream runtime files and normal production path are not
modified. CDP SystemInfo and actual viewport WebGL renderer identification
are recorded. Independent verification rechecks native camera, prefix,
triangles, all PNG and RGBA bytes, repeated GPU reads and raw/color/alpha
comparability. It explicitly reports when raw and PNG decode are unequal.
Pre-serialization time includes preparation, draw submission and camera
notification; a diagnostic fence may shift completion time, and PNG data URL
includes conversion/readback/base64. Separate 2D encoding is a control, not
a claim of identical WebGL encoder internals. Never subtract timings as a
causal GPU/PNG split when pixel or execution paths differ.

### First actual Windows run (2026-12-27)

Run [52103480495](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/actions/runs/52103480495)
retained all 40 native diagnostic captures and raw-data receipts. Its job
failed the independent **hold motion** quality gate at frame 245: strong
RGB-change fraction 0.01000868 exceeded 0.01 (8 pixels over budget). The
gate is unchanged. The capture-cost verifier was then run independently
on the exact retained ZIP and derived input, fixing its GLB bytes/path
mismatch. All A/B/C/A2 original PNGs matched byte-for-byte at each of 10
sample cameras; each repeated raw readback matched exactly. Raw and PNG
decode were not byte-equivalent: 50 pixels across 9,216,000 pixels differed,
all with partial alpha and no alpha-channel changes. The native context
has premultiplied alpha, consistent with the differences. The 2D encoder
control is not a substitute for the native PNG.

Actual backend: ANGLE Vulkan SwiftShader (software); CDP Microsoft Basic
Render Driver; GPU timer query unavailable. Median ms: A wall 1735.05,
preSerialize 2.10, original dataURL 1732.90; B finish 0.0, dataURL 1715.10;
C first read 1694.05, repeated read 2.90, native dataURL after read 20.50,
2D encode 15.20; A2 wall 1708.95. This isolates the first read/materialization
boundary on that software renderer, not pure GPU, readback or PNG compute
causality. No formal render changed and no full rerender needed. Compare
hardware/software backends with the exact same camera/scene/output before
considering a capture rewrite; preserve native alpha-aware PNG semantics.

### Same-runner resolution scaling control

Select the single opaque chapter with `hold_ab_probe=true`,
`capture_cost_probe=true`, `capture_scale_probe=true`. This mode does not
execute or override the separate held-motion gate. Four original wide
cameras (two representative, two growth) are sampled at actual 1280×720,
960×540 and 640×360 in alternating order. Native material preparation stays
at 720p; only the live viewport host width/height changes. Each size has a
native warmup, then A/B/C/A2 four measurements, with no asynchronous host
writes until the original 720p viewport is restored. Independent checks
validate both actual camera/projection/clipping, visible prefix and PNG/readback
extents. Same-size native PNG parity is required; cross-size pixels are not
assumed equivalent. The report gives per-size times and paired first-read and
capture ratios relative to 720p. This is a diagnosis, not authorization to
reduce production resolution or replace the native renderer.
