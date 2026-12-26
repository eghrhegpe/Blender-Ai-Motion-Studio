# Randoseru · product study 01

A first-pass editable Japanese schoolbag concept, built in Blender 4.3.2 as a production artifact rather than a formal course.

## Deliverables

- `randoseru-study.blend` — three Scenes: closed product views, open cavity, and static fit against a neutral mannequin proxy.
- `build_randoseru.py` — reproducible native Blender asset builder.
- `renders/` — three-quarter front, side, padded back, open cavity, proxy fit and slip-pocket images.

The main shell is modeled at 260 × 200 × 340 mm with a 4 mm wall. It has a real open mouth and interior floor, separate lining/divider, side pockets, a connected L-shaped flap, independent lock parts, piping, handle, support pads, and strap pieces.

Topology follow-up: the exterior underside and cavity floor are now separate caps with a 4 mm floor slab; the previous annulus that gave the inner-bottom loop three incident faces was removed. Blender 4.3.2 adjacency inspection reports 0 boundary edges, 0 wire edges, 0 edges with more than two incident faces, and a maximum of two incident faces per edge. The shell bounds measure 260 × 200 × 340 mm.

## Production notes

This workspace did not contain the project's original character `.blend`, so the fit image uses a neutral 1.60 m mannequin proxy. The backpack is positioned at 1:1 size against it; the image is a proportion check, not a character integration result.

Reusable knowledge applied: rounded-rectangle ring lofting, matched perimeter loops, Solidify thickness, beveled edges, curve-beveled handle/piping, and separate object groups for product states. No existing course asset was directly suitable, and no course, DSL, engine module, or formal test suite was added.

Elapsed wall time from the first repository sync to the first complete render set: about 21 minutes. The largest iteration cost was correcting factory-scene occlusion and flap state transforms; rendering five 920 × 920 images took about two minutes. Modeling and lighting occupied the remaining time. This was below the suggested 60–90 minute soft budget.

## Rebuild

```sh
blender -b --factory-startup --python-exit-code 1 --python workbench/randoseru/build_randoseru.py
```

## Finish revision

The curved flap now carries a rolled edge, double saddle stitching and brass twist catch. Opening the flap moves those parts together. Leather grain uses a procedural bump map. Shoulder straps belong to the proxy scene. The six 720 px Cycles previews received a light edge-preserving noise reduction pass after rendering (ImageMagick, run here):

```sh
mogrify -selective-blur 2x1+15% renders/*.png
```

## Side storage

Both slip pockets have separate outer and inner floor caps and a bound open lip. The 16 × 122 × 125 mm pocket body encloses a nominal 12 × 118 × 123 mm cavity before rolled trim, with a 2 mm wall and base. A brass ring sits above the centre of the opening, so insert narrow items off-centre. The right pocket holds an independent 3 × 23 × 160 mm ruler with a 150 mm scale. Select `Removable ruler · 150 mm scale` and translate +Z by 0.13 m to lift it out. The accessory is part of the shared product collection in all views.
