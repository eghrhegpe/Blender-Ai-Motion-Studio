# Meridian 48 · 缎面黄铜仪表刻度环

Arachne 0.4.0 native parametric-part control. Start from `run01/final.arcd` for the assembled native editable project, or `run01/design.json` for the parameterized part source. The 48 steel tick bodies are separate unmerged nodes/meshes, with one shared material. The retained GLB is the untouched `registration/model.glb` from the archive, not a separately generated geometry artifact.

```sh
python3 build.py fresh-run /path/to/arachne
python3 verify.py fresh-run
```

`build.py` generates native batch inputs, calls create/add/save, reads back the archive with the native CLI, and extracts the registered model. Call arguments, elapsed times, exit codes, stdout, and stderr are in each run's receipts directory. No authoring or verification failures. Independent second clean build reproduces both archive and GLB byte-for-byte. `part add --from parts.json` is one atomic native part batch, not 49 actual mesh history transactions. The separately retained design JSON is the parametric source.

The ring uses the stock 48-segment native Arachne ring, with nominal across-vertices diameters of 180 mm outside and 140 mm inside, not analytical curved CAD surfaces. Across flat opposite chords the outside is about 179.615 mm and bore about 139.700 mm. This measured faceting is intentional use of the native primitive and is not hidden by the verification. Tick centers advance from +X toward +Z in 7.5° increments. For each tick, the specified 88 mm is the outer face centerline, not the outermost rectangle corner.

The geometry audit welds positions to 0.1 micrometer per coordinate for connectivity, checks all bodies' edge pairing/winding and measured dimensions, and computes conservative whole-footprint support using the outer polygon's inscribed radius and the bore's circumscribed radius. It does not audit lighting, UV unwrapping quality, or visual appearance.
