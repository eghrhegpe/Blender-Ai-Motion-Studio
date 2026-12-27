# After school · student study corner

A small, character-free Japanese student room corner built around the existing BAMS randoseru and glasses assets. The bag hangs from a wall peg; the glasses sit on the books beside an open case and notebook.

The scene includes the editable room corner, window, desk, chair, lamp, books, notebook, pencils, mug, the animated NAGI tin, and the appended eyewear and randoseru collections. It is intended as a proportion and staging study, not a finished character environment.

Open `student-study-corner.blend` in Blender. Use frames 1, 25, and 41 for closed, 65° and 105° poses. The tin root converts millimetres to metres. Review the [full composition](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/study-corner-after-school-corner.png) and [desk detail](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/study-corner-after-school-detail.png). These previews live in the Release; the editable room remains in Git because other scripts consume it directly.

The mug, pencil holder and glasses case have hollow interiors. The appended bag includes the removable ruler. The eyewear retains both hinge pivots.

Rebuild from the repository root:

```sh
blender -b --factory-startup --python workbench/student-study-corner/build_scene.py
```

## Evening study

Play through frame 262. The spectacles fold from 91 to 141, then the window and room lights fade to evening as the drawer slides out 295 mm. It holds from 165 to 190 and returns by 214. For the night composition select `Camera · lamplight` at frame 165, or see [the night render](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/study-corner-after-school-night.png). Switch back to the whole-corner camera at frame 41 for the daytime preview.

The tray, felt liner, dividers and brass pull share the animated slide parent. The drawer has a local Y limit. The lamp has three local Z hinges under a fixed axle frame. From 214 to 238 the base, elbow and head rotate by +12°, +6° and −14°, then return by 262. Set the local Z keys on `Lamp · hinge base`, `elbow` and `head` within ±15°, ±20° and ±30°. The practical light follows the head. Springs are rigid details on each link. See [reach pose](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/study-corner-lamp-reach.png) or run `blender -b student-study-corner.blend --python-exit-code 1 -P check_lamp.py` here to check the saved rig.

For the checked-in previews, run `mogrify -selective-blur 3x1.4+21% renders/after-school-*.png renders/lamp-reach.png` once in this folder after rendering (ImageMagick).
