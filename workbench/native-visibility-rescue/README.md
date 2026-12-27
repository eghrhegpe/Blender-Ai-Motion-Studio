# Independent native visibility rescue — offline candidate diagnostic

Uses the existing finite close-camera stencil and original GLB triangle raycast
to find an independent detail camera ONLY after an actual representative wide
frame reports no native anchor. Never modifies the original chapter plan,
visible prefix, geometry or material. The candidate does not establish native
first-hit or actual shown detail; a successful real capture and independent
camera/raster/geometry verification are still needed.

Source: [N19 actual anchor probe](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/actions/runs/52065622663),
artifact 17957709779 SHA256 `11d35d839ff7356d4ae96a4a77ccce7e11ca1c18c1fea476f3c1ddcb37f08183`.
The 24 original cameras each have an actual capture; 13 recovered, 11 still
missing. The original search found candidates for ten of those steps. The
current offline search also finds a candidate for 485 (four safe grid hits).
None of these candidate poses count as proof. Do not hide occluders,
modify geometry, use a fabricated locating line, or silently switch the
original wide camera.

```sh
# Use original derived input; camera-plan.json must be the unchanged exact
# chapter 255–544 file from its verified chapter-plans directory.
python workbench/native-visibility-rescue/rescue_camera.py derived/n19 anchor-probe/ candidates.json
python workbench/native-visibility-rescue/test_rescue.py
```

## 2026-12-27: the missing 11 are covered by a registered chapter view

All eleven fixes use the same registered `n19-side-bookcase-v1` chapter
view. It cuts once at step 421 to
`eye=[1.55,2.5,1.75]`, `target=[-2.5,1.36,0.2]`, and the side-cabinet segment
raycasts the display pixel center instead of a part vertex. A full native
re-render of 255–544 (2348 captures) leaves `missingRepresentativeSteps` empty
and passes 75 independent ray queries, including 485/539/541.

This does not retire the offline tool: it still answers "which cameras could
see the part" before anything is re-rendered, and it stays proof-ineligible.
The verified result, the 11 landing points and the reproduction commands are in
[docs/N19-BOOKCASE-CAMERA-RESCUE.md](../../docs/N19-BOOKCASE-CAMERA-RESCUE.md).

### Independent checks against local native probes

Run `python workbench/native-visibility-rescue/test_check_anchors.py` for the
synthetic checks. Set `N19_ANCHOR_NATIVE_ROOT` to a directory containing
the following **sibling directories** to also exercise real captures.

- `original-input/` and `side-input/` each contain the same verified
  `steps.json`, `model.glb` and `proof.json`, with their respective
  255–544 `camera-plan.json` (original high view or registered chapter view).
- `original/` and `side-0/` contain the complete native probe outputs for
  steps 422, 425, 438, 458, 466, 475, 485, 493, 539, 541 and 543.
- To cover the other 64 representative steps, set `N19_AUDIT_SIDE_64=1`
  and supply `side-1/` and `side-2/` with 32 additional probes each.

The original probes should have 11 missing markers. The side probes must
hit their own parts. Reprojecting the side coordinates through the old
camera must fail the first-hit check for all 11 parts.
