# MERIDIAN 48 | Precision dial

Original champagne-brass clock instrument ring, with petrol-blue hours and graphite divisions. All 49 parts are native Arachne 0.4.0 editable parametric parts. There is one ring plus one repeated block family with two radial lengths. The index loop starts at +X and advances toward +Z; positions are in meters. No text, hands, applied geometry, or external assets.

## Rebuild

From this directory, set `ARACHNE_CLI` to an Arachne 0.4.0 CLI binary if necessary:
```sh
python3 build.py fresh-run
python3 verify.py fresh-run
cmp result/final.glb fresh-run/final.glb
cmp result/final.arcd fresh-run/final.arcd
```
The output path must not already exist. The CLI builds all geometry; Python only authors the parametric input, logs CLI results, and extracts the archive's actual registration/model.glb. Tested two clean builds; outputs were byte-identical. The native archive can be opened directly; meridian.source.json is the separate parametric modeling source.

## Evidence

result/commands.jsonl: commands, exit codes, durations (zero authoring failures/retries).
result/tick-transforms.json: every angular position, class, size, rotation and placement.
result/geometry-check.json: measured GLB, all feet supported and touching, 49 closed components, 960 triangles. Native 48-sided annulus has a 0.193 mm outer chord sagitta; quoted dimensions measure opposing vertices, not flats.
result/05-archive-list.stdout: archived native part inventory.
result/06-single-tick-edit.stdout: disposable edit proof; native resize selected only hour tick #00, 12→11 mm. The altered archive is proof only, not the final model:
```sh
"$ARACHNE_CLI" part resize --archive result/final.arcd --output single-tick-edit-proof.arcd --name "00 | Hour | 000.0 deg" --size 0.011,0.0015,0.0016 --json
```
