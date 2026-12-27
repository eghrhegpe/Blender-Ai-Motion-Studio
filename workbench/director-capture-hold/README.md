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
python workbench/director-capture-hold/arachne_capture_hold.py director-camera-plan.json hold.json
python workbench/director-capture-hold/arachne_capture_hold.py director-camera-plan.json hold.json --verify-existing
python workbench/director-capture-hold/test_arachne_capture_hold.py
```

Before production: run a small actual native A/B render and independently
verify per-capture versus held frame lineage. Do not weaken the existing
per-camera readback verifier or publish this sidecar as actual replay proof.
