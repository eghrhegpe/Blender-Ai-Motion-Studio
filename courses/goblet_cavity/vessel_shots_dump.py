"""Dump evaluated mesh, cavity partition and cage for evidence screenshots.

Run inside Blender:
  blender -b <model.blend> --python courses/goblet_cavity/vessel_shots_dump.py -- out.json
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vessel_probe as vp

args = sys.argv[sys.argv.index("--") + 1:]
out_path = Path(args[0])
obj, bm = vp.evaluated_object()
bm.verts.ensure_lookup_table()
bm.edges.ensure_lookup_table()
bm.faces.ensure_lookup_table()
bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
part = vp.classify_faces(bm, bvh)
inner, outer, rim = part["inner"], part["outer"], part["rim"]
faces = []
for f in bm.faces:
    p = "inner" if f.index in inner else ("rim" if f.index in rim else "outer")
    faces.append({"part": p, "v": [[round(c, 4) for c in v.co] for v in f.verts]})
loops = vp.control_loops(obj)
mesh = obj.data
mw = obj.matrix_world
cage_v = [[round(c, 4) for c in (mw @ v.co)] for v in mesh.vertices]
cage_e = [list(e.vertices) for e in mesh.edges]
zmin = min(v.co.z for v in bm.verts)
zmax = max(v.co.z for v in bm.verts)
rmax = max((v.co.x ** 2 + v.co.y ** 2) ** 0.5 for v in bm.verts)
wall = None
if inner and outer:
    wall = vp.wall_metrics(bm, sorted(inner), sorted(outer))
    cav = vp.cavity_mesh(bm, sorted(inner), vp.boundary_loops(bm, sorted(inner)))
else:
    cav = {}
data = {
    "faces": faces,
    "cage_vertices": cage_v,
    "cage_edges": cage_e,
    "control_loops": loops,
    "bounds": {"z_min": zmin, "z_max": zmax, "max_radius": rmax},
    "wall": wall,
    "cavity": cav,
}
out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
bm.free()
print("SHOTS_DUMP", out_path)