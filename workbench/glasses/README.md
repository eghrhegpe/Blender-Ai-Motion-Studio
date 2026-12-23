# Glasses asset study

Editable panto style glasses asset built in Blender 4.3.2. The frame, lens inserts, bridge, nose pads, hinges, temple arms, and tips are separate Blender objects in `glasses-study.blend`.

Design scale: 122 mm front width, 52 × 41 mm lenses, and an 18 mm bridge. A neutral head proxy is included for proportion review because the workspace has no character head asset to fit against. This is a visual proxy, not a character fit approval.

Open `glasses-study.blend` in Blender. Render checks are in `renders/` (three-quarter fit, front elevation, and side profile).

To rebuild the asset and renders:

```sh
blender -b --factory-startup --python workbench/glasses/build_glasses.py
```

This was a production experiment, not a formal modeling course.
