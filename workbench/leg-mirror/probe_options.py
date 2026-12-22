"""Measure the two ways to get four legs from one modelled leg.

Option A: MIRROR without merge (two shells in one object, four independent legs).
Option B: model one leg at the corner, then MIRROR + Alt+D (four objects, shared mesh).
Prints evaluated geometry so the contract can be written from measurement.
"""
import bpy
import json
import sys
from pathlib import Path

out = Path(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
rows = []


def leg(name, merge):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = name
    ob.scale = (0.1, 0.1, 0.5)
    bpy.ops.object.transform_apply(scale=True)
    ob.location = (0, 0, 0.5)
    mod = ob.modifiers.new("Mirror", "MIRROR")
    mod.use_axis = (True, False, False)
    mod.use_mirror_merge = merge
    mod.merge_threshold = 0.001
    return ob


def measure(tag, objects):
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in objects:
        ev = ob.evaluated_get(dg)
        mesh = ev.to_mesh()
        mesh.calc_loop_triangles()
        pts = [tuple(round(c, 6) for c in (ob.matrix_world @ v.co)) for v in mesh.vertices]
        lo = [min(p[i] for p in pts) for i in range(3)]
        hi = [max(p[i] for p in pts) for i in range(3)]
        rows.append(dict(tag=tag, name=ob.name, mesh=ob.data.name,
                         verts=len(mesh.vertices), tris=len(mesh.loop_triangles),
                         lo=lo, hi=hi,
                         size=[round(hi[i] - lo[i], 6) for i in range(3)]))
        ev.to_mesh_clear()


option_a = leg("A_椅腿", False)
option_a.location = (0.8, 0.8, 0.5)
bpy.context.view_layer.update()
measure("A mirror-no-merge", [option_a])

option_b = leg("B_椅腿右后", True)
option_b.location = (0.8, 0.8, 0.5)
bpy.context.view_layer.update()
copies = []
for dy in (-1.6, 1.6):
    bpy.ops.object.select_all(action="DESELECT")
    option_b.select_set(True)
    bpy.context.view_layer.objects.active = option_b
    bpy.ops.object.duplicate(linked=True)
    new = bpy.context.object
    new.location = (option_b.location.x, option_b.location.y + dy, option_b.location.z)
    copies.append(new)
bpy.context.view_layer.update()
measure("B mirror-merge-then-linked", [option_b] + copies)

out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("rows:", len(rows), "distinct meshes B:",
      len({r["mesh"] for r in rows if r["tag"].startswith("B")}))
