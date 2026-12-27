# Same-runner resolution scaling probe — N19 chapter 545–583

Measured by [run 52106388431](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/actions/runs/52106388431) on
`e52cd106b11597d074299a14368cb4a129d439fa` (workflow `arachne-directed-preview.yml`,
`scene=n19-all-chapters`, `chapter_start=545`, `hold_ab_probe=true`,
`capture_cost_probe=true`, `capture_scale_probe=true`, `render_all=false`).
This is diagnostic evidence only: `publicReleaseEligible=false`, `nativeProof=false`,
no movie, no hold, no publication. Nothing here authorizes lowering the production
resolution or changing the native renderer.

## What the run is

- `plan` job passed in 70s (12:10:03–12:11:13 UTC).
- `render` job passed; the native probe step ran 12:28:05–12:29:36 UTC, the whole job
  12:26:43–12:29:45 UTC (GitHub runner clock, not local time).
- Four original wide cameras from the verified chapter plan, rows `[0, 90, 255, 358]`
  = source steps `545, 552, 574, 583` (two representative, two growth), each measured
  at the three real extents 1280×720, 960×540, 640×360 in the fixed alternating
  `scaleOrders` `(720,540,360)`, `(540,360,720)`, `(360,720,540)`, `(720,360,540)`.
- Per size: one native warm-up, then A (original PNG), B (fence then original PNG),
  C (fence, twice read native RGBA, original PNG, separate 2D-canvas encode), A2
  (original PNG). 12 cells, 48 measured rows, 60 PNGs and 12 raw RGBA receipts.
  4 rendered steps, `frameCount=48`. The artifact's own independent report is
  `native-capture-scale-diagnostic-v1` with `status=passed`, 48 capture rows and 12
  cells; it carries no hold disposition, so `expectedHeld` is not reported.
- `devicePixelRatio=1`; native material preparation stayed at 1280×720 and only the
  live viewport host extent changed. Projection and clip planes are identical across
  the three sizes of each camera, drawing buffer equals the reported extent.

## Backend (as recorded, not inferred)

- WebGL 2.0 (OpenGL ES 3.0 Chromium), ANGLE Vulkan 1.3.0 SwiftShader Device (Subzero),
  SwiftShader driver 5.0.0, `premultipliedAlpha=true`, `timerQuerySupported=false`.
- CDP SystemInfo: Microsoft Basic Render Driver, `displayType=ANGLE_SWIFTSHADER`,
  `webgl=unavailable_software`, `gpu_compositing=disabled_software`.
- Windows 2022 hosted runner, software rasterizer. No hardware GPU backend has been
  measured for this probe, so the ratios below describe this software path only.

## Timing per size (ms, median of the 4 cameras)

| Extent | A wall | C first read | C repeat read | C native PNG after read | C 2D encode | Warm-up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1280×720 | 1705.05 | 1655.55 | 2.75 | 19.90 | 14.95 | 1739.25 |
| 960×540 | 1138.85 | 1118.55 | 1.80 | 12.60 | 10.65 | 1143.00 |
| 640×360 | 694.45 | 684.05 | 0.75 | 5.95 | 4.95 | 699.60 |

B `finishMs` is 0.0–0.1 for every row and `rowLength=0`, so the diagnostic fence
itself is not where the time goes. Almost all of A/B/C wall time sits in the first
read/materialization boundary; the repeat read is under 3 ms at every size. These are
phase observations on one software renderer, not a causal GPU/readback/PNG split.

## Ratio to 1280×720 (paired, per camera)

| Extent | Pixel ratio | Median first-read ratio | Median capture ratio | Range first read | Range capture |
| --- | ---: | ---: | ---: | --- | --- |
| 960×540 | 0.5625 | 0.6713 | 0.6773 | 0.6634–0.7086 | 0.6483–0.6969 |
| 640×360 | 0.2500 | 0.4064 | 0.4074 | 0.3965–0.4365 | 0.3974–0.4170 |

Per-camera A wall: step 545 1591.7/1109.3/663.7, 552 1696.7/1099.9/692.4,
574 1713.4/1168.4/696.9, 583 1752.5/1178.9/696.5 (720/540/360).
Cost falls with extent but is not proportional to pixels: 540p keeps about 68% of the
720p capture cost for 56% of the pixels, 360p about 41% for 25% of the pixels.

## Same-size PNG consistency

- Within each camera and size, A/B/C/A2 native PNGs are byte-identical
  (`nativePngByteParity=true`, one SHA-256 per cell). 12/12 cells agree.
- Cross-size pixels are not expected or claimed equal; only same-size parity is checked.
- Raw native RGBA is not byte-equal to the native PNG at partial-alpha edge pixels:
  720p changed 6/7/5/2 px, 540p 3/4/3/2 px, 360p 2/2/2/2 px, all partial alpha, zero
  alpha-channel and zero opaque changes, max per-channel error 32–98. The separate
  2D-canvas control differs from native PNG by the same pixel counts. Consistent with
  premultiplied-alpha rounding, it is why `pixelComparability=false` and the native
  PNG stays the only accepted image.

## Independent recheck

The run's own `capture-scale-independent.json` was reproduced locally from the
retained artifact with the same verifier and matched exactly:

```sh
python workbench/director-capture-hold/capture_cost.py camera-plan.json INPUT BUNDLE --scale --archive scene.arcd
```

`status=passed`, 48 rows, `nativePngParity=true`, source archive SHA-256
`5b82579795a4b289dab7ae426d15628b149bfa9800976cf21f36b2fc0218066c`,
camera-plan SHA-256 `5688bd4a1b787bbc8d743a2a83f7da1f916ad8031fda114c0e00170a68482050`,
V8 blob `590ad52aaef95db5e66cc5150ce9d190803174a6`.
Local recheck used Python 3.14.5 against the artifact inputs; the run itself used
Python 3.12. No source, plan, camera or resolution in the repository was changed.

## Scope and limits

- One chapter (N19 545–583), four cameras, one software renderer, one run. No repeat
  run was made because no cell was anomalous and the artifact independently rechecked.
- 10-camera full `capture_cost` probe and hold motion gate are separate measurements.
- Full-film speedup is not implied by these four-camera ratios, and the held-frame
  quality gate remains unchanged.
