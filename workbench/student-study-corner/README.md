# After school · student study corner

A small, character-free Japanese student room corner built around the existing BAMS randoseru and glasses assets. The bag hangs from a wall peg; the glasses sit on the books beside an open case and notebook.

The scene includes the editable room corner, window, desk, chair, lamp, books, notebook, pencils, mug, the animated NAGI tin, and the appended eyewear and randoseru collections. It is intended as a proportion and staging study, not a finished character environment.

Open `student-study-corner.blend` in Blender. Use frames 1, 25, and 41 for closed, 65° and 105° poses. The tin root converts millimetres to metres. Review `renders/after-school-corner.png` for the full composition and `renders/after-school-detail.png` for the props on the desk.

The mug, pencil holder and glasses case have hollow interiors. The appended bag includes the removable ruler. The eyewear retains both hinge pivots.

Rebuild from the repository root:

```sh
blender -b --factory-startup --python workbench/student-study-corner/build_scene.py
```

## Evening study

Play through frame 214. The spectacles fold from 91 to 141, then the window and room lights fade to evening as the drawer slides out 295 mm. It holds from 165 to 190 and returns by 214. For the night composition select `Camera · lamplight` at frame 165, or see [the night render](renders/after-school-night.png). Switch back to the whole-corner camera at frame 41 for the daytime preview.

The tray, felt liner, dividers and brass pull share the animated slide parent. The bentwood chair and spring-arm lamp are static assemblies. The lamp's practical light is separate from the shade. Move both if repositioning the head.

For the checked-in previews, run `mogrify -selective-blur 3x1.4+21% renders/after-school-*.png` once in this folder after rendering (ImageMagick).
