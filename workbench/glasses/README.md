# Lagoon · panto eyewear

Open glasses-study.blend in Blender 4.3.2. Append only the **01 · Eyewear · editable parts** collection for scene use. In metres, the frame centre is (0, -0.112, 1.455), the tips point along +Y, and the nominal resting plane is Z = 1.4332. The rim centreline spacing is 70 mm. The insert follows the rim profile and uses a centered 1 mm Solidify modifier.

The curved temples, acetate sleeves, teal brow trim, champagne rims, pad arms, pads and hinge details can be edited individually. Hinges are visual details without a folding rig. The ceramic proxy is a static proportion guide. To view it, enable collection 02 in the viewport and render, hide the floor and choose the fit camera.

Rebuild the blend and three Cycles product/profile/fit previews from the repository root with:

```sh
blender -b --factory-startup -P workbench/glasses/build_glasses.py
```
