"""Prove the Alt+D teaching claim: edit one leg's mesh, all legs must change together."""
import bpy
import json
import sys
from pathlib import Path

argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = Path(argv[0]), Path(argv[1])
bpy.ops.wm.open_mainfile(filepath=str(blend))
legs = [ob for ob in bpy.data.objects if ob.type == "MESH" and "椅腿" in ob.name]


def widths():
    dg = bpy.context.evaluated_depsgraph_get()
    result = {}
    for ob in legs:
        ev = ob.evaluated_get(dg)
        mesh = ev.to_mesh()
        xs = [v.co.x for v in mesh.vertices]
        result[ob.name] = round(max(xs) - min(xs), 6)
        ev.to_mesh_clear()
    return result


before = widths()
mesh = legs[0].data
for vert in mesh.vertices:
    vert.co.x *= 1.5
mesh.update()
bpy.context.view_layer.update()
after = widths()
out.write_text(json.dumps(dict(before=before, after=after), ensure_ascii=False, indent=1), encoding="utf-8")
print("before", before)
print("after ", after)
print("all scaled:", all(abs(after[k] - before[k] * 1.5) < 1e-6 for k in before))
