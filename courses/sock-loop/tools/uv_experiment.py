"""Deterministic UV unfold probe for sock/boot native-replay products.

Runs outside the engine.  It does not modify the source blend or course JSON.
For every evaluated mesh it compares:

* Blender smart-project as the control;
* deterministic geometric seams + angle-based unwrap.

Metrics: island count, rasterized UV overlap area ratio, winding flips,
area/angle stretch and 2K texel density.  The UV raster is an approximate
coverage census (512x512), while area/texel metrics are exact float64 geometry.

Usage:
  blender -b model.blend --python uv_experiment.py -- \
      --out build/probe/uv.json --resolution 2048
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--resolution", type=int, default=2048)
    p.add_argument("--raster", type=int, default=512)
    p.add_argument("--methods", default="smart,seams")
    return p.parse_args(argv)


def evaluated_object(ob):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = bpy.data.meshes.new_from_object(ev)
    matrix = ob.matrix_world.copy()
    ev.to_mesh_clear()
    return me, matrix


def mark_deterministic_seams(me, name):
    """Mark foot/sole/heel/instep decomposition seams.

    Coordinates are world-aligned after object matrix; generated sock/boot
    objects have identity rotations, but use the matrix anyway.
    """
    coords = np.array([v.co[:] for v in me.vertices], dtype=float)
    lo, hi = coords.min(0), coords.max(0)
    z0, y0, y1 = lo[2], lo[1], hi[1]
    marked = 0
    for edge in me.edges:
        a, b = [me.vertices[i].co for i in edge.vertices]
        mid = (a + b) * 0.5
        d = b - a
        horizontal = abs(d.z) < 0.006
        vertical = abs(d.z) > 0.012
        seam = False
        if "Sock" in name:
            # Back centre is -Y in this generated boot/sock frame; sole band
            # is the low horizontal perimeter/grid.
            if vertical and abs(mid.y - y0) < 0.008:
                seam = True
            if horizontal and mid.z < z0 + 0.014:
                seam = True
        elif "Sole" in name:
            if horizontal and mid.z < z0 + 0.018:
                seam = True
        elif "Heel" in name:
            if vertical and mid.y > y1 - 0.010:
                seam = True
        else:
            # Boot upper: bottom/sole junction, heel counter and instep ring.
            if horizontal and mid.z < z0 + 0.020:
                seam = True
            if vertical and mid.y > y1 - 0.012 and mid.z > z0 + 0.018:
                seam = True
            if horizontal and -0.125 < mid.y < -0.030 and 0.035 < mid.z < 0.085:
                seam = True
        if seam and not edge.use_seam:
            edge.use_seam = True
            marked += 1
    return marked


def unwrap(ob, me, method):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    if method == "smart":
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.015,
                                 area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    else:
        mark_deterministic_seams(me, ob.name)
        bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    me.update()


def uv_islands(me):
    """Union adjacent polygons when their shared UV edge coordinates match."""
    uv_layer = me.uv_layers.active
    if uv_layer is None:
        return None
    loops = me.loops
    uv = np.array([uv_layer.data[i].uv[:] for i in range(len(loops))], dtype=float)
    parent = list(range(len(me.polygons)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    loop_polygon = np.empty(len(loops), dtype=int)
    for poly in me.polygons:
        for loop_index in poly.loop_indices:
            loop_polygon[loop_index] = poly.index
    edge_loops = defaultdict(list)
    for loop in loops:
        edge_loops[loop.edge_index].append(loop.index)
    for edge in me.edges:
        ids = edge_loops.get(edge.index, [])
        if len(ids) != 2:
            continue
        a, b = ids
        if np.allclose(uv[a], uv[b], atol=2e-6, rtol=0):
            # Loop vertex order is opposite on a shared edge, but UV coordinate
            # equality is the relevant seam test.
            poly_a = int(loop_polygon[a])
            poly_b = int(loop_polygon[b])
            union(poly_a, poly_b)
    roots = {find(i) for i in range(len(me.polygons))}
    return len(roots)


def raster_overlap(me, size=512):
    uv_layer = me.uv_layers.active
    if uv_layer is None:
        return None
    uv = np.array([d.uv[:] for d in uv_layer.data], dtype=float)
    count = np.zeros((size, size), dtype=np.int16)
    # Triangle loop triples; polygon quads are split explicitly.
    for poly in me.polygons:
        li = list(poly.loop_indices)
        tris = [(li[0], li[1], li[2])]
        if len(li) == 4:
            tris.append((li[0], li[2], li[3]))
        for tri in tris:
            p = np.clip(uv[list(tri)] * size, 0, size - 1e-6)
            x0 = max(0, int(math.floor(p[:, 0].min())))
            x1 = min(size - 1, int(math.ceil(p[:, 0].max())))
            y0 = max(0, int(math.floor(p[:, 1].min())))
            y1 = min(size - 1, int(math.ceil(p[:, 1].max())))
            if x1 < x0 or y1 < y0:
                continue
            yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
            q = np.column_stack((xx.ravel() + 0.5, yy.ravel() + 0.5))
            a, b, c = p
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-12:
                continue
            w0 = ((b[1] - c[1]) * (q[:, 0] - c[0]) + (c[0] - b[0]) * (q[:, 1] - c[1])) / den
            w1 = ((c[1] - a[1]) * (q[:, 0] - c[0]) + (a[0] - c[0]) * (q[:, 1] - c[1])) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-5) & (w1 >= -1e-5) & (w2 >= -1e-5)
            count[y0:y1 + 1, x0:x1 + 1] += inside.reshape(y1 - y0 + 1, x1 - x0 + 1)
    covered = count > 0
    total_pixels = int(covered.sum())
    overlap_pixels = int((count >= 2).sum())
    return {
        "raster_size": size,
        "covered_pixels": total_pixels,
        "overlap_pixels": overlap_pixels,
        "overlap_area_ratio": overlap_pixels / max(1, total_pixels),
        "overlap_to_uv_bbox_area": overlap_pixels / (size * size),
    }


def triangle_metrics(me, resolution=2048):
    uv_layer = me.uv_layers.active
    if uv_layer is None:
        raise RuntimeError("no UV layer")
    verts = np.array([v.co[:] for v in me.vertices], dtype=float)
    uv = np.array([d.uv[:] for d in uv_layer.data], dtype=float)
    areas3, areas_uv, stretches, texels, flips = [], [], [], [], 0
    for poly in me.polygons:
        li = list(poly.loop_indices)
        for tri in ((li[0], li[1], li[2]),) + (((li[0], li[2], li[3]),) if len(li) == 4 else ()):
            vi = [me.loops[k].vertex_index for k in tri]
            p3 = verts[vi]
            p2 = uv[list(tri)]
            a3 = 0.5 * np.linalg.norm(np.cross(p3[1] - p3[0], p3[2] - p3[0]))
            a2 = 0.5 * abs((p2[1, 0] - p2[0, 0]) * (p2[2, 1] - p2[0, 1]) -
                           (p2[1, 1] - p2[0, 1]) * (p2[2, 0] - p2[0, 0]))
            if a3 <= 1e-14:
                continue
            areas3.append(a3)
            areas_uv.append(a2)
            if a2 < 1e-12:
                stretches.append(float("inf"))
                texels.append(0.0)
            else:
                # Singular values of the 2x3 edge Jacobian.
                e3 = np.column_stack((p3[1] - p3[0], p3[2] - p3[0]))
                e2 = np.column_stack((p2[1] - p2[0], p2[2] - p2[0]))
                j = e2 @ np.linalg.pinv(e3)
                sv = np.linalg.svd(j, compute_uv=False)
                stretches.append(float(sv[0] / max(sv[1], 1e-12)))
                texels.append(resolution * math.sqrt(a2 / a3))
            # Winding preservation: same vertex order must have positive UV area.
            signed2 = ((p2[1, 0] - p2[0, 0]) * (p2[2, 1] - p2[0, 1]) -
                       (p2[1, 1] - p2[0, 1]) * (p2[2, 0] - p2[0, 0]))
            if signed2 < -1e-10:
                flips += 1
    areas3 = np.asarray(areas3)
    areas_uv = np.asarray(areas_uv)
    stretches = np.asarray(stretches)
    texels = np.asarray(texels)
    finite = np.isfinite(stretches)
    return {
        "triangles": int(len(areas3)),
        "area_3d_m2": float(areas3.sum()),
        "uv_area": float(areas_uv.sum()),
        "uv_area_per_3d_m2": float(areas_uv.sum() / max(areas3.sum(), 1e-12)),
        "flipped_triangles": flips,
        "flipped_ratio": flips / max(1, len(areas3)),
        "stretch_ratio": {q: float(np.percentile(stretches[finite], q)) for q in (50, 90, 95, 99)},
        "texel_density_px_per_m": {q: float(np.percentile(texels, q)) for q in (10, 50, 90)},
        "overall_texel_density_px_per_m": resolution * math.sqrt(areas_uv.sum() / max(areas3.sum(), 1e-12)),
    }


def run_object(ob, methods, resolution, raster_size):
    me0, matrix = evaluated_object(ob)
    world = np.asarray([tuple(matrix @ Vector(tuple(v.co))) for v in me0.vertices], dtype=float)
    result = {"object": ob.name, "base_vertices": len(me0.vertices), "base_polygons": len(me0.polygons),
              "world_bbox": [world.min(0).tolist(), world.max(0).tolist()]}
    bpy.data.meshes.remove(me0)
    for method in methods:
        # Fresh evaluated copy for every unfold; seam state from a prior method
        # must not leak into smart project.
        me, matrix = evaluated_object(ob)
        tmp = bpy.data.objects.new(ob.name + "_UVProbe", me)
        bpy.context.scene.collection.objects.link(tmp)
        tmp.matrix_world = matrix
        try:
            unwrap(tmp, me, method)
            islands = uv_islands(me)
            overlap = raster_overlap(me, raster_size)
            metrics = triangle_metrics(me, resolution)
            result[method] = {"islands": islands, **overlap, **metrics}
        except Exception as exc:
            result[method] = {"error": repr(exc)}
        finally:
            bpy.data.objects.remove(tmp, do_unlink=True)
            if me.users == 0:
                bpy.data.meshes.remove(me)
    return result


def main():
    args = parse_args()
    methods = args.methods.split(",")
    bpy.ops.object.select_all(action="DESELECT")
    report = {"schema": 1, "blender": bpy.app.version_string, "resolution": args.resolution,
              "raster_size": args.raster, "objects": []}
    for ob in list(bpy.context.scene.objects):
        if ob.type == "MESH":
            print("UV_OBJECT", ob.name, flush=True)
            report["objects"].append(run_object(ob, methods, args.resolution, args.raster))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("UV_EXPERIMENT_OK", out)


if __name__ == "__main__":
    main()
