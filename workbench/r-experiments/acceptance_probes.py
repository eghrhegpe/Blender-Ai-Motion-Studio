# -*- coding: utf-8 -*-
"""Blender-side acceptance probes shared by R-round candidate routes.

Runs *inside* Blender (``blender -b -P ...``); pure stdlib + bpy/bmesh/numpy.
Every number written by these helpers is measured on the actual mesh, never
typed by hand.  The output shapes feed ``r-acceptance/v1`` JSON documents
(see docs/ROADMAP-R-EXPERIMENTS.md section 4).
"""
from __future__ import annotations

import math
import time
from collections import defaultdict

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


# ---------------------------------------------------------------------------
# topology
# ---------------------------------------------------------------------------
def topology_metrics(obj):
    """Base mesh topology (bmesh) + evaluated (modifier-applied) metrics."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    base = dict(
        verts=len(bm.verts),
        faces=len(bm.faces),
        tris=sum(1 for f in bm.faces if len(f.verts) == 3),
        quads=sum(1 for f in bm.faces if len(f.verts) == 4),
        ngons=sum(1 for f in bm.faces if len(f.verts) > 4),
        nonmanifold_edges=sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary),
        boundary_edges=sum(1 for e in bm.edges if e.is_boundary),
        degenerate_faces=sum(1 for f in bm.faces if f.calc_area() < 1e-10),
        loose_verts=sum(1 for v in bm.verts if not v.link_edges),
    )
    base["quad_ratio"] = round(base["quads"] / base["faces"], 6) if base["faces"] else None
    base["tri_ratio"] = round((base["tris"] + 2 * base["ngons"]) / base["faces"], 6) if base["faces"] else None
    bm.free()

    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
    bm2 = bmesh.new()
    bm2.from_mesh(me)
    bm2.normal_update()
    tree = BVHTree.FromBMesh(bm2)
    pairs = tree.overlap(tree)
    seen = set()
    for a, b in pairs:
        if a != b:
            seen.add((min(a, b), max(a, b)))
    cos = [obj.matrix_world @ v.co for v in bm2.verts]
    ev = dict(
        tris=sum(len(f.verts) - 2 for f in bm2.faces),
        self_intersection_pairs=len(seen),
        bbox_min=[round(min(c[i] for c in cos), 4) for i in range(3)],
        bbox_max=[round(max(c[i] for c in cos), 4) for i in range(3)],
        volume_m3=round(bm2.calc_volume(signed=False), 8),
    )
    bm2.free()
    bpy.data.meshes.remove(me)
    return dict(
        base=base,
        evaluated=ev,
        modifiers=[m.type for m in obj.modifiers],
        materials=[s.name if s else None for s in obj.material_slots],
    )


# ---------------------------------------------------------------------------
# UV (existing active UV layer, no re-unwrap)
# ---------------------------------------------------------------------------
def _poly_uv_triangles(me, uv_layer):
    """Yield (mesh_poly_index, [(u,v) x3], 3d_area, signed_uv_area) fan triangles."""
    uv = uv_layer.data
    out = []
    for poly in me.polygons:
        ls = poly.loop_start
        n = poly.loop_total
        p3 = [me.vertices[me.loops[ls + k].vertex_index].co for k in range(n)]
        p2 = [tuple(uv[ls + k].uv) for k in range(n)]
        for k in range(1, n - 1):
            a3, b3, c3 = p3[0], p3[k], p3[k + 1]
            area3 = 0.5 * (b3 - a3).cross(c3 - a3).length
            a2, b2, c2 = p2[0], p2[k], p2[k + 1]
            signed2 = 0.5 * ((b2[0] - a2[0]) * (c2[1] - a2[1]) - (c2[0] - a2[0]) * (b2[1] - a2[1]))
            out.append((poly.index, (a2, b2, c2), area3, signed2))
    return out


def uv_metrics(obj, resolution=2048, raster=512):
    """Measure the mesh's *existing* UV layer.

    Fields: islands, uv_area, coverage, overlap_area_ratio, flipped_fraction,
    stretch_p5/p95, density_px_per_m (median / p5 / p95 at ``resolution``).
    """
    me = obj.data
    if not me.uv_layers:
        return {"uv_layer": None, "note": "mesh has no UV layer"}
    uv_layer = me.uv_layers.active
    tris = _poly_uv_triangles(me, uv_layer)
    if not tris:
        return {"uv_layer": uv_layer.name, "note": "no polygons"}

    # --- islands: union-find over polygons joined across edges with equal UVs
    parent = list(range(len(me.polygons)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    edge_map = defaultdict(list)
    uv = uv_layer.data
    for poly in me.polygons:
        ls = poly.loop_start
        n = poly.loop_total
        for k in range(n):
            v1 = me.loops[ls + k].vertex_index
            v2 = me.loops[ls + (k + 1) % n].vertex_index
            u1 = tuple(uv[ls + k].uv)
            u2 = tuple(uv[ls + (k + 1) % n].uv)
            key = (min(v1, v2), max(v1, v2))
            if v1 == key[0]:
                edge_map[key].append((poly.index, u1, u2))
            else:
                edge_map[key].append((poly.index, u2, u1))
    tol = 1e-6
    for entries in edge_map.values():
        if len(entries) < 2:
            continue
        p0, a0, b0 = entries[0]
        for p1, a1, b1 in entries[1:]:
            if (abs(a0[0] - a1[0]) <= tol and abs(a0[1] - a1[1]) <= tol
                    and abs(b0[0] - b1[0]) <= tol and abs(b0[1] - b1[1]) <= tol):
                union(p0, p1)
    islands = len({find(i) for i in range(len(me.polygons))})

    # --- areas, winding, stretch, density
    neg = sum(1 for t in tris if t[3] < 0)
    pos = len(tris) - neg
    flipped = min(neg, pos)  # minority sign = inconsistent winding vs majority
    uv_area_sum = sum(abs(t[3]) for t in tris)
    dens = []
    for _, _, area3, signed2 in tris:
        if area3 <= 1e-14:
            continue
        dens.append(math.sqrt(abs(signed2) * resolution * resolution / area3))
    dens = np.array(dens) if dens else np.array([0.0])
    med = float(np.median(dens))
    stretch = dens / med if med > 0 else np.ones_like(dens)
    stretch_ratio = np.maximum(stretch, 1.0 / np.maximum(stretch, 1e-12))

    # --- raster overlap census (pixel centres)
    cover = np.zeros((raster, raster), dtype=np.uint16)
    for _, (a, b, c), _, _ in tris:
        minx = max(0, int(math.floor(min(a[0], b[0], c[0]) * raster)))
        maxx = min(raster - 1, int(math.floor(max(a[0], b[0], c[0]) * raster)))
        miny = max(0, int(math.floor(min(a[1], b[1], c[1]) * raster)))
        maxy = min(raster - 1, int(math.floor(max(a[1], b[1], c[1]) * raster)))
        if minx > maxx or miny > maxy:
            continue
        xs = (np.arange(minx, maxx + 1) + 0.5) / raster
        ys = (np.arange(miny, maxy + 1) + 0.5) / raster
        gx, gy = np.meshgrid(xs, ys)
        denom = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(denom) < 1e-18:
            continue
        w0 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / denom
        w1 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / denom
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        if inside.any():
            sub = cover[miny:maxy + 1, minx:maxx + 1]
            sub[inside] += 1
    covered = int((cover >= 1).sum())
    overlap = int((cover >= 2).sum())
    return dict(
        uv_layer=uv_layer.name,
        resolution=resolution,
        raster=raster,
        islands=islands,
        uv_triangles=len(tris),
        uv_bbox_area=round(float(
            (max(t[1][0][0] for t in tris) - min(t[1][0][0] for t in tris))
            * (max(t[1][0][1] for t in tris) - min(t[1][0][1] for t in tris))
        ), 6),
        uv_area_sum=round(float(uv_area_sum), 6),
        coverage_ratio=round(covered / float(raster * raster), 6),
        overlap_area_ratio=round(overlap / covered, 8) if covered else 0.0,
        flipped_faces=flipped,
        flipped_fraction=round(flipped / len(tris), 6),
        stretch_p5=round(float(np.percentile(stretch_ratio, 5)), 4),
        stretch_p50=round(float(np.percentile(stretch_ratio, 50)), 4),
        stretch_p95=round(float(np.percentile(stretch_ratio, 95)), 4),
        density_px_per_m_median=round(med, 1),
        density_px_per_m_p5=round(float(np.percentile(dens, 5)), 1),
        density_px_per_m_p95=round(float(np.percentile(dens, 95)), 1),
    )


# ---------------------------------------------------------------------------
# skin weights
# ---------------------------------------------------------------------------
def weight_metrics(obj, arm_obj=None):
    """Skin weights counted over vertex groups that match armature bone names only.

    MPFB/character generators often keep extra *selection/helper* vertex groups
    (``body``, ``Left``, ``helper-hair`` ...); those are not skin weights and are
    excluded here.  ``non_bone_groups`` reports how many were skipped.
    """
    me = obj.data
    n = len(me.vertices)
    bone_names = set()
    if arm_obj is not None and arm_obj.type == "ARMATURE":
        bone_names = {b.name for b in arm_obj.data.bones}
    bone_group_idx = {g.index for g in obj.vertex_groups if g.name in bone_names}
    n_inf = np.zeros(n, dtype=np.int32)
    sums = np.zeros(n, dtype=np.float64)
    for v in me.vertices:
        ws = [g.weight for g in v.groups if g.group in bone_group_idx and g.weight > 1e-6]
        n_inf[v.index] = len(ws)
        sums[v.index] = sum(ws)
    weighted = sums > 1e-6
    bones = len(arm_obj.data.bones) if arm_obj is not None and arm_obj.type == "ARMATURE" else None
    return dict(
        vertex_groups=len(obj.vertex_groups),
        bone_weight_groups=len(bone_group_idx),
        non_bone_groups=len(obj.vertex_groups) - len(bone_group_idx),
        armature_bones=bones,
        armature_modifier=any(m.type == "ARMATURE" for m in obj.modifiers),
        vertices=n,
        unweighted_vertices=int((~weighted).sum()),
        max_influences=int(n_inf.max()) if n else 0,
        mean_influences=round(float(n_inf[weighted].mean()), 3) if weighted.any() else 0.0,
        over4_influences=int((n_inf > 4).sum()),
        over4_fraction=round(float((n_inf > 4).mean()), 4) if n else 0.0,
        weight_sum_min=round(float(sums[weighted].min()), 5) if weighted.any() else 0.0,
        weight_sum_max=round(float(sums[weighted].max()), 5) if weighted.any() else 0.0,
        weight_sum_median=round(float(np.median(sums[weighted])), 5) if weighted.any() else 0.0,
    )


# ---------------------------------------------------------------------------
# pose test: rotate named bones about world X through their heads
# ---------------------------------------------------------------------------
def _rotation_about_head(bone, deg):
    """Armature-space basis rotation of ``deg`` degrees about world X at the bone head."""
    B = bone.matrix_local
    head = B.translation.copy()
    R = Matrix.Rotation(math.radians(deg), 4, "X")
    about = Matrix.Translation(head) @ R @ Matrix.Translation(-head)
    return B.inverted() @ about @ B


def _eval_positions(obj, visible=None):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    bm = bmesh.new()
    bm.from_mesh(me)
    if visible is not None and len(visible) == n:
        hidden = [v for v in bm.verts if not visible[v.index]]
        if hidden:
            bmesh.ops.delete(bm, geom=hidden, context="VERTS")
    bm.verts.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    pairs = tree.overlap(tree)
    seen = set()
    for a, b in pairs:
        if a != b:
            seen.add((min(a, b), max(a, b)))
    bm.free()
    ev.to_mesh_clear()
    return co.reshape(n, 3), len(seen)


def visible_vertex_mask(obj, group_name=None):
    """Boolean mask for vertices kept by an optional mask/selection vertex group."""
    n = len(obj.data.vertices)
    if not group_name:
        return np.ones(n, dtype=bool)
    vg = obj.vertex_groups.get(group_name)
    if vg is None:
        raise KeyError(f"vertex group not found: {group_name}")
    gi = vg.index
    mask = np.zeros(n, dtype=bool)
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group == gi and g.weight > 0.5:
                mask[v.index] = True
    return mask


def pose_metrics(obj, arm_obj, poses, reset=True, visible_group=None):
    """``poses``: {name: {bone_name: degrees_about_world_X}}.

    Optional ``visible_group`` restricts edge/displacement/self-intersection
    statistics to vertices kept by that vertex group (e.g. MPFB ``body``, which
    hides helper geometry).  Edges are taken from the base mesh (ARMATURE-only
    evaluation), so callers must disable non-armature modifiers first.
    """
    assert arm_obj is not None and arm_obj.type == "ARMATURE"
    visible = visible_vertex_mask(obj, visible_group)
    edges = np.empty(len(obj.data.edges) * 2, dtype=np.int32)
    obj.data.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    edges = edges[visible[edges[:, 0]] & visible[edges[:, 1]]]
    rest, rest_self = _eval_positions(obj, visible)
    rest_len = np.linalg.norm(rest[edges[:, 0]] - rest[edges[:, 1]], axis=1)
    keep = rest_len > 1e-9

    out = {
        "visible_group": visible_group,
        "visible_vertices": int(visible.sum()),
        "rest": {"self_intersection_pairs": int(rest_self)},
    }
    for name, spec in poses.items():
        for pb in arm_obj.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        for bone_name, deg in spec.items():
            pb = arm_obj.pose.bones.get(bone_name)
            if pb is None:
                raise KeyError(f"bone not found: {bone_name}")
            pb.matrix_basis = _rotation_about_head(pb.bone, deg)
        bpy.context.view_layer.update()
        posed, self_pairs = _eval_positions(obj, visible)
        disp = np.linalg.norm(posed - rest, axis=1)[visible]
        plen = np.linalg.norm(posed[edges[:, 0]] - posed[edges[:, 1]], axis=1)
        ratio = plen[keep] / rest_len[keep]
        out[name] = dict(
            bones_deg={k: v for k, v in spec.items()},
            max_vertex_displacement_m=round(float(disp.max()), 4),
            moved_vertex_fraction=round(float((disp > 1e-5).mean()), 4),
            edge_stretch_max=round(float(ratio.max()), 4),
            edge_stretch_p99=round(float(np.percentile(ratio, 99)), 4),
            edge_stretch_min=round(float(ratio.min()), 4),
            self_intersection_pairs=int(self_pairs),
        )
    if reset:
        for pb in arm_obj.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
    return out


def timed(fn):
    t0 = time.perf_counter()
    result = fn()
    return result, round(time.perf_counter() - t0, 3)
