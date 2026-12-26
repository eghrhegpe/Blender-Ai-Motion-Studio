# Faithful aesthetics benchmark reproduction
User direction: do not replace a mature benchmark artwork with a similar newly modeled scene. Original source, geometry, scene hierarchy, authored render pipeline, cameras, and animation are the reference. Extracted teaching material is a read-only interpretive view, not a re-authored construction history. No formal course registration, new DSL, third-party release, or change to existing release contract.
 
Fixed upstream [Wendystar0628/AI-All-Round-Bench](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f), commit c083134787cb132a1cf887357833838cd430ae6f. The 3 experiments cover two actual benchmark tasks. The Astra inventory inspects metadata of all ten aesthetics entries, including the greenhouse directory with six PNG stills but no runnable scene file; an index.html alone does not establish an executable/authorized complete work. Do not infer rights for external artwork or music from root source license.
 
| Original submission | Actual source | Authored camera | Captured output |
|---|---|---|---|
| Claude Opus 5.6, Autumn Starlit Atelier | 35 original files, Git blob exact; missing vendor directory supplemented with npm Three 0.180.0, locked SHA | 18 fixed viewpoints; 14 authored 100s tour shots | 3 original lite 640×360 JPEGs, 2 default-quality 960×540 JPEGs, 12 fixed globe-view author frames (1.5s at 8fps, lite/s1). Official full-sample tour stopped after one genuine frame; two genuine reduced-sample tour frames retained separately. |
| GPT 6.2 Astra, same assignment | all 9 original files exact; author's Three r160 | 20 fixed viewpoints, 15 authored 90s tour shots | 5 fixed camera and 6 tour 960×540 actual PNG samples; 24 frames of 72.500–75.375s native tour, 3s at 8fps. |
| GPT 6.2 Astra, Sky Bay Water Park | all 14 original visual source files exact; author's Three r160 | 19 fixed viewpoints, 15 authored 90s tour shots | 7 true 640×360 PNGs, 2 true 960×540 PNGs, 12 native tour frames at 25–26.833s, 2s at 6fps. |
 
Original output is rendered in actual Chromium 145 WebGL software ANGLE/SwiftShader. No new geometries, alternative visual engines, replacement art, interpolation, or music. Outputs intentionally use small canvas/fps and in Opus the original lite flag or specified original sample count. Not identical to another hardware/browser evaluation's pixel output. Original full continuous videos not completed; the source runtimes are runnable for the full tours. 
 
director/ is an offline view index generated from the real Opus original camera metadata (18 selectable views / 14 shot timecodes). Images only appear for actual captured original views, never inferred other camera shots. The optional live reader calls the author's runtime.
 
Source restoration, capture tools, pinned source manifests, and measured receipts are included below; original image/raw source assets are not rehosted in this repository. Deliverable videos and images have been sent separately. Arachne editable conversions may be studied separately but are not needed to truthfully render these original artworks; do not claim a GLSL/material/export-lossy GLB is the original.
