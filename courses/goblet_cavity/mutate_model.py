"""Create controlled negative model mutations from a built goblet model.blend.

Run inside Blender:
    blender -b <model.blend> --python courses/goblet_cavity/mutate_model.py -- <mode> <out.blend>
Modes: extra_shell, thin_wall, flip_normals, lower_floor, crossing_rings, foot_inward.
Used by test_goblet_mutations.py; never touches the delivered model.
"""
import math
import sys

import bmesh
import bpy

args = sys.argv[sys.argv.index("--") + 1:]
mode, out = args[0], args[1]
obj = bpy.data.objects.get("高脚花器") or next(o for o in bpy.data.objects if o.type == "MESH")
mesh = obj.data
bm = bmesh.new()
bm.from_mesh(mesh)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
mw = obj.matrix_world

if mode == "extra_shell":
    before = set(bm.faces)
    ret = bmesh.ops.create_cube(bm, size=0.12)
    new_verts = ret["verts"]
    for v in new_verts:
        v.co.x += 0.9
        v.co.z += 0.2
    for f in bm.faces:
        if f not in before:
            f.material_index = 0
elif mode == "thin_wall":
    # Push the inner wall ring near z=1.42 outward toward the outer belly.
    for v in bm.verts:
        p = mw @ v.co
        if abs(p.z - 1.42) < 0.012 and math.hypot(p.x, p.y) > 0.45:
            k = 1.06
            v.co.x = p.x * k
            v.co.y = p.y * k
elif mode == "flip_normals":
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces)[:24])
elif mode == "lower_floor":
    for v in bm.verts:
        p = mw @ v.co
        if abs(p.z - 1.04) < 0.012 and math.hypot(p.x, p.y) < 0.20:
            v.co.z -= 0.30
elif mode == "crossing_rings":
    # Roll the foot rim and shoulder rings past each other.
    for v in bm.verts:
        p = mw @ v.co
        r = math.hypot(p.x, p.y)
        if 0.045 < p.z < 0.075 and r > 0.50:
            v.co.z += 0.11
        elif 0.155 < p.z < 0.185 and 0.32 < r < 0.42:
            v.co.z -= 0.11
elif mode == "foot_inward":
    # Undercut the foot: shoulder ring moves below the flared rim ring, creating
    # an upward/inward-facing surface on the foot (not connected to the mouth).
    for v in bm.verts:
        p = mw @ v.co
        r = math.hypot(p.x, p.y)
        if 0.045 < p.z < 0.075 and r > 0.50:
            v.co.z += 0.06
        elif 0.155 < p.z < 0.185 and 0.32 < r < 0.42:
            v.co.z -= 0.13
else:
    raise SystemExit(f"unknown mode {mode}")

bm.to_mesh(mesh)
bm.free()
mesh.update()
bpy.ops.wm.save_as_mainfile(filepath=out)
print(f"MUTATED {mode} -> {out}")