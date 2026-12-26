"""Three-layer eraser, in metres. Run with blender -b --factory-startup -P compare_eraser.py"""
import ast
import math
from pathlib import Path
import statistics
import sys
from time import perf_counter

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mk_lib as mk

parts = mk.ensure_collection("Eraser")
layers = [(0, .008, mk.make_material("Chalk", (.91, .84, .65))),
          (.008, .001, mk.make_material("Vermilion", (.62, .09, .04))),
          (.009, .003, mk.make_material("Jade", (.04, .28, .23)))]


def original(path, name):
    # Both builders replace the scene at import. Load only the named helper.
    source = (HERE.parent / path).read_text(encoding="utf8")
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = dict(bpy=bpy, math=math, STUDY=parts)
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, 'exec'), namespace)
    print(name, "helper lines", node.end_lineno - node.lineno + 1)
    return namespace[name]


rounded_rect = original("randoseru/build_randoseru.py", "rounded_rect")
shell = original("student-study-corner/build_scene.py", "shell")


def local(z, height, mat):
    profile = rounded_rect(.05, .021, .004, n=7)
    verts = [(x, y, level) for level in (z, z + height) for x, y in profile]
    return shell(mat.name, verts, len(profile), (0, 0, 0), mat)


def shared(z, height, mat):
    profile = mk.rounded_rect_profile(.05, .021, .004, corner_n=6)
    return mk.prism_from_profile(mat.name, profile, height, parts, mat, z0=z)


def matched(z, height, mat):
    profile = mk.rounded_rect_profile(.05, .021, .004, corner_n=6)
    obj = mk.prism_from_profile(mat.name, profile, height, parts, mat, z0=z, smooth=False)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj


def sample(builder):
    start = perf_counter()
    objects = [builder(*layer) for layer in layers]
    for obj in objects:
        mk.add_bevel(obj, width=.00025, segments=3, apply=False)
    bpy.context.view_layer.update()
    return objects, (perf_counter() - start) * 1000


def remove(objects):
    for obj in objects:
        bpy.data.meshes.remove(obj.data, do_unlink=True)


times = {local: [], shared: [], matched: []}
for i in range(24):
    order = list(times)
    for build in order[i % 3:] + order[:i % 3]:
        batch, milliseconds = sample(build)
        if i >= 3:
            times[build].append(milliseconds)
        remove(batch)
for build, values in times.items():
    print(build.__name__, "median ms", statistics.median(values))

reference, _ = sample(local)
for builder in (shared, matched):
    asset, _ = sample(builder)
    deps = bpy.context.evaluated_depsgraph_get()
    for a, b in zip(reference, asset):
        assert a.active_material == b.active_material
        ma, mb = (obj.evaluated_get(deps).data for obj in (a, b))
        assert len(ma.polygons) == len(mb.polygons)
        # Face order may differ. Match corners by position and compare shading normals.
        def corners(mesh):
            return np.array([(*mesh.vertices[loop.vertex_index].co, *normal.vector)
                             for loop, normal in zip(mesh.loops, mesh.corner_normals)])
        p, q = corners(ma), corners(mb)
        distance = np.linalg.norm(p[:, None, :3] - q[None, :, :3], axis=2)
        assert distance.min(axis=1).max() < 1e-7 and distance.min(axis=0).max() < 1e-7
        def unit(v):
            return v / np.linalg.norm(v, axis=1, keepdims=True)
        cosine = unit(p[:, 3:]) @ unit(q[:, 3:]).T
        scores = np.where(distance < 1e-7, cosine, -1)
        worst = min(scores.max(axis=1).min(), scores.max(axis=0).min())
        angle = math.degrees(math.acos(np.clip(worst, -1, 1)))
        print(builder.__name__, a.name, len(ma.vertices), len(ma.polygons), "max normal delta degrees", angle)
    if builder is shared:
        remove(asset)
remove(reference)
