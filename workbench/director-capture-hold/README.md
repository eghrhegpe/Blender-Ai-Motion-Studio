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
