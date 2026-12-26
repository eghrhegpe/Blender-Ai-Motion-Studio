"""Run with blender -b --factory-startup -P workbench/randoseru/probe_shell.py.
Only run on trusted sources. Executes the original setup and shell, skipping renders.
"""
import ast
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

source = Path(__file__).with_name("build_randoseru.py")
sys.path.insert(0, str(source.parents[2] / "engine"))
import director
import procedural_contract

script = source.read_text()
print("Validated source lines:", procedural_contract.validate_source(script, "make_shell"))
tree = ast.parse(script)
shell = next(n for n in tree.body if getattr(n, "name", "") == "make_shell")
print("Direct Blender operators:", [ast.unparse(n.func) for n in ast.walk(shell)
                                    if isinstance(n, ast.Call) and ast.unparse(n.func).startswith("bpy.ops.")])
tree.body = tree.body[:tree.body.index(shell) + 1]
scope = {"__file__": str(source)}
exec(compile(tree, str(source), "exec"), scope)
mesh = scope["make_shell"]().data
mesh.calc_loop_triangles()
vertices = np.array([v.co[:] for v in mesh.vertices])
faces = [list(p.vertices) for p in mesh.polygons]
indices = np.array([t.vertices[:] for t in mesh.loop_triangles])
triangles = vertices[indices]
bvh = BVHTree.FromPolygons(vertices.tolist(), faces)
print("Base V/E/F:", len(vertices), len(mesh.edges), len(faces))
for z in sorted(set(vertices[:, 2])):
    ring = vertices[vertices[:, 2] == z]
    print("mm: z, count, span XY", round(z*1000, 2), len(ring), np.ptp(ring[:, :2], axis=0)*1000)

# Experiment labels supplied here, not by the course engine.
for label, selected in [
    ("underside", [p.index for p in mesh.polygons if p.normal.z < -.99]),
    ("floor", [p.index for p in mesh.polygons if p.normal.z > .99]),
    ("lip", [i for i, f in enumerate(faces) if vertices[f, 2].min() > .33]),
]:
    rec = dict(v=vertices.tolist(), f=faces, triangles=indices.flatten().tolist(),
               sel=[[], [], selected])
    normal, points, _ = director._selection(rec)
    start = (35, 25)
    eps = 1e-6
    az, el, why = director.choose_view(normal, points, triangles, start, eps)
    eye = director.eye_vector(az, el)
    if label == "floor":
        for elevation in (75, 85, 90):
            print("floor alternative", elevation, director.visible(points, triangles, director.eye_vector(az, elevation), eps))
    point = director.safe_point(rec, eye, triangles, eps)
    hit = None
    if point is not None:
        hit = bvh.ray_cast(Vector(point + eye), Vector(-eye))[2]
    print(label, len(selected), "initial", director.visible(points, triangles, director.eye_vector(*start), eps),
          "view", az, el, why, "first hit", hit, "on target", hit in selected)
