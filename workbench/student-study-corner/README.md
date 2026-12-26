# After school · student study corner

A small, character-free Japanese student room corner built around the existing BAMS randoseru and glasses assets. The bag hangs from a wall peg; the glasses sit on the books beside an open case and notebook.

The scene includes the editable room corner, window, desk, chair, lamp, books, notebook, pencils, mug, the animated NAGI tin, and the appended eyewear and randoseru collections. It is intended as a proportion and staging study, not a finished character environment.

Open `student-study-corner.blend` in Blender. Use frames 1, 25, and 41 for closed, 65° and 105° poses. The tin root converts millimetres to metres. Review `renders/after-school-corner.png` for the full composition and `renders/after-school-detail.png` for the props on the desk.

The mug, pencil holder and glasses case have hollow interiors. The appended bag includes the removable ruler. The eyewear retains both hinge pivots. Extend the playback end to 141 to see the temples fold after the tin sequence.

Rebuild from the repository root:

```sh
blender -b --factory-startup --python workbench/student-study-corner/build_scene.py
```
