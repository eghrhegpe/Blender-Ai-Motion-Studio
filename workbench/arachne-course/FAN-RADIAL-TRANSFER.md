# N25: one curved blade, three or four copies

This private worksheet experiment reuses the pinned, public N25 native original.
It neither changes a course nor creates a release. The same real six-section
loft is retained. The old rotation patches 90/180° are rotated an additional
30/60° about world (0,0.31,0) m, rounded to the original nine decimal places.
The third duplicate/patch pair is removed; subsequent native target indices
are relocated. Source names are checked against actual recipe records.
Offset-zero duplicate operations are real intermediate overlaps, not the
final placement. No GUI key sequence or native rotate command is invented.

Run with the verified official Arachne Linux resources directory:

```sh
python workbench/arachne-course/fan_radial_transfer.py \
  --runtime /path/to/resources --out /tmp/n25-transfer \
  --worksheet-out /tmp/n25-worksheet
```

## Measured actual experiment (official 33470d9 runtime, 0.4.0)

| | Control | Variant |
|---|---:|---:|
| Native operations independently replayed | 111/111 | 109/109 |
| Editable components | 42 | 41 |
| Triangles | 15,496 | 14,860 |
| Angular spacing | 90° | 120° |

All 38 nonblade objects plus the seed have exactly matching mesh attributes,
assigned materials and transforms. Both archives contain their actual final
GLB, and all fresh checkpoints match independent native evaluation byte for
byte. The historical control differs only in two autoBevel UV layout metadata
enums (2→4); full binary is identical, 106/112 raw checkpoints match and the
in-memory diagnostic restores 112/112 historical hashes. It is not claimed
that the new control raw GLB equals the historical one.

The comparison uses inverse rotation, unique triangle centroid correspondence
and cyclic corner matching (never reflected winding). Max positional deviation
15.49 nm, per-corner UV exact. Vertex-patching does **not** preserve the seed's
normals (max unit-vector delta 1.04631). Compared with the original patched
copies, independent review measured max normal-vector difference 4.15e-5.
An object-transform path may preserve seed normals, but is a different
operation and is not falsely claimed here.

The seed angular span is 31.239°, yielding projected wedge gaps 58.761° and
88.761°. For the entire swept range, the R-Z map is 1-Lipschitz: enclosing
each triangle by conservative radial/axial intervals yields actual minimum
distance lower bounds 14.0969 mm to cage wires and 25.1114 mm to cage hoops.
This is not a certificate for hub attachment, other parts, airflow,
mechanical strength, or an electrical appliance. The fan is a static prop.

Five control and four variant representative screenshots use the same real
native wide and detail cameras (1.900× orthographic-height ratio); each
restored wide frame exactly matches the original. The detail region is a
padded enclosure of measured final head bounds, not fabricated pixels.
The existing paired worksheet explicitly marks the missing fourth blade
in the variant, and binds every displayed capture to its real state/hash,
with complete native recipe downloads. Actual Chromium 390px/1280px
navigation and wide/detail switches passed. No formal course is regenerated
from a selected-sample proof.

Source and code only are committed; the new native archives, screenshot
captures and zip of the worksheet are delivered separately.
