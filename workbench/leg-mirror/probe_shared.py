"""Check the linked-duplicate claim: shared mesh data, per-object modifiers, world symmetry."""
import bpy
import json
import sys
from pathlib import Path

argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = Path(argv[0]), Path(argv[1])
bpy.ops.wm.open_mainfile(filepath=str(blend))
dg = bpy.context.evaluated_depsgraph_get()
legs = [ob for ob in bpy.data.objects if ob.type == "MESH" and "椅腿" in ob.name]
rows = []
for ob in legs:
    ev = ob.evaluated_get(dg)
    mesh = ev.to_mesh()
    world = [tuple(round(c, 6) for c in (ev.matrix_world @ v.co)) for v in mesh.vertices]
    # The mirror plane is the object origin, so test symmetry in object space, not world space.
    pts = [tuple(round(c, 6) for c in (ob.matrix_world.inverted() @ (ev.matrix_world @ v.co)))
           for v in mesh.vertices]
    mirrored = {(round(-p[0], 6), p[1], p[2]) for p in pts}
    rows.append(dict(name=ob.name, mesh=ob.data.name, users=ob.data.users,
                     verts=len(mesh.vertices),
                     mods=[md.type for md in ob.modifiers],
                     world=[list(p) for p in world],
                     obj_x_symmetric=set(pts) == mirrored,
                     linked_to_first=(ob.data is legs[0].data)))
    ev.to_mesh_clear()
out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("legs:", len(rows), "distinct meshes:", len({r["mesh"] for r in rows}))
