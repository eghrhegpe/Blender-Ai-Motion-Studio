# -*- coding: utf-8 -*-
"""Master -> skinned-copy pipeline for deforming hosts (L7 follow-up).

Problem this solves: a Curve asset cannot carry vertex groups
(`VertexGroups.new()` raises on Curve objects), so a folded cuff bound to a bone
rigidly cannot follow a skinned sleeve.  The pipeline keeps the editable Curve as
the **master** and bakes a **skinned mesh copy** for wearing:

  Curve master (editable, hidden)
      -> evaluated mesh (bevel baked, doubles welded)
      -> per-vertex weights transferred from the host garment surface
         (k nearest surface vertices, inverse-distance^2 blend, then Laplacian
          smoothing along the copy's own edges)
      -> Armature modifier (nothing applied, weights stay editable)
      -> worn copy that deforms with the sleeve

Weight transfer is deliberately *independent* of the host topology: we sample the
host surface, not "copy source weights of the same vertices".

Measured result (see docs/COLLAR-KNOWLEDGE.md §8.1): the copy follows the arm
correctly (bbox swings with the pose, 0 unweighted vertices, weight L1 error 0.013
vs the nearest host vertex) but it does **not** fix the cuff's penetration --
rigid vs skinned pair counts differ by <10%.  Skinning is necessary, not
sufficient: a ring fitted to a T-pose puff sleeve is the wrong shape once the arm
drops, so the next step is an offset shell over the sleeve instead of a ring.

Run inside Blender; used by `wear_assets.py`.
"""
from __future__ import annotations
import json
import math

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree


# --------------------------------------------------------------------------- #
# host weight sampling
# --------------------------------------------------------------------------- #
def host_weight_field(host, max_bones=4):
    """World-space vertex positions + per-vertex normalised weight dicts."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = host.evaluated_get(dg)
    me = ev.to_mesh()
    mw = host.matrix_world.copy()
    try:
        names = [g.name for g in host.vertex_groups]
        coords = np.asarray([(mw @ v.co)[:] for v in me.vertices], dtype=float)
        weights = []
        for v in me.vertices:
            ws = [(names[g.group], float(g.weight)) for g in v.groups if g.weight > 1e-6]
            ws.sort(key=lambda t: -t[1])
            ws = ws[:max_bones]
            tot = sum(w for _n, w in ws)
            weights.append({n: w / tot for n, w in ws} if tot > 0 else {})
        return coords, weights
    finally:
        ev.to_mesh_clear()


def transfer_weights(coords_src, weights_src, points, k=4, power=2.0, eps=1e-6):
    """Inverse-distance^power blend of the k nearest host vertices' weight dicts."""
    tree = KDTree(len(coords_src))
    for i, c in enumerate(coords_src):
        tree.insert(Vector(c), i)
    tree.balance()
    out = []
    for p in points:
        hits = tree.find_n(Vector(p), k)
        acc = {}
        for _co, idx, dist in hits:
            w = 1.0 / ((dist * dist) + eps) ** (power * 0.5)
            for bone, bw in weights_src[idx].items():
                acc[bone] = acc.get(bone, 0.0) + bw * w
        tot = sum(acc.values())
        if tot <= 0:
            out.append({})
        else:
            out.append({b: v / tot for b, v in acc.items()})
    return out


def smooth_weights(bm, weights, iterations=2, factor=0.5, max_bones=4):
    """Laplacian smoothing along the copy's own edges (kills speckled weights)."""
    if iterations <= 0:
        return weights
    bm.verts.ensure_lookup_table()
    neigh = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    cur = weights
    for _ in range(iterations):
        nxt = []
        for i, w in enumerate(cur):
            acc = {b: v * (1.0 - factor) for b, v in w.items()}
            nb = neigh[i]
            if nb:
                share = factor / len(nb)
                for j in nb:
                    for b, v in cur[j].items():
                        acc[b] = acc.get(b, 0.0) + v * share
            tot = sum(acc.values())
            if tot > 0:
                items = sorted(((b, v / tot) for b, v in acc.items()), key=lambda t: -t[1])[:max_bones]
                t2 = sum(v for _b, v in items)
                acc = {b: v / t2 for b, v in items}
            nxt.append(acc)
        cur = nxt
    return cur


# --------------------------------------------------------------------------- #
# bake
# --------------------------------------------------------------------------- #
def bake_skinned_copy(master, host, rig, name, coll, *, k=4, smooth_iters=2,
                      weld=1e-6, masters_coll=None):
    """Bake `master` (Curve) into a skinned mesh copy bound to `host`'s weights."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = master.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    me.name = f"{name}_Mesh"
    copy = bpy.data.objects.new(name, me)
    coll.objects.link(copy)
    copy.matrix_world = master.matrix_world.copy()
    bpy.context.view_layer.update()

    # weld the curve-evaluation seam duplicates in world space, then bring back to local
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(copy.matrix_world)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    world_pts = np.asarray([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=float)

    coords_src, weights_src = host_weight_field(host)
    raw = transfer_weights(coords_src, weights_src, world_pts, k=k)
    final = smooth_weights(bm, raw, iterations=smooth_iters)

    bm.to_mesh(me)
    bm.free()
    me.update()

    groups = {}
    for vi, w in enumerate(final):
        for bone, weight in w.items():
            g = groups.get(bone)
            if g is None:
                g = copy.vertex_groups.new(name=bone)
                groups[bone] = g
            g.add([vi], weight, "REPLACE")

    mod = copy.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = False

    copy.parent = rig
    copy.matrix_parent_inverse = rig.matrix_world.inverted()
    copy["mk_master_curve"] = master.name
    copy["mk_weight_source"] = host.name
    copy["mk_weight_method"] = f"k={k} inverse-distance^2 + {smooth_iters} Laplacian smooth"
    copy["mk_skinned_copy"] = True

    master["mk_skinned_copy_of"] = copy.name
    if masters_coll is not None:
        for c in list(master.users_collection):
            if c != masters_coll:
                c.objects.unlink(master)
        if master.name not in masters_coll.objects:
            masters_coll.objects.link(master)
        masters_coll.hide_render = True
        masters_coll.hide_viewport = True

    node_count = len(groups)
    per_vert = [len(w) for w in final]
    info = {
        "copy": copy.name, "master": master.name, "host": host.name,
        "vertices": len(final), "bones_used": node_count,
        "bones": sorted(groups)[:12],
        "mean_bones_per_vertex": round(float(np.mean(per_vert)), 2),
        "unweighted_vertices": int(sum(1 for w in final if not w)),
        "transfer": copy["mk_weight_method"],
        "modifiers": [m.type for m in copy.modifiers],
    }
    return copy, info