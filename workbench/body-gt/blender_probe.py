"""Blender-side compatibility smoke test for an imported Anny quad body.

Runs inside Blender (not a repo gate):
    blender -b --factory-startup --python workbench/body-gt/blender_probe.py -- \
        workbench/body-gt/out/anny_neutral_anny_quads.obj workbench/body-gt/out/blender_probe.json

Answers: can Blender 5.x load the OBJ, how clean is the topology, and can a
generic edit-mode selection + proportional transform (the kind engine/mesh_ops.py
uses for SOFT/S) deform the imported body without changing topology?
"""
import json
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
obj_path = Path(argv[0]).resolve()
out_path = Path(argv[1]).resolve()

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=str(obj_path))
ob = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.context.view_layer.objects.active = ob
ob.select_set(True)

me = ob.data
bm = bmesh.new()
bm.from_mesh(me)
loose_verts = sum(1 for v in bm.verts if not v.link_edges)
non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
boundary = sum(1 for e in bm.edges if e.is_boundary)
quads = sum(1 for f in bm.faces if len(f.verts) == 4)
tris = sum(1 for f in bm.faces if len(f.verts) == 3)

co = [v.co.copy() for v in bm.verts]
xs = [c.x for c in co]
ys = [c.y for c in co]
zs = [c.z for c in co]
bm.free()

# pick a knee-sized patch on the +X leg by coordinates (Z-up, metres)
target = Vector((0.11, -0.03, -0.47))
radius = 0.07

bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_mode(type="VERT")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.object.mode_set(mode="OBJECT")
selected = 0
for v in me.vertices:
    if (v.co - target).length <= radius:
        v.select = True
        selected += 1
bpy.ops.object.mode_set(mode="EDIT")
bpy.context.tool_settings.transform_pivot_point = "MEDIAN_POINT"
bpy.context.scene.tool_settings.use_proportional_edit = True
bpy.context.scene.tool_settings.proportional_edit_falloff = "SMOOTH"
bpy.context.scene.tool_settings.proportional_size = 0.12
bpy.ops.transform.resize(value=(1.10, 1.0, 1.0))
bpy.context.scene.tool_settings.use_proportional_edit = False
bpy.ops.object.mode_set(mode="OBJECT")

after = [v.co.copy() for v in me.vertices]
moved = sum(1 for a, b in zip(co, after) if (a - b).length > 1e-6)
max_disp = max((a - b).length for a, b in zip(co, after))
new_x = max((b.x for b, a in zip(after, co) if a.x > 0 and abs(b.x - a.x) > 1e-6), default=0.0)
old_x = max((a.x for b, a in zip(after, co) if a.x > 0 and abs(b.x - a.x) > 1e-6), default=0.0)

result = {
    "blender": bpy.app.version_string,
    "imported": {
        "vertices": len(me.vertices),
        "edges": len(me.edges),
        "polygons": len(me.polygons),
        "quads": quads,
        "tris": tris,
        "loose_verts": loose_verts,
        "non_manifold_edges": non_manifold,
        "boundary_edges": boundary,
        "bbox_min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
        "bbox_max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
        "has_uv": bool(me.uv_layers),
        "has_vertex_groups": bool(ob.vertex_groups),
        "has_materials": bool(me.materials),
    },
    "smoke_edit": {
        "target": list(target),
        "radius_m": radius,
        "selected_verts": selected,
        "moved_verts": moved,
        "max_displacement_m": round(max_disp, 5),
        "max_x_before": round(old_x, 4),
        "max_x_after": round(new_x, 4),
        "vertices_after": len(me.vertices),
        "polygons_after": len(me.polygons),
        "topology_unchanged": (len(me.vertices), len(me.polygons)) == (len(co), len(me.polygons)),
    },
}
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print("BLENDER_PROBE", json.dumps(result))