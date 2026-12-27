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
missing. The same verified original GLB prefix yields alternate candidate
cameras for 422/425/438/458/466/475/493/539/541/543, no candidate for 485.
Candidates remain offline and proof-ineligible. Do not hide occluders,
modify geometry, use a fabricated locating line, or silently switch the
original wide camera.

```sh
# Use original derived input; camera-plan.json must be the unchanged exact
# chapter 255–544 file from its verified chapter-plans directory.
python workbench/native-visibility-rescue/rescue_camera.py derived/n19 anchor-probe/ candidates.json
python workbench/native-visibility-rescue/test_rescue.py
```

## 2026-12-27: the missing 11 are covered by a registered chapter view

The offline candidates above never settled 485 (it has none). The registered
`n19-side-bookcase-v1` chapter view does: it cuts once at step 421 to
`eye=[1.55,2.5,1.75]`, `target=[-2.5,1.36,0.2]`, and the side-cabinet segment
raycasts the display pixel center instead of a part vertex. A full native
re-render of 255–544 (2348 captures) leaves `missingRepresentativeSteps` empty
and passes 75 independent ray queries, including 485/539/541.

This does not retire the offline tool: it still answers "which cameras could
see the part" before anything is re-rendered, and it stays proof-ineligible.
The verified result, the 11 landing points and the reproduction commands are in
[docs/N19-BOOKCASE-CAMERA-RESCUE.md](../../docs/N19-BOOKCASE-CAMERA-RESCUE.md).
