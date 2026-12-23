"""Anny real-foot -> sock -> reusable last -> boot assembly experiment.

Runs outside the production engine and writes measured JSON + optional Blender
evidence.  The only repository code imported is the read-only geometry math
and topology helpers used by existing body probes.

Example:
  blender -b --factory-startup --python \
    workbench/body-gt/foot_last/foot_last_pipeline.py -- \
    --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
    --extra build/foot-last/anny_weight080.npz \
    --out build/foot-last --save-blend
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from engine.geometry_math import triangles_intersect  # noqa: E402
from engine.geometry_structure import face_components  # noqa: E402
from foot_last_lib import (  # noqa: E402
    circular_gaussian_smooth,
    heel_weight,
    lower_envelope,
    perimeter,
    pitch_transform,
    rings_to_quads,
    sample_outer_radii,
    section_segments,
)

SOCK_OFFSET_M = 0.0018
SOCK_TOP_REL_M = 0.30
SOCK_LOFT_TOP_M = 0.285
LAST_ROOM_M = 0.0040
LAST_Z0_M = 0.006
LAST_Z1_M = 0.165
LAST_RINGS = 22
ANGULAR_SEGMENTS = 32
WALL_M = 0.0025
SOLE_THICK_M = 0.010
SOLE_EXPAND_M = 0.003
HEEL_LIFT_M = 0.030
SOCK_THICKNESS_ASSUMED_M = 0.0018
INNER_SPACE_ASSUMED_M = 0.0040


def numpy_json(obj):
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (set, tuple)):
        return list(obj)
    raise TypeError(f"not JSON serializable: {type(obj)}")


def triangles_of(faces):
    if isinstance(faces, np.ndarray) and faces.dtype != object and faces.ndim == 2:
        f = faces.astype(np.int64)
        if f.shape[1] == 3:
            return f
        if f.shape[1] == 4:
            return np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]], axis=0)
        raise ValueError(f"unsupported face width {f.shape}")
    tris = []
    for face in faces:
        f = [int(x) for x in face]
        if len(f) == 3:
            tris.append(f)
        elif len(f) == 4:
            tris.extend(([f[0], f[1], f[2]], [f[0], f[2], f[3]]))
        elif len(f) >= 3:
            for k in range(1, len(f) - 1):
                tris.append([f[0], f[k], f[k + 1]])
        else:
            raise ValueError("degenerate face")
    return np.asarray(tris, dtype=np.int64)


def face_centers(vertices, faces):
    v = np.asarray(vertices, dtype=float)
    return np.asarray([v[list(f)].mean(axis=0) for f in faces], dtype=float)


def boundary_loops(vertices, faces):
    edge_count = Counter()
    adj = defaultdict(set)
    for face in faces:
        for a, b in zip(face, np.roll(face, -1)):
            key = tuple(sorted((int(a), int(b))))
            edge_count[key] += 1
            adj[key[0]].add(key[1])
            adj[key[1]].add(key[0])
    boundary = [e for e, count in edge_count.items() if count == 1]
    seen, loops = set(), 0
    lengths = []
    for a, b in boundary:
        if a in seen:
            continue
        loops += 1
        stack = [a]
        seen.add(a)
        length = 0
        while stack:
            u = stack.pop()
            length += 1
            for v in adj[u]:
                key = tuple(sorted((u, v)))
                if edge_count[key] == 1 and v not in seen:
                    seen.add(v)
                    stack.append(v)
        lengths.append(length)
    return loops, boundary, lengths


def cap_top_ring_faces(vertices, faces, angular=ANGULAR_SEGMENTS):
    """Return a face list with the open loft cuff capped for ray parity.

    The rendered sock keeps its open cuff; this temporary cap is only used
    for point-in-volume tests against an otherwise open tube.
    """
    v = np.asarray(vertices)
    result = [tuple(int(x) for x in face) for face in faces]
    if len(v) >= angular and len(v) % angular == 0:
        start = len(v) - angular
        result.append(tuple(range(start, len(v))))
    return result


def mesh_quality(vertices, faces, self_intersection=True):
    v = np.asarray(vertices, dtype=float)
    f = list(faces)
    bm = bmesh.new()
    bm.from_mesh(_mesh_from_arrays("tmp", v, f))
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
    boundary_edges = sum(1 for e in bm.edges if e.is_boundary)
    degenerate = sum(1 for p in bm.faces if p.calc_area() < 1e-10)
    loose = sum(1 for x in bm.verts if not x.link_edges)
    quads = sum(1 for p in bm.faces if len(p.verts) == 4)
    tris = sum(1 for p in bm.faces if len(p.verts) == 3)
    ngons = sum(1 for p in bm.faces if len(p.verts) > 4)
    loops, _, loop_lengths = boundary_loops(v, f)
    bm.free()

    self_pairs = 0
    if self_intersection and len(f):
        tri = triangles_of(f)
        tree = BVHTree.FromPolygons([tuple(x) for x in v], tri.tolist(), all_triangles=True)
        overlap = tree.overlap(tree)
        for a, b in overlap:
            if a >= b:
                continue
            if set(tri[a]) & set(tri[b]):
                continue
            if triangles_intersect(v[tri[a]], v[tri[b]]):
                self_pairs += 1
    return {
        "vertices": int(len(v)),
        "faces": int(len(f)),
        "quads": int(quads),
        "triangles_base": int(tris),
        "ngons": int(ngons),
        "triangles_evaluated": int(len(tri)),
        "nonmanifold_edges": int(nonmanifold),
        "boundary_edges": int(boundary_edges),
        "boundary_loops": int(loops),
        "boundary_loop_lengths": [int(x) for x in loop_lengths],
        "degenerate_faces": int(degenerate),
        "loose_vertices": int(loose),
        "self_intersection_pairs": int(self_pairs),
    }


def _mesh_from_arrays(name, vertices, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(
        np.asarray(vertices, dtype=float).tolist(),
        [],
        [[int(x) for x in face] for face in faces],
    )
    me.update()
    return me


def make_object(name, vertices, faces, material_color=None):
    me = _mesh_from_arrays(name, vertices, faces)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if material_color is not None:
        mat = bpy.data.materials.new(name + "_Mat")
        mat.diffuse_color = (*material_color, 1.0)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*material_color, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.62
        me.materials.append(mat)
    return ob


def ray_inside(tree, p):
    origin = Vector(p)
    directions = [Vector(d).normalized() for d in ((1.0, 0.173, 0.319), (0.257, 1.0, 0.419), (0.371, 0.219, 1.0))]
    votes = []
    for d in directions:
        count = 0
        remain = 2.0
        o = origin
        for _ in range(128):
            hit, _, _, dist = tree.ray_cast(o, d, remain)
            if hit is None or dist is None:
                break
            count += 1
            o = hit + d * 2e-7
            remain -= dist + 2e-7
            if remain <= 0:
                break
        votes.append(count % 2)
    return sum(votes) >= 2


def collision_and_gap(vertices, faces, other_vertices, other_faces,
                      check_inside=True, return_indices=False,
                      inside_other_faces=None):
    v = np.asarray(vertices, dtype=float)
    f = list(faces)
    ov = np.asarray(other_vertices, dtype=float)
    of = list(other_faces)
    tri = triangles_of(f)
    otri = triangles_of(of)
    tree = BVHTree.FromPolygons([tuple(x) for x in v], tri.tolist(), all_triangles=True)
    other_tree = BVHTree.FromPolygons([tuple(x) for x in ov], otri.tolist(), all_triangles=True)
    inside_tree = other_tree
    if inside_other_faces is not None:
        inside_tri = triangles_of(inside_other_faces)
        inside_tree = BVHTree.FromPolygons(
            [tuple(x) for x in ov], inside_tri.tolist(), all_triangles=True)

    intersecting = 0
    candidates = 0
    for a, b in other_tree.overlap(tree):
        candidates += 1
        if triangles_intersect(ov[otri[a]], v[tri[b]]):
            intersecting += 1

    distances, signed, inside, inside_indices = [], [], 0, []
    for idx, p in enumerate(v):
        loc, normal, _, dist = other_tree.find_nearest(Vector(p))
        if loc is None:
            continue
        d = float(dist)
        s = float((Vector(p) - loc).dot(normal))
        distances.append(d)
        signed.append(s)
        # Ray parity is used as the inside predicate.  Signed nearest-normal
        # distance is only a gap statistic for an open cuff where the nearest
        # normal can face into the cavity.
        if check_inside and ray_inside(inside_tree, p):
            inside += 1
            inside_indices.append(idx)
    arr = np.asarray(distances) if distances else np.array([np.nan])
    sarr = np.asarray(signed) if signed else np.array([np.nan])
    result = {
        "triangle_intersections": int(intersecting),
        "bvh_candidate_pairs": int(candidates),
        "inside_vertices": int(inside),
        "vertices_measured": int(len(arr)),
        "nearest_gap_min_mm": float(np.nanmin(arr) * 1000),
        "nearest_gap_mean_mm": float(np.nanmean(arr) * 1000),
        "nearest_gap_p95_mm": float(np.nanpercentile(arr, 95) * 1000),
        "signed_gap_min_mm": float(np.nanmin(sarr) * 1000),
        "signed_gap_mean_mm": float(np.nanmean(sarr) * 1000),
        "signed_gap_std_mm": float(np.nanstd(sarr) * 1000),
    }
    if return_indices:
        result["inside_vertex_indices"] = [int(x) for x in inside_indices]
    return result


def repair_triangle_collisions(vertices, faces, other_vertices, other_faces,
                               max_iterations=24, step_m=0.0007,
                               inside_other_faces=None):
    """Move vertices of exact colliding/inside triangles outside the target.

    Vertex-nearest projection alone can leave edge/interior crossings.  This
    small local relaxation is only used for the engine-external envelope shell;
    topology and face count are unchanged.  Vertex deltas are averaged per
    iteration so one vertex shared by several crossing triangles does not get
    several full pushes.
    """
    v0 = np.asarray(vertices, dtype=float).copy()
    v = v0.copy()
    f = list(faces)
    ov = np.asarray(other_vertices, dtype=float)
    of = list(other_faces)
    iterations = 0
    for iterations in range(1, max_iterations + 1):
        coll = collision_and_gap(
            v, f, ov, of, return_indices=True,
            inside_other_faces=inside_other_faces)
        bad = set(coll.get("inside_vertex_indices", []))
        colliding_tris = set()
        tri = triangles_of(f)
        otri = triangles_of(of)
        tree = BVHTree.FromPolygons([tuple(x) for x in v], tri.tolist(), all_triangles=True)
        other_tree = BVHTree.FromPolygons([tuple(x) for x in ov], otri.tolist(), all_triangles=True)
        for a, b in other_tree.overlap(tree):
            if triangles_intersect(ov[otri[a]], v[tri[b]]):
                bad.update(int(x) for x in tri[b])
                colliding_tris.add(int(b))
        if os.environ.get("FOOT_LAST_DEBUG"):
            print("REPAIR_ITER", iterations, "bad", len(bad),
                  "tri", coll["triangle_intersections"], "inside", coll["inside_vertices"],
                  "min_mm", coll["nearest_gap_min_mm"], flush=True)
        if not bad:
            break
        # Accumulate per-vertex deltas and average shared vertices.  Moving a
        # whole colliding triangle together can leave an edge crossing a thin
        # toe-web protrusion while every endpoint has a positive gap.
        delta_sum = defaultdict(lambda: np.zeros(3))
        delta_count = Counter()
        for b in colliding_tris:
            face_v = tri[b]
            centroid = v[face_v].mean(axis=0)
            loc, normal, _, _ = other_tree.find_nearest(Vector(centroid))
            if loc is None:
                continue
            loc = np.asarray(loc)
            normal = np.asarray(normal)
            outward = centroid - loc
            signed = float(outward.dot(normal))
            direction = normal if signed < 0.0 else outward
            length = float(np.linalg.norm(direction))
            if length < 1e-8:
                direction = normal
                length = float(np.linalg.norm(direction))
            if length < 1e-8:
                continue
            delta = direction / length * step_m
            for idx in face_v:
                delta_sum[int(idx)] += delta
                delta_count[int(idx)] += 1

        colliding_vertices = {int(x) for b in colliding_tris for x in tri[b]}
        for idx in bad - colliding_vertices:
            loc, normal, _, _ = other_tree.find_nearest(Vector(v[idx]))
            if loc is None:
                continue
            loc = np.asarray(loc)
            normal = np.asarray(normal)
            outward = v[idx] - loc
            signed = float(outward.dot(normal))
            direction = normal if signed < 0.0 else outward
            length = float(np.linalg.norm(direction))
            if length < 1e-8:
                direction = normal
                length = float(np.linalg.norm(direction))
            if length < 1e-8:
                continue
            delta_sum[idx] += direction / length * step_m
            delta_count[idx] += 1

        max_step = step_m * 1.5
        for idx, total in delta_sum.items():
            delta = total / max(1, delta_count[idx])
            norm = float(np.linalg.norm(delta))
            if norm > max_step:
                delta *= max_step / norm
            v[idx] += delta

    final = collision_and_gap(
        v, f, ov, of, inside_other_faces=inside_other_faces)
    actual_move = np.linalg.norm(v - v0, axis=1)
    return v, {
        "iterations": iterations,
        "max_local_move_mm": float(actual_move.max()) * 1000.0,
        "vertices_moved": int(np.count_nonzero(actual_move > 1e-7)),
        "remaining_triangle_intersections": final["triangle_intersections"],
        "remaining_inside_vertices": final["inside_vertices"],
    }


def repair_self_intersections(vertices, faces, max_iterations=16, step_m=0.0004):
    """Separate non-adjacent crossing triangles by centroid-pair pushes."""
    v = np.asarray(vertices, dtype=float).copy()
    f = list(faces)
    iterations = 0
    pairs = 0
    for iterations in range(1, max_iterations + 1):
        tri = triangles_of(f)
        tree = BVHTree.FromPolygons([tuple(x) for x in v], tri.tolist(), all_triangles=True)
        bad_pairs = []
        for a, b in tree.overlap(tree):
            if a >= b or set(tri[a]) & set(tri[b]):
                continue
            if triangles_intersect(v[tri[a]], v[tri[b]]):
                bad_pairs.append((a, b))
        pairs = len(bad_pairs)
        if not bad_pairs:
            break
        delta_sum = defaultdict(lambda: np.zeros(3))
        for a, b in bad_pairs:
            ca = v[tri[a]].mean(axis=0)
            cb = v[tri[b]].mean(axis=0)
            direction = ca - cb
            length = float(np.linalg.norm(direction))
            if length < 1e-8:
                n = np.cross(v[tri[a]][1] - v[tri[a]][0],
                             v[tri[a]][2] - v[tri[a]][0])
                length = float(np.linalg.norm(n))
                if length < 1e-8:
                    continue
                direction = n / length
            else:
                direction /= length
            for idx in tri[a]:
                delta_sum[int(idx)] += direction * step_m
            for idx in tri[b]:
                delta_sum[int(idx)] -= direction * step_m
        for idx, delta in delta_sum.items():
            v[idx] += delta / 2.0
    quality = mesh_quality(v, f, self_intersection=True)
    return v, {
        "iterations": iterations,
        "remaining_pairs": quality["self_intersection_pairs"],
        "quality": quality,
    }


def relax_envelope(vertices, faces, target_v, target_f, inside_other_faces=None,
                   collision_iterations=24, self_iterations=16, rounds=3):
    """Alternate target-surface and self-fold relaxation until both clean."""
    v = np.asarray(vertices, dtype=float).copy()
    collision_info = {}
    self_info = {}
    for _ in range(rounds):
        v, collision_info = repair_triangle_collisions(
            v, faces, target_v, target_f,
            max_iterations=collision_iterations, step_m=0.00055,
            inside_other_faces=inside_other_faces)
        if collision_info["remaining_triangle_intersections"] == 0 and \
                collision_info["remaining_inside_vertices"] == 0:
            v, self_info = repair_self_intersections(
                v, faces, max_iterations=self_iterations, step_m=0.00035)
            if self_info["remaining_pairs"] == 0:
                break
    # A final collision pass can create a fold; a final small self pass is
    # then applied without another large target push.
    v, collision_info = repair_triangle_collisions(
        v, faces, target_v, target_f, max_iterations=16, step_m=0.00035,
        inside_other_faces=inside_other_faces)
    v, self_info = repair_self_intersections(
        v, faces, max_iterations=self_iterations, step_m=0.00025)
    return v, collision_info, self_info


def bone_ids(names, side):
    prefixes = ("foot", "toe", "lowerleg", "calf", "shin")
    return [i for i, n in enumerate(names)
            if n.endswith("." + side) and n.lower().startswith(prefixes)]


def select_foot_region(V, F, names, weights, indices, side, top_rel=SOCK_TOP_REL_M):
    ids = bone_ids(names, side)
    active = np.zeros(len(V), dtype=bool)
    for i in ids:
        active |= np.any((indices == i) & (weights > 0), axis=1)
    face_mask = active[F].any(axis=1)
    z_center = V[F].mean(axis=1)[:, 2]
    face_mask &= z_center <= top_rel
    count, labels = face_components([tuple(f) for f in F[face_mask]])
    if count != 1:
        # The bone-weight mask can include a tiny disconnected weight island.
        sizes = Counter(labels)
        largest = max(sizes, key=sizes.get)
        labels = np.asarray(labels)
        face_mask = face_mask.copy()
        selected_original = np.where(face_mask)[0]
        face_mask[selected_original[labels != largest]] = False
    selected_faces = F[face_mask]
    used = np.unique(selected_faces)
    remap = {int(old): i for i, old in enumerate(used)}
    vertices = V[used].copy()
    faces = np.array([[remap[int(x)] for x in face] for face in selected_faces], dtype=np.int64)
    loops, boundary, lengths = boundary_loops(vertices, faces)
    return {
        "vertices": vertices,
        "faces": faces,
        "bone_ids": [names[i] for i in ids],
        "selected_vertex_count": int(len(vertices)),
        "selected_face_count": int(len(faces)),
        "boundary_edges": len(boundary),
        "boundary_loops": loops,
        "boundary_loop_lengths": lengths,
        "top_z_rel_m": float(vertices[:, 2].max()),
        "z_min_m": float(vertices[:, 2].min()),
        "x_range_m": [float(vertices[:, 0].min()), float(vertices[:, 0].max())],
        "y_range_m": [float(vertices[:, 1].min()), float(vertices[:, 1].max())],
        "z_range_m": [float(vertices[:, 2].min()), float(vertices[:, 2].max())],
    }


def section_loft(
    source_v,
    source_f,
    z0,
    z1,
    ring_count,
    angular=ANGULAR_SEGMENTS,
    radial_offset=0.0,
    low_sigma=0.85,
    high_sigma=0.75,
    low_dilation=2,
    high_dilation=1,
    vertical_blend=0.15,
):
    """Build a closed-bottom/open-top outer envelope from horizontal slices.

    The ray-based outer radius merges separate toe islands.  It is an
    equivalent dilation for narrow toe webs, where per-vertex normal offset
    can cross the opposite wall of a web.
    """
    tri = triangles_of(source_f)
    zs = np.linspace(z0, z1, ring_count)
    used_z, centers, rxs, rys = [], [], [], []
    last_center = None
    last_radii = None
    for z in zs:
        segments = section_segments(source_v, tri, float(z))
        if len(segments) < 2:
            if last_center is None:
                continue
            center = last_center
            rx, ry = last_radii
        else:
            pts = segments.reshape(-1, 2)
            # Bounding-box center is stable under uneven toe/heel tessellation;
            # vertex-mean centers can jump when a horizontal slice leaves the
            # heel or toe and bias the loft into the body.
            center = 0.5 * (pts.min(axis=0) + pts.max(axis=0))
            rx = 0.5 * (pts[:, 0].max() - pts[:, 0].min())
            ry = 0.5 * (pts[:, 1].max() - pts[:, 1].min())
            if last_center is not None:
                center = (1.0 - vertical_blend) * center + vertical_blend * last_center
                rx = (1.0 - vertical_blend) * rx + vertical_blend * last_radii[0]
                ry = (1.0 - vertical_blend) * ry + vertical_blend * last_radii[1]
            last_center = center
            last_radii = (rx, ry)
        used_z.append(float(z))
        centers.append(center)
        rxs.append(rx)
        rys.append(ry)

    if len(used_z) < 12:
        raise RuntimeError(f"too few section rings: {len(used_z)}")

    # A narrow toe/heel web can shrink between two sampled heights.  Taking
    # the local vertical maximum prevents a connecting quad from cutting
    # through the body; this is the vertical equivalent of the angular
    # circular dilation in the older ray sampler.
    def vertical_max(arr, window=3):
        padded = np.pad(arr, (window // 2, window // 2), mode="edge")
        return np.array([padded[i:i + window].max() for i in range(len(arr))])

    rxs = vertical_max(np.asarray(rxs, dtype=float))
    rys = vertical_max(np.asarray(rys, dtype=float))

    theta = np.linspace(0.0, 2.0 * math.pi, angular, endpoint=False)
    rings = []
    for i, z in enumerate(used_z):
        center = centers[i]
        rx = rxs[i] + radial_offset
        ry = rys[i] + radial_offset
        # A mild superellipse gives a broad forefoot/toe envelope and a
        # flatter sole-side transition without preserving five toe lobes.
        exponent = 2.35 if z < 0.075 else 2.05
        power = 2.0 / exponent
        cx = rx * np.sign(np.cos(theta)) * np.abs(np.cos(theta)) ** power
        cy = ry * np.sign(np.sin(theta)) * np.abs(np.sin(theta)) ** power
        xy = center[None, :] + np.column_stack([cx, cy])
        rings.append(np.column_stack([xy, np.full(angular, float(z))]))
    vertices = np.concatenate(rings, axis=0)
    faces = [tuple(x) for x in rings_to_quads(len(rings), angular)]
    faces.append(tuple(reversed(range(angular))))
    return vertices, faces, {
        "z_levels_m": used_z,
        "ring_count": len(rings),
        "angular_segments": angular,
    }


def naive_normal_offset_report(body_v, body_f, region_v, region_f):
    """Diagnostic only: demonstrate why toe-web normal offset is insufficient."""
    bm = bmesh.new()
    bm.from_mesh(_mesh_from_arrays("sock_source", region_v, region_f))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    body_tree = BVHTree.FromPolygons(
        [tuple(x) for x in body_v], triangles_of(body_f).tolist(), all_triangles=True)
    for _ in range(12):
        bm.normal_update()
        for vert in bm.verts:
            loc, normal, _, _ = body_tree.find_nearest(vert.co)
            if loc is not None:
                signed = (vert.co - loc).dot(normal)
                if signed < SOCK_OFFSET_M:
                    vert.co = loc + normal * SOCK_OFFSET_M
    bm.verts.index_update()
    sv = np.array([v.co[:] for v in bm.verts])
    sf = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    coll = collision_and_gap(sv, sf, body_v, body_f)
    return {"triangle_intersections": coll["triangle_intersections"],
            "inside_vertices": coll["inside_vertices"],
            "signed_gap_min_mm": coll["signed_gap_min_mm"]}


def radial_envelope_grid(source_v, source_f, z0, z1, count=96, angular=ANGULAR_SEGMENTS):
    tri = triangles_of(source_f)
    zs = np.linspace(z0, z1, count)
    centers = np.zeros((count, 2))
    radii = np.zeros((count, angular))
    valid = np.zeros(count, dtype=bool)
    last_c = None
    last_r = None
    for i, z in enumerate(zs):
        segments = section_segments(source_v, tri, float(z))
        if len(segments) < 2:
            if last_c is not None:
                centers[i] = last_c
                radii[i] = last_r
                valid[i] = True
            continue
        pts = segments.reshape(-1, 2)
        c = 0.5 * (pts.min(axis=0) + pts.max(axis=0))
        sigma = 0.85 if z < 0.055 else 0.75
        dilation = 2 if z < 0.055 else 1
        r = sample_outer_radii(segments, c, angular, sigma, dilation)
        if last_r is not None:
            r = 0.85 * r + 0.15 * last_r
        centers[i], radii[i] = c, r
        last_c, last_r = c, r
        valid[i] = True
    if not np.all(valid):
        raise RuntimeError(f"incomplete radial grid at z={z0}..{z1}: {valid.sum()}/{count}")
    return zs, centers, radii


def project_to_radial_envelope(vertices, grid, offset_m, z_lift_m):
    zs, centers, radii = grid
    n = ANGULAR_SEGMENTS
    out = np.asarray(vertices, dtype=float).copy()
    for k, p in enumerate(vertices):
        z = float(np.clip(p[2], zs[0], zs[-1]))
        i = int(np.clip(np.searchsorted(zs, z, side="right") - 1, 0, len(zs) - 2))
        t = (z - zs[i]) / max(1e-12, zs[i + 1] - zs[i])
        c = (1 - t) * centers[i] + t * centers[i + 1]
        r = (1 - t) * radii[i] + t * radii[i + 1]
        theta = math.atan2(p[1] - c[1], p[0] - c[0]) % (2 * math.pi)
        u = theta / (2 * math.pi) * n
        j = int(math.floor(u)) % n
        f = u - math.floor(u)
        r_ang = (1 - f) * r[j] + f * r[(j + 1) % n]
        rr = r_ang + offset_m
        out[k, 0] = c[0] + rr * math.cos(theta)
        out[k, 1] = c[1] + rr * math.sin(theta)
        out[k, 2] = p[2] + z_lift_m
    return out


def make_sock(body_v, body_f, region_v, region_f):
    naive = naive_normal_offset_report(body_v, body_f, region_v, region_f)
    # Dense horizontal convex-envelope loft.  Toe webs are narrow concave gaps;
    # the outer section intentionally fills them, which is an equivalent
    # dilation for a sock shell rather than per-vertex normal offset.
    vertices, faces, loft = section_loft(
        region_v, region_f, 0.004, SOCK_LOFT_TOP_M, 96,
        radial_offset=SOCK_OFFSET_M, low_sigma=0.65, high_sigma=0.55,
        low_dilation=2, high_dilation=1, vertical_blend=0.0)
    vertices, collision_info, self_info = relax_envelope(
        vertices, faces, body_v, body_f,
        collision_iterations=32, self_iterations=18, rounds=3)
    quality = mesh_quality(vertices, faces)
    clearance = collision_and_gap(vertices, faces, body_v, body_f)
    if clearance["triangle_intersections"] or clearance["inside_vertices"]:
        raise RuntimeError(f"sock body collision not repaired: {clearance}")
    if quality["self_intersection_pairs"]:
        raise RuntimeError(f"sock self intersection not repaired: {quality}")
    return vertices, faces, {
        "quality": quality,
        "clearance": clearance,
        "loft": loft,
        "method": "dense horizontal outer-envelope loft; five-toe webs merged and sole lifted; local edge-crossing and self-fold relaxation",
        "collision_repair": collision_info,
        "self_repair": self_info,
        "offset_target_m": SOCK_OFFSET_M,
        "bottom_lift_m": 0.004,
        "sock_thickness_assumed_m": SOCK_THICKNESS_ASSUMED_M,
        "naive_vertex_normal_offset_diagnostic": naive,
    }


def section_ring(sock_v, sock_tri, z, angular=ANGULAR_SEGMENTS):
    segments = section_segments(sock_v, sock_tri, z)
    if len(segments) < 2:
        return None
    pts = segments.reshape(-1, 2)
    center = np.mean(pts, axis=0)
    sigma = 2.1 if z < 0.055 else 1.25
    radii = sample_outer_radii(segments, center, angular, sigma)
    return center, radii


def build_last(sock_v, sock_f, heel_lift_m=0.0, top_z=LAST_Z1_M,
               target_v=None, target_f=None):
    if target_v is None:
        target_v, target_f = sock_v, sock_f
    vertices, faces, loft = section_loft(
        sock_v, sock_f, LAST_Z0_M, top_z, LAST_RINGS,
        radial_offset=LAST_ROOM_M, low_sigma=0.8, high_sigma=0.7,
        low_dilation=2, high_dilation=1, vertical_blend=0.15)
    used_z = loft["z_levels_m"]
    pre_pitch = vertices.copy()

    centers = face_centers(vertices, faces)
    zone = np.where((np.arange(len(faces)) == len(faces) - 1) | (centers[:, 2] < 0.014), 1, 0)

    y_toe, y_heel = float(sock_v[:, 1].max()), float(sock_v[:, 1].min())
    y_ball = y_toe - 0.070
    pitch_deg = -math.degrees(math.atan(heel_lift_m / max(0.1, y_toe - y_heel)))
    if heel_lift_m:
        vertices = pitch_transform(vertices, pitch_deg, y_ball, 0.0)

    inside_target_f = cap_top_ring_faces(target_v, target_f)
    vertices, collision_info, self_info = relax_envelope(
        vertices, faces, target_v, target_f, inside_target_f,
        collision_iterations=32, self_iterations=16, rounds=3)
    quality = mesh_quality(vertices, faces)
    clearance = collision_and_gap(
        vertices, faces, target_v, target_f, inside_other_faces=inside_target_f)
    if clearance["triangle_intersections"] or clearance["inside_vertices"]:
        raise RuntimeError(f"last-sock collision not repaired: {clearance}")
    if quality["self_intersection_pairs"]:
        raise RuntimeError(f"last self intersection not repaired: {quality}")
    # The open top is expected; all other topology must be clean.
    dimensions = {
        "length_m": float(np.ptp(vertices[:, 1])),
        "width_m": float(np.ptp(vertices[:, 0])),
        "height_m": float(np.ptp(vertices[:, 2])),
        "bbox_min_m": vertices.min(axis=0).tolist(),
        "bbox_max_m": vertices.max(axis=0).tolist(),
    }
    # Perimeters before pitch are more anatomically interpretable.
    ball_idx = int(np.argmin(abs(np.array(used_z) - 0.035)))
    ankle_idx = int(np.argmin(abs(np.array(used_z) - 0.105)))
    dimensions["ball_perimeter_m"] = perimeter(pre_pitch[ball_idx * ANGULAR_SEGMENTS:(ball_idx + 1) * ANGULAR_SEGMENTS, :2])
    dimensions["ankle_perimeter_m"] = perimeter(pre_pitch[ankle_idx * ANGULAR_SEGMENTS:(ankle_idx + 1) * ANGULAR_SEGMENTS, :2])
    return {
        "vertices": vertices,
        "faces": faces,
        "face_zones": zone,
        "quality": quality,
        "clearance": clearance,
        "collision_repair": collision_info,
        "self_repair": self_info,
        "dimensions": dimensions,
        "parameters": {
            "angular_segments": ANGULAR_SEGMENTS,
            "ring_count": len(used_z),
            "z0_m": LAST_Z0_M,
            "z1_m": top_z,
            "sock_room_m": LAST_ROOM_M,
            "heel_lift_m": heel_lift_m,
            "pitch_deg": pitch_deg,
            "y_ball_m": y_ball,
            "y_toe_m": y_toe,
            "y_heel_m": y_heel,
        },
    }


def cut_collar(last, back_z, front_z, y_toe, y_heel):
    v, f = last["vertices"], last["faces"]
    centers = face_centers(v, f)
    # Exclude the bottom ngon/cap and keep side quads below the curved collar.
    keep = []
    for i, face in enumerate(f):
        if len(face) != 4:
            continue
        y = float(centers[i, 1])
        u = float(heel_weight(np.array([y]), y_toe, y_heel)[0])
        collar = front_z + (back_z - front_z) * u
        if centers[i, 2] <= collar + 1e-7:
            keep.append(i)
    keep_f = [f[i] for i in keep]
    used = np.unique(keep_f)
    remap = {int(old): i for i, old in enumerate(used)}
    nv = v[used]
    nf = np.array([[remap[int(x)] for x in face] for face in keep_f], dtype=np.int64)
    return nv, nf


def solidify_wall(vertices, faces, thickness=WALL_M):
    ob = make_object("tmp_upper", vertices, faces)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    mod = ob.modifiers.new("Wall", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_even_offset = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    me = ob.data
    nv = np.array([v.co[:] for v in me.vertices], dtype=float)
    nf = np.array([list(p.vertices) for p in me.polygons], dtype=np.int64)
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    return nv, nf


def convex_hull_2d(points):
    """Monotonic-chain convex hull; sole outline must not self-fold."""
    pts = sorted({(float(x), float(y)) for x, y in np.asarray(points)})
    if len(pts) <= 2:
        return np.asarray(pts, dtype=float)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)
    return np.asarray(lower[:-1] + upper[:-1], dtype=float)


def make_sole(sock_v, outline_xy, y_toe, y_heel, heel_lift_m, assembly_shift):
    xy = convex_hull_2d(outline_xy)
    center = xy.mean(axis=0)
    directions = xy - center
    lengths = np.linalg.norm(directions, axis=1)
    directions /= np.maximum(lengths[:, None], 1e-9)
    xy = xy + SOLE_EXPAND_M * directions
    y = xy[:, 1]
    sock_lower_z = lower_envelope(sock_v[:, 1], sock_v[:, 2], y)
    # Keep a 2 mm assembly clearance under the sock; the wedge is an upper
    # bound, not a top that can penetrate the lifted heel.
    sock_clearance_z = sock_lower_z - 0.002
    u = heel_weight(y, y_toe, y_heel)
    wedge_z = 0.008 + heel_lift_m * u
    top_z = np.minimum(sock_clearance_z, wedge_z)
    top_z = np.maximum(top_z, 0.004)
    n = len(xy)
    vertices = np.concatenate([
        np.column_stack([xy, top_z]),
        np.column_stack([xy, np.zeros(n)]),
        np.array([[center[0], center[1], float(np.mean(top_z))]]),
    ], axis=0)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
        faces.append((i, j, 2 * n))
    faces.append(tuple(reversed(range(n, 2 * n))))
    quality = mesh_quality(vertices, faces)
    return vertices, faces, {
        "quality": quality,
        "outline_points": n,
        "top_z_min_m": float(top_z.min()),
        "top_z_max_m": float(top_z.max()),
        "heel_top_z_m": float(np.max(top_z[y >= y_heel + 0.035]) if np.any(y >= y_heel + 0.035) else top_z.max()),
        "front_top_z_m": float(np.min(top_z[y <= y_toe - 0.05]) if np.any(y <= y_toe - 0.05) else top_z.min()),
    }


def evaluate_boot_style(name, last, sock_v, sock_f, y_toe, y_heel, back_z, front_z, heel_lift):
    v0, f0 = cut_collar(last, back_z, front_z, y_toe, y_heel)
    base_quality = mesh_quality(v0, f0)
    v, f = solidify_wall(v0, f0)
    inside_sock_f = cap_top_ring_faces(sock_v, sock_f)
    v, repair_info, self_info = relax_envelope(
        v, f, sock_v, sock_f, inside_sock_f,
        collision_iterations=24, self_iterations=20, rounds=4)
    wall_quality = mesh_quality(v, f)
    collision = collision_and_gap(
        v, f, sock_v, sock_f, inside_other_faces=inside_sock_f)
    if collision["triangle_intersections"] or collision["inside_vertices"]:
        raise RuntimeError(f"upper-sock collision not repaired: {collision}")
    if wall_quality["self_intersection_pairs"]:
        raise RuntimeError(f"upper self intersection not repaired: {wall_quality}")
    return {
        "name": name,
        "collar_back_z_m": back_z,
        "collar_front_z_m": front_z,
        "base_quality": base_quality,
        "wall_quality": wall_quality,
        "collision_repair": repair_info,
        "self_repair": self_info,
        "sock_collision": collision,
        "vertices": v,
        "faces": f,
    }


def run_side(data, phenotype, side, out_dir, save_blend=False):
    names = data["bone_labels"].tolist()
    weights = data["vertex_bone_weights"]
    indices = data["vertex_bone_indices"]
    raw_v = data[f"{phenotype}_rest_vertices"]
    faces = data["faces"]
    ground = float(raw_v[:, 2].min())
    V = raw_v.copy()
    V[:, 2] -= ground

    region = select_foot_region(V, faces, names, weights, indices, side)
    region_v, region_f = region["vertices"], region["faces"]
    x_mid = 0.5 * (region_v[:, 0].min() + region_v[:, 0].max())
    V[:, 0] -= x_mid
    region_v[:, 0] -= x_mid

    sock_v, sock_f, sock_report = make_sock(V, faces, region_v, region_f)
    # Dimensions are measured after the rigid lateral centering.
    foot_dims = {
        "length_m": float(np.ptp(region_v[:, 1])),
        "width_m": float(np.ptp(region_v[:, 0])),
        "height_m": float(np.ptp(region_v[:, 2])),
        "sock_top_z_m": float(sock_v[:, 2].max()),
    }

    y_toe = float(sock_v[:, 1].max())
    y_heel = float(sock_v[:, 1].min())
    y_ball = y_toe - 0.070
    last_flat = build_last(sock_v, sock_f, 0.0)
    heel_pitch_deg = -math.degrees(math.atan(HEEL_LIFT_M / max(0.1, y_toe - y_heel)))
    heel_sock_pre = pitch_transform(sock_v, heel_pitch_deg, y_ball, 0.0)
    last_heel = build_last(
        sock_v, sock_f, HEEL_LIFT_M, target_v=heel_sock_pre, target_f=sock_f)

    # Assembly rigid lift/pitch.  Flat assembly keeps the anatomical sole at
    # ground; the outsole is generated below the lifted sock.
    sock_shift = SOLE_THICK_M - float(np.min(sock_v[:, 2]))
    sock_asm = sock_v.copy()
    sock_asm[:, 2] += sock_shift
    last_asm_v = last_flat["vertices"].copy()
    last_asm_v[:, 2] += sock_shift

    sock_closed_f = cap_top_ring_faces(sock_asm, sock_f)
    sole_v, sole_f, sole_report = make_sole(
        sock_asm, last_asm_v[:ANGULAR_SEGMENTS, :2], y_toe, y_heel, 0.0, sock_shift)
    sole_report["sock_collision"] = collision_and_gap(
        sole_v, sole_f, sock_asm, sock_f, inside_other_faces=sock_closed_f)

    styles = {}
    for name, back, front in (
        ("short_boot", 0.150, 0.092),
        ("low_loafer", 0.082, 0.058),
    ):
        # Cut in pre-lift coordinates, then lift the resulting wall shell.
        style = evaluate_boot_style(name, last_flat, sock_v, sock_f, y_toe, y_heel, back, front, 0.0)
        style["vertices"][:, 2] += sock_shift
        style["assembly_collision"] = collision_and_gap(
            style["vertices"], style["faces"], sock_asm, sock_f,
            inside_other_faces=sock_closed_f)
        styles[name] = {k: v for k, v in style.items() if k not in ("vertices", "faces")}

    heel_style = None
    if side == "R":
        heel_shift = SOLE_THICK_M - float(np.min(last_heel["vertices"][:, 2]))
        heel_sock_pre = pitch_transform(
            sock_v, last_heel["parameters"]["pitch_deg"], y_ball, 0.0)
        heel_sock = heel_sock_pre.copy()
        heel_sock[:, 2] += heel_shift
        heel_last_v = last_heel["vertices"].copy()
        heel_last_v[:, 2] += heel_shift
        heel_closed_f = cap_top_ring_faces(heel_sock, sock_f)
        heel_sole_v, heel_sole_f, heel_sole_report = make_sole(
            heel_sock, heel_last_v[:ANGULAR_SEGMENTS, :2], y_toe, y_heel, HEEL_LIFT_M, heel_shift)
        heel_sole_report["sock_collision"] = collision_and_gap(
            heel_sole_v, heel_sole_f, heel_sock, sock_f,
            inside_other_faces=heel_closed_f)
        heel_style = evaluate_boot_style(
            "heel_short_boot", last_heel, heel_sock_pre, sock_f,
            y_toe, y_heel, 0.150, 0.092, HEEL_LIFT_M)
        heel_style["vertices"][:, 2] += heel_shift
        heel_style["assembly_collision"] = collision_and_gap(
            heel_style["vertices"], heel_style["faces"], heel_sock, sock_f,
            inside_other_faces=heel_closed_f)

    report = {
        "phenotype": phenotype,
        "side": side,
        "ground_z_before_alignment_m": ground,
        "x_center_removed_m": x_mid,
        "extraction": {k: v for k, v in region.items() if k not in ("vertices", "faces")},
        "foot_dimensions": foot_dims,
        "sock": sock_report,
        "last_flat": {k: v for k, v in last_flat.items() if k not in ("vertices", "faces", "face_zones")},
        "last_heel40": {k: v for k, v in last_heel.items() if k not in ("vertices", "faces", "face_zones")},
        "sole": sole_report,
        "styles": styles,
        "heel_assembly": {
            "sole": heel_sole_report,
            "upper": {k: v for k, v in heel_style.items() if k not in ("vertices", "faces")},
        } if heel_style else None,
    }

    if save_blend:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        make_object("Anny_FootRegion", region_v, region_f, (0.72, 0.55, 0.48))
        make_object("Sock_RealDerivative", sock_asm, sock_f, (0.92, 0.90, 0.84))
        make_object("Last_Flat_Control", last_asm_v, last_flat["faces"], (0.78, 0.72, 0.62))
        # Recreate upper mesh from retained temporary data via a fresh cut.
        upper_v, upper_f = cut_collar(last_flat, 0.150, 0.092, y_toe, y_heel)
        upper_v, upper_f = solidify_wall(upper_v, upper_f)
        upper_v[:, 2] += sock_shift
        make_object("Boot_Short_Upper", upper_v, upper_f, (0.30, 0.18, 0.12))
        make_object("Boot_Sole", sole_v, sole_f, (0.08, 0.07, 0.06))
        blend_path = out_dir / f"{phenotype}-{side}-assembly.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        report["blend"] = str(blend_path)

    return report


def symmetry_check(data, phenotype, side_a="R", side_b="L"):
    # Extraction independently centers each side; compare left to mirrored right.
    names = data["bone_labels"].tolist()
    weights = data["vertex_bone_weights"]
    indices = data["vertex_bone_indices"]
    V = data[f"{phenotype}_rest_vertices"]
    V = V.copy()
    V[:, 2] -= V[:, 2].min()

    def centered(side):
        r = select_foot_region(V, data["faces"], names, weights, indices, side)
        xmid = 0.5 * (r["vertices"][:, 0].min() + r["vertices"][:, 0].max())
        x = r["vertices"][:, 0] - xmid
        return np.column_stack([x, r["vertices"][:, 1], r["vertices"][:, 2]])

    right, left = centered(side_a), centered(side_b)
    left_mirror = left.copy()
    left_mirror[:, 0] *= -1
    kd = KDTree(len(right))
    for i, p in enumerate(right):
        kd.insert(Vector(p), i)
    kd.balance()
    distances = []
    for p in left_mirror:
        _, _, d = kd.find(Vector(p))
        distances.append(d)
    arr = np.asarray(distances)
    return {
        "right_vertices": len(right),
        "left_vertices": len(left),
        "chamfer_mean_mm": float(arr.mean() * 1000),
        "chamfer_p95_mm": float(np.percentile(arr, 95) * 1000),
        "chamfer_max_mm": float(arr.max() * 1000),
        "right_bbox_m": [right.min(0).tolist(), right.max(0).tolist()],
        "left_mirrored_bbox_m": [left_mirror.min(0).tolist(), left_mirror.max(0).tolist()],
    }


def legacy_reference():
    return {
        "source": "courses/sock-loop/EXPERIMENTS.md and courses/sock-loop/baseline.json",
        "measurement_kind": "documented_legacy_not_rerun_in_this_script",
        "route_c_simplified_leg_derived_sock": {
            "base_vertices": 865,
            "base_faces": 848,
            "quad_faces": 848,
            "evaluated_triangles_subsurf1": 1696,
            "nonmanifold_edges": 0,
            "boundary_edges": 32,
            "static_body_intersection": "reported as 0 penetration vertices; exact triangle predicate not recorded",
            "normal_offset_m": 0.0015,
        },
        "route_b_boot": {
            "base_vertices": 456,
            "base_faces": 426,
            "quad_faces": 416,
            "ngon_faces": 2,
            "evaluated_triangles": 7180,
            "nonmanifold_edges": 0,
            "boundary_edges": 32,
            "self_intersections_after_modifiers": 0,
            "documented_total_foot_length_m": 0.220,
            "baseline_heel_block_height_m": 0.022,
            "documented_measured_heel_height_m": 0.038,
            "shaft_top_z_short_m": 0.200,
        },
        "baseline_foot_length_m": 0.220,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--extra", type=Path)
    ap.add_argument("--out", type=Path, default=Path("build/foot-last"))
    ap.add_argument("--save-blend", action="store_true")
    ap.add_argument("--phenotypes", default="neutral,weight_med,weight080")
    ap.add_argument("--sides", default="R,L")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    args.out.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    started = time.time()
    reference_path = args.reference.resolve()
    data = np.load(reference_path, allow_pickle=False)
    phenotypes = [("neutral", reference_path), ("weight_med", reference_path)]
    if args.extra:
        extra_path = args.extra.resolve()
        extra_data = np.load(extra_path, allow_pickle=False)
        # The third NPZ contains common topology and its own rest vertices.
        data = extra_data
        phenotypes.append(("weight080", extra_path))

    report = {
        "schema": 1,
        "experiment": "Anny real body foot -> reusable last -> sock/boot assembly",
        "generated_at_unix": time.time(),
        "elapsed_s": None,
        "reference_sha256": hashlib.sha256(reference_path.read_bytes()).hexdigest(),
        "extra_sha256": hashlib.sha256(args.extra.read_bytes()).hexdigest() if args.extra else None,
        "parameters": {
            "sock_offset_m": SOCK_OFFSET_M,
            "sock_top_face_center_rel_m": SOCK_TOP_REL_M,
            "sock_thickness_assumed_m": SOCK_THICKNESS_ASSUMED_M,
            "last_inner_room_m": INNER_SPACE_ASSUMED_M,
            "last_outer_room_from_sock_m": LAST_ROOM_M,
            "upper_wall_m": WALL_M,
            "sole_expand_m": SOLE_EXPAND_M,
            "heel_lift_m": HEEL_LIFT_M,
            "angular_segments": ANGULAR_SEGMENTS,
            "last_rings": LAST_RINGS,
        },
        "phenotypes": {},
        "left_right_symmetry": {},
        "legacy_reference": legacy_reference(),
        "engine_gaps": [
            "无外部网格导入：课程首步不能直接加载 Anny NPZ/OBJ，本实验全部在引擎外完成。",
            "无区域框选：无法在课程内按骨权重/空间区域一次选中脚腿面，只能由独立脚本选择。",
            "无法线偏移/最近表面投影：Alt+S 类偏移和防穿修复未进入 engine/。",
            "无顶点权重蒙皮：本实验只验证静止几何；脚踝弯曲和走路形变未由骨架驱动。",
        ],
        "reuse_migration": {
            "method": "按骨权重/区域切出真实表面 -> 水平截面 -> 外轮廓射线采样/多趾合并 -> 循环高斯平滑 -> 偏移与封口/开口 -> 分区与参数化 pitch/鞋口裁切",
            "gloves": "以手掌/手指骨权重切出区域，截面沿手掌到指根/指端路径而非固定 Z，五指包络可作为基础控制壳。",
            "cuffs": "以腕/踝或裤口截面环为起点，复用径向采样、环桥接、开口边界和壁厚 Solidify。",
            "pants": "沿腿长路径做移动截面，增加膝/踝角度参数；截面中心和宽度来自真实体型。",
            "hats": "沿头围水平截面与头顶收缩环生成，复用平滑/偏移/封口；帽檐可由独立轮廓环挤出。",
        },
    }

    selected_phenotypes = set(args.phenotypes.split(","))
    selected_sides = set(args.sides.split(","))
    for phenotype, path in phenotypes:
        if phenotype not in selected_phenotypes:
            continue
        if phenotype == "weight080":
            pdata = data
        else:
            pdata = np.load(path, allow_pickle=False)
        report["phenotypes"][phenotype] = {}
        for side in ("R", "L"):
            if side not in selected_sides:
                continue
            print(f"RUN {phenotype} {side}", flush=True)
            report["phenotypes"][phenotype][side] = run_side(
                pdata, phenotype, side, args.out,
                save_blend=(args.save_blend and phenotype == "neutral" and side == "R"))
        if {"R", "L"} <= selected_sides:
            report["left_right_symmetry"][phenotype] = symmetry_check(pdata, phenotype)

    report["elapsed_s"] = round(time.time() - started, 2)
    out_json = args.out / "foot_last_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=numpy_json) + "\n")
    print("FOOT_LAST_REPORT", out_json, flush=True)

    # Remove large in-memory mesh arrays before serialization already done via
    # default serializer would be huge; strip private arrays after write.
    return report


if __name__ == "__main__":
    main()
