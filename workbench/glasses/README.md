# Lagoon · panto eyewear

Open glasses-study.blend in Blender 4.3.2. Append only the **01 · Eyewear · editable parts** collection for scene use. In metres, the frame centre is (0, -0.112, 1.455), the tips point along +Y, and the nominal resting plane is Z = 1.4332. The rim centreline spacing is 70 mm. The insert follows the rim profile and uses a centered 1 mm Solidify modifier.

The curved temples, acetate sleeves, teal brow trim, champagne rims, pad arms, pads and hinge details can be edited individually. Three hollow knuckles surround each 1 mm radius pin, with a 1.06 mm bore radius and 0.08 mm axial gaps. A fork carries the outer knuckles. The central knuckle and temple rotate together. Frames 1–91 stay open. L Pivot folds −85° by frame 115. R Pivot folds +76° over frames 117–141 with an 8° axis cant for clearance. Adjust the Z Euler animation on each pivot in its ZYX order. Keep the frame hierarchy when appending, parenting only top-level objects to a placement empty.

Run `blender -b glasses-study.blend -P check_fold.py` in this folder to list intersecting moving/fixed or left/right moving surfaces. No pair was reported at the 51 integer samples from 91 to 141. The evaluated mesh BVH check excludes within-group joints, containment, inter-frame motion and the fitting proxy. Fold only with the proxy hidden.
The ceramic proxy is a static proportion guide. To view it, enable collection 02 in the viewport and render, hide the floor and choose the fit camera.

Rebuild the blend and four Cycles product/profile/fit/folded previews from the repository root with:

```sh
blender -b --factory-startup -P workbench/glasses/build_glasses.py
```
