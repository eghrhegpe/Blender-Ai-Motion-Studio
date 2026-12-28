# N23: coupled periodic profile and separate trim

This experiment transfers the periodic shape concept from garment pleats to
a native lampshade. It reuses the approved N23 original (37 native operations),
the exact N25 native Studio helper with a new project-name override, and
the existing paired native worksheet. It does not invent historical
authoring calls or GUI keystrokes.

```sh
python workbench/arachne-course/lamp_flute_transfer.py \
    --runtime /path/to/verified/arachne/resources \
    --out /tmp/n23-flute --worksheet-out /tmp/n23-worksheet
```

Only step 22 (lower 48 of the 96 logical cylinder shape points) and step 27
(768 logical torus points) change. Keep the original top radius 68.64 mm.
Apply a shared 8-period radial offset 10 mm cos(8θ) to the lower circle and
trim centerline. Lower shade radius becomes 166–186 mm. The trim radial-plane
section remains circular; increasing its radius from 4 to 4.3 mm is an actual
second native execution, not a rendered overlay. The 3 mm inward solidify
and real open lower cap stay as in source.

## Actual evidence

| | Round fresh control | Fluted trial | Fluted corrected |
|---|---:|---:|---:|
| Independent native replay | 37/37 | 37/37 | 37/37 |
| Components / triangles | 12 / 4632 | 12 / 4632 | 12 / 4632 |
| Trim radial-plane radius | 4 mm | 4 mm | 4.3 mm |
| Outer lower edge samples inside trim | 528/528 | 528/528 | 528/528 |
| Inner lower edge samples inside trim | 528/528 | 184/528 | 528/528 |

The last two columns are directly verified against actual registered triangle
meshes by independent winding and ray-parity methods. Samples use fractions
i/11 (i=0..10) along each of 48 actual adjoining edges, without duplicate
endpoints. The trial has a sampled signed distance −0.10566 mm on the inner
edge; the corrected candidate's min sampled distance is +0.17722 mm.
The 1-Lipschitz signed distance bound with adaptive subdivision on *actual
adjacent polygon edges* gives conservative continuous numerical lower bounds
+0.35441 mm (outer), +0.02566 mm (inner). This is a geometry edge containment
result, not a whole-surface clearance, mechanical, electrical or thermal
certificate. Independent dense triangle sampling also passed 4320/4320
corrected versus 4024/4320 trial.

The open shell has 48 boundary edges and 142 triangles. After 3 mm inward
solidify the exactly coordinate-welded shell has 192 vertices/380 triangles,
Euler 2, zero boundary or nonmanifold edges and consistent winding. The trim
has 768 vertices/1536 triangles, Euler 0, zero boundary/nonmanifold edges.
Ten non-target objects' complete geometry attributes, transforms and assigned
materials stay exact. This does not claim constant 3 mm actual thickness
everywhere or global self-intersection certification.

Actual official clean 0.4.0 runtime 33470d9: both fresh variants and the
control reproduce every recorded checkpoint byte for byte. Historical
control 5/38 raw matches, 38/38 only after a strictly scoped metadata
diagnostic (UV enum2→4 for inset, extrude and solidify at steps5/6/24);
entire historical geometry BIN is exact. No old archive is modified.

The shared selected-state capture binding now serves N24/N25/N23, verifying
actual files, exact checkpoint hashes, restored camera bytes, common geometry
bounds and recipe links before packaging. N23 uses identical oblique cameras,
five genuine states per variant and actual mobile/desktop browser navigation.
The per-source derivation and geometry validation stay separate. Sampled
proofs do not qualify as full formal courses.

No generated archive, capture, film or new Release is committed.
