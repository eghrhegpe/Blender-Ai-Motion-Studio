"""Blender probe: measure the evaluated final model of the goblet lesson.

Open the built model.blend and run with Blender:

    blender -b courses/goblet_cavity/output/goblet_cavity/model.blend --python-exit-code 1 \
        --python courses/goblet_cavity/vessel_probe.py -- /tmp/goblet-probe.json

Prints one JSON document between ===VESSEL_PROBE=== markers (and also writes it
to the optional output path). Geometry is partitioned by connectivity from the
mouth (not by normal direction alone), cavity volume is validated and
cross-checked with an independent grid integration, wall measurements
distinguish sampled / normal-ray / exact triangle distances, and control rings
are extracted from the real cage topology.
"""
import json
import math
import sys
from collections import deque
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


# ---------------------------------------------------------------- topology

def evaluated_object():
    for name in ("高脚花器",):
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.type == "MESH":
            break
    else:
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        if not meshes:
            raise SystemExit("no mesh object in model.blend")
        obj = meshes[0]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    mesh = bpy.data.meshes.new_from_object(ev)
    mesh.transform(obj.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    bpy.data.meshes.remove(mesh)
    return obj, bm


def face_components(faces):
    """Connected components of a face subset via shared edges."""
    faces = list(faces)
    pool = {f.index for f in faces}
    seen, comps = set(), []
    for f in faces:
        if f.index in seen:
            continue
        stack = [f]
        seen.add(f.index)
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur.index)
            for e in cur.edges:
                for g in e.link_faces:
                    if g.index in pool and g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        comps.append(comp)
    return comps


def vertex_components(bm):
    seen, sizes = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack = [v]
        seen.add(v.index)
        n = 0
        while stack:
            cur = stack.pop()
            n += 1
            for e in cur.link_edges:
                w = e.other_vert(cur)
                if w.index not in seen:
                    seen.add(w.index)
                    stack.append(w)
        sizes.append(n)
    return sizes


def orientation_consistent(bm):
    """Every manifold edge is traversed in opposite directions by its two faces."""
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        a, b = e.verts
        dirs = []
        for f in e.link_faces:
            vs = [l.vert for l in f.loops]
            found = 0
            for i, v in enumerate(vs):
                if vs[i - 1] == a and v == b:
                    found = 1
                    break
                if vs[i - 1] == b and v == a:
                    found = -1
                    break
            if not found:
                return False
            dirs.append(found)
        if dirs[0] == dirs[1]:
            return False
    return True


def topology(bm):
    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nonmanifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    wire = sum(1 for e in bm.edges if len(e.link_faces) == 0)
    v, e, f = len(bm.verts), len(bm.edges), len(bm.faces)
    chi = v - e + f
    vcomps = len(vertex_components(bm))
    closed = boundary == 0 and nonmanifold == 0
    oriented = closed and orientation_consistent(bm)
    genus = ((2 - chi) // 2
             if closed and vcomps == 1 and oriented and (2 - chi) % 2 == 0 else None)
    return {"vertices": v, "edges": e, "faces": f, "euler": chi,
            "boundary_edges": boundary, "nonmanifold_edges": nonmanifold,
            "wire_edges": wire, "connected_components": vcomps,
            "orientation_consistent": oriented, "closed": closed, "genus": genus}


# ---------------------------------------------------------- control cage loops

def _connected(nodes, edges):
    if not nodes:
        return False
    adj = {n: [] for n in nodes}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    seen = {nodes[0]}
    stack = [nodes[0]]
    while stack:
        u = stack.pop()
        for w in adj[u]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    return len(seen) == len(nodes)


def control_loops(obj):
    """Extract real topological loops from the pre-modifier control cage.

    Vertices are grouped into z levels with a tight tolerance (1 mm; cage
    coordinates are exact command values), then same-level edges that connect
    vertices of equal radius (ring edges, not rim spokes) form connected
    components. Each component is checked to be a closed cycle with uniform
    radial/angular distribution. Loops are then ordered along the cage
    adjacency graph, independent of z sorting.
    """
    mw = obj.matrix_world
    mesh = obj.data
    verts = [mw @ v.co for v in mesh.vertices]
    if not verts:
        return {"loops": [], "order": [], "graph_is_path": False, "graph_connected": False}
    order = sorted(range(len(verts)), key=lambda i: verts[i].z)
    z_level = {}
    level = 0
    ref = verts[order[0]].z
    for i in order:
        if verts[i].z - ref > 0.001:
            level += 1
            ref = verts[i].z
        z_level[i] = level
    groups = {}
    for i in range(len(verts)):
        groups.setdefault((z_level[i], round(math.hypot(verts[i].x, verts[i].y), 3)), []).append(i)
    v_group = {i: g for g, ids in groups.items() for i in ids}
    ring_edges = {g: [] for g in groups}
    all_edges = []
    for e in mesh.edges:
        a, b = e.vertices
        all_edges.append((a, b))
        ga, gb = v_group[a], v_group[b]
        if ga == gb:
            ring_edges[ga].append((a, b))
    v_loop = {}
    loops = []
    for g, ids in sorted(groups.items()):
        edges = ring_edges[g]
        adj = {i: [] for i in ids}
        for a, b in edges:
            adj[a].append(b)
            adj[b].append(a)
        seen, comps = set(), []
        for i in ids:
            if i in seen:
                continue
            stack, comp = [i], []
            seen.add(i)
            while stack:
                u = stack.pop()
                comp.append(u)
                for w in adj[u]:
                    if w not in seen:
                        seen.add(w)
                        stack.append(w)
            comps.append(comp)
        for comp in comps:
            comp_set = set(comp)
            ec = [(a, b) for a, b in edges if a in comp_set and b in comp_set]
            deg = {i: len(adj[i]) for i in comp}
            closed_cycle = (len(ec) == len(comp) and len(comp) >= 4
                            and all(d == 2 for d in deg.values())
                            and _connected(comp, ec))
            rs = [math.hypot(verts[i].x, verts[i].y) for i in comp]
            zs = [verts[i].z for i in comp]
            angles = sorted(math.atan2(verts[i].y, verts[i].x) % (2 * math.pi) for i in comp)
            gaps = [angles[k + 1] - angles[k] for k in range(len(angles) - 1)]
            gaps.append(angles[0] + 2 * math.pi - angles[-1])
            rmean = sum(rs) / len(rs)
            rvar = sum((r - rmean) ** 2 for r in rs) / len(rs)
            lid = len(loops)
            for i in comp:
                v_loop[i] = lid
            loops.append({
                "id": lid, "z": round(sum(zs) / len(zs), 4),
                "r_mean": round(rmean, 4), "r_min": round(min(rs), 4),
                "r_max": round(max(rs), 4), "vertices": len(comp),
                "edges": len(ec), "closed_cycle": closed_cycle,
                "radial_std": round(math.sqrt(rvar), 6),
                "radial_rel_std": round(math.sqrt(rvar) / rmean, 5) if rmean else None,
                "max_angle_gap_deg": round(math.degrees(max(gaps)), 2),
                "angular_uniform": max(gaps) <= 1.35 * (2 * math.pi / len(comp)) + 1e-3,
            })
    adj_loops = {q["id"]: set() for q in loops}
    for a, b in all_edges:
        la, lb = v_loop.get(a), v_loop.get(b)
        if la is not None and lb is not None and la != lb:
            adj_loops[la].add(lb)
            adj_loops[lb].add(la)
    deg = {k: len(v) for k, v in adj_loops.items()}
    graph_connected = len(loops) > 0 and _connected(list(adj_loops), [
        (a, b) for a, nb in adj_loops.items() for b in nb])
    is_path = (graph_connected and sum(1 for d in deg.values() if d == 1) == 2
               and all(d in (1, 2) for d in deg.values()))
    if is_path:
        start = min((k for k, d in deg.items() if d == 1),
                    key=lambda k: (loops[k]["z"], loops[k]["r_max"]))
        order, prev = [start], None
        cur = start
        while True:
            nxt = [x for x in adj_loops[cur] if x != prev]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            order.append(cur)
    else:
        start = min(range(len(loops)), key=lambda k: (loops[k]["z"], loops[k]["r_max"]))
        order, seen = [], set()
        dq = deque([start])
        while dq:
            cur = dq.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            order.append(cur)
            for nb in sorted(adj_loops[cur]):
                if nb not in seen:
                    dq.append(nb)
        for k in range(len(loops)):
            if k not in seen:
                order.append(k)
    for pos, lid in enumerate(order):
        loops[lid]["order_index"] = pos
    return {"loops": loops, "order": order, "graph_is_path": is_path,
            "graph_connected": graph_connected}


# ------------------------------------------------------ inner/outer partition

def classify_faces(bm, bvh):
    """Partition faces into cavity / rim-lip band / outer skin by connectivity.

    The cavity starts at the face hit by the top-centre ray and floods through
    shared edges without crossing faces in the top rim band. No normal-sign
    heuristic is involved, so inward-facing foot facets cannot join the cavity.
    """
    bm.faces.index_update()
    zmax = max(v.co.z for v in bm.verts)
    zmin = min(v.co.z for v in bm.verts)
    height = zmax - zmin
    band_h = max(0.015, 0.02 * height)
    rim = {f.index for f in bm.faces
           if f.calc_center_median().z > zmax - band_h and f.normal.z > 0.35}
    hit = bvh.ray_cast(Vector((0, 0, zmax + height + 0.5)), Vector((0, 0, -1)), 10.0)
    if hit[0] is None:
        return {"inner": set(), "rim": rim, "outer": {f.index for f in bm.faces},
                "floor_index": None, "reason": "top ray missed"}
    loc, _n, floor_idx, _d = hit
    if floor_idx in rim or loc.z > zmax - 2 * band_h:
        return {"inner": set(), "rim": rim, "outer": {f.index for f in bm.faces},
                "floor_index": floor_idx, "reason": "top ray hit top cap/rim; no cavity"}
    inner = {floor_idx}
    stack = [bm.faces[floor_idx]]
    while stack:
        f = stack.pop()
        for e in f.edges:
            for g in e.link_faces:
                if g.index in inner or g.index in rim:
                    continue
                inner.add(g.index)
                stack.append(g)
    outer = {f.index for f in bm.faces if f.index not in inner and f.index not in rim}
    return {"inner": inner, "rim": rim, "outer": outer,
            "floor_index": floor_idx, "reason": None, "rim_band_m": band_h}


def boundary_loops(bm, face_ids):
    """Boundary edge loops of a face subset: count, lengths, closure."""
    fset = set(face_ids)
    bedges = []
    for i in face_ids:
        for e in bm.faces[i].edges:
            n_in = sum(1 for g in e.link_faces if g.index in fset)
            if n_in == 1:
                bedges.append(e)
    seen, loops = set(), []
    v2e = {}
    for e in bedges:
        for v in e.verts:
            v2e.setdefault(v.index, []).append(e)
    for e in bedges:
        if e.index in seen:
            continue
        stack, comp = [e], []
        seen.add(e.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in cur.verts:
                for e2 in v2e[v.index]:
                    if e2.index not in seen:
                        seen.add(e2.index)
                        stack.append(e2)
        degs = {}
        for x in comp:
            for v in x.verts:
                degs[v.index] = degs.get(v.index, 0) + 1
        loops.append({"edges": len(comp), "closed": all(d == 2 for d in degs.values())})
    return {"boundary_edges": len(bedges), "loops": loops,
            "loop_count": len(loops), "all_closed": all(l["closed"] for l in loops)}


def cavity_mesh(bm, inner_ids, loop_info):
    """Copy cavity faces, cap the single mouth loop, validate and integrate volume."""
    cav = bmesh.new()
    vmap, failed = {}, 0
    for i in sorted(inner_ids):
        face = bm.faces[i]
        nv = []
        for v in face.verts:
            if v.index not in vmap:
                vmap[v.index] = cav.verts.new(v.co.copy())
            nv.append(vmap[v.index])
        try:
            cav.faces.new(nv)
        except ValueError:
            failed += 1
    cav.edges.ensure_lookup_table()
    boundary = [e for e in cav.edges if len(e.link_faces) == 1]
    pre = {"faces": len(cav.faces), "boundary_edges": len(boundary),
           "failed_faces": failed}
    cap_added = 0
    if loop_info["loop_count"] == 1 and loop_info["all_closed"] and boundary:
        before = set(cav.faces)
        bmesh.ops.holes_fill(cav, edges=boundary)
        cap_added = len(set(cav.faces) - before)
    cav.normal_update()
    post_boundary = sum(1 for e in cav.edges if len(e.link_faces) == 1)
    post_nonmanifold = sum(1 for e in cav.edges if len(e.link_faces) != 2)
    comps = len(vertex_components(cav))
    oriented = orientation_consistent(cav) if len(cav.edges) else False
    closed = post_boundary == 0 and post_nonmanifold == 0 and len(cav.faces) > 0
    signed_raw = cav.calc_volume(signed=True) if closed and oriented else None
    flipped = False
    if signed_raw is not None and signed_raw < 0:
        bmesh.ops.reverse_faces(cav, faces=list(cav.faces))
        cav.normal_update()
        flipped = True
    volume = abs(signed_raw) if signed_raw is not None else None
    oriented_after = orientation_consistent(cav) if closed else False
    grid_vol, grid_cells, rel_diff = (None, 0, None)
    if closed and oriented_after and volume:
        grid_vol, grid_cells = grid_cavity_volume(cav, 96)
        if grid_vol is not None:
            rel_diff = abs(grid_vol - volume) / volume
    max_r = max((math.hypot(v.co.x, v.co.y) for v in cav.verts), default=0.0)
    result = {
        "pre_cap": pre,
        "cap_faces_added": cap_added,
        "post_cap": {
            "boundary_edges": post_boundary, "nonmanifold_edges": post_nonmanifold,
            "closed": closed, "components": comps, "orientation_consistent": oriented_after,
            "euler": len(cav.verts) - len(cav.edges) + len(cav.faces),
        },
        "signed_volume_raw": None if signed_raw is None else round(signed_raw, 6),
        "normals_flipped": flipped,
        "volume_m3": None if volume is None else round(volume, 5),
        "liters": None if volume is None else round(volume * 1000, 2),
        "method": "connected cavity faces + single mouth cap; signed mesh volume",
        "crosscheck_grid": {
            "grid": 96, "cells": grid_cells,
            "volume_m3": None if grid_vol is None else round(grid_vol, 5),
            "relative_diff": None if rel_diff is None else round(rel_diff, 5),
            "method": "vertical ray chord integration",
        },
        "max_radius_projected": round(max_r, 4),
    }
    cav.free()
    return result


def grid_cavity_volume(cav, n):
    """Independent cavity volume: vertical chord lengths on an n x n grid."""
    xs = [v.co.x for v in cav.verts]
    ys = [v.co.y for v in cav.verts]
    zs = [v.co.z for v in cav.verts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    ztop = max(zs) + 0.5
    step = max((x1 - x0) / n, (y1 - y0) / n, 1e-9)
    nx = max(1, int(math.ceil((x1 - x0) / step)))
    ny = max(1, int(math.ceil((y1 - y0) / step)))
    bvh = BVHTree.FromBMesh(cav, epsilon=0.0)
    total, cells = 0.0, 0
    for i in range(nx):
        x = x0 + (i + 0.5) * step
        for j in range(ny):
            y = y0 + (j + 0.5) * step
            z = ztop
            hits = []
            for _ in range(32):
                loc, _n, _idx, _d = bvh.ray_cast(Vector((x, y, z)), Vector((0, 0, -1)), 100.0)
                if loc is None:
                    break
                hits.append(loc.z)
                z = loc.z - 1e-5
            if len(hits) >= 2:
                hits.sort(reverse=True)
                total += sum(hits[k] - hits[k + 1] for k in range(0, len(hits) - 1, 2)) * step * step
                cells += 1
    return total, cells


# ------------------------------------------------------------- wall metrics

def _point_tri(p, a, b, c):
    """Closest point on triangle abc to p and squared distance (Ericson)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = ab.dot(ap), ac.dot(ap)
    if d1 <= 0 and d2 <= 0:
        return a, (p - a).length_squared
    bp = p - b
    d3, d4 = ab.dot(bp), ac.dot(bp)
    if d3 >= 0 and d4 <= d3:
        return b, (p - b).length_squared
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        q = a + ab * (d1 / (d1 - d3))
        return q, (p - q).length_squared
    cp = p - c
    d5, d6 = ab.dot(cp), ac.dot(cp)
    if d6 >= 0 and d5 <= d6:
        return c, (p - c).length_squared
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        q = a + ac * (d2 / (d2 - d6))
        return q, (p - q).length_squared
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        q = b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        return q, (p - q).length_squared
    denom = 1.0 / (va + vb + vc)
    v, w = vb * denom, vc * denom
    q = a + ab * v + ac * w
    return q, (p - q).length_squared


def _seg_seg(p1, q1, p2, q2):
    """Closest points on segments p1-q1 and p2-q2 with squared distance."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1.dot(d1), d2.dot(d2), d2.dot(r)
    eps = 1e-14
    if a <= eps and e <= eps:
        return p1, p2, (p1 - p2).length_squared
    if a <= eps:
        s = 0.0
        t = max(0.0, min(1.0, f / e))
    else:
        c = d1.dot(r)
        if e <= eps:
            t = 0.0
            s = max(0.0, min(1.0, -c / a))
        else:
            b = d1.dot(d2)
            denom = a * e - b * b
            s = max(0.0, min(1.0, (b * f - c * e) / denom)) if denom > eps else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0
                s = max(0.0, min(1.0, -c / a))
            elif t > 1.0:
                t = 1.0
                s = max(0.0, min(1.0, (b - c) / a))
    c1, c2 = p1 + d1 * s, p2 + d2 * t
    return c1, c2, (c1 - c2).length_squared


def _tri_tri(t1, t2):
    best = (float("inf"), None, None)
    for p in t1:
        q, d2 = _point_tri(p, t2[0], t2[1], t2[2])
        if d2 < best[0]:
            best = (d2, p, q)
    for p in t2:
        q, d2 = _point_tri(p, t1[0], t1[1], t1[2])
        if d2 < best[0]:
            best = (d2, q, p)
    for i in range(3):
        a1, b1 = t1[i], t1[(i + 1) % 3]
        for j in range(3):
            a2, b2 = t2[j], t2[(j + 1) % 3]
            c1, c2, d2 = _seg_seg(a1, b1, a2, b2)
            if d2 < best[0]:
                best = (d2, c1, c2)
    return best


def _triangles(bm, ids):
    out = []
    for i in ids:
        f = bm.faces[i]
        vs = [v.co.copy() for v in f.verts]
        for k in range(1, len(vs) - 1):
            tri = (vs[0], vs[k], vs[k + 1])
            cen = (tri[0] + tri[1] + tri[2]) / 3.0
            rad = max((tri[m] - cen).length for m in range(3))
            out.append({"v": tri, "c": cen, "r": rad, "face": i})
    return out


def wall_metrics(bm, inner_ids, outer_ids):
    """Sampled, normal-ray and exact triangle-triangle wall measurements."""
    bm.verts.index_update()
    bm.faces.index_update()
    verts = [v.co.copy() for v in bm.verts]
    outer_polys = [[v.index for v in bm.faces[i].verts] for i in outer_ids]
    outer_tree = BVHTree.FromPolygons(verts, outer_polys, all_triangles=False)
    sampled = None
    for i in inner_ids:
        p = bm.faces[i].calc_center_median()
        loc, _n, _idx, d = outer_tree.find_nearest(p)
        if loc is not None and (sampled is None or d < sampled[0]):
            sampled = (d, p.copy(), loc.copy())
    face_center = None if sampled is None else {
        "distance": round(sampled[0], 5),
        "inner_point": [round(x, 4) for x in sampled[1]],
        "outer_point": [round(x, 4) for x in sampled[2]],
        "method": "inner face centres -> nearest point on outer polygons",
    }
    normals, misses = [], 0
    for i in inner_ids:
        f = bm.faces[i]
        p, n = f.calc_center_median(), f.normal.normalized()
        loc, _n, _idx, d = outer_tree.ray_cast(p - n * 1e-5, -n, 2.0)
        if loc is None:
            misses += 1
        else:
            normals.append(d + 1e-5)
    normals.sort()

    def quantile(q):
        return normals[min(len(normals) - 1, int(q * (len(normals) - 1)))] if normals else None

    normal_ray = {
        "samples": len(normals), "misses": misses,
        "min_m": None if not normals else round(normals[0], 5),
        "p10_m": None if not normals else round(quantile(0.10), 5),
        "median_m": None if not normals else round(quantile(0.50), 5),
        "p90_m": None if not normals else round(quantile(0.90), 5),
        "method": "ray from inner face centre along -normal to outer skin",
    }
    inner_tris = _triangles(bm, inner_ids)
    outer_tris = _triangles(bm, outer_ids)
    exact = None
    if inner_tris and outer_tris and sampled is not None:
        upper = sampled[0]
        for t in inner_tris:
            loc, _n, _idx, d = outer_tree.find_nearest(t["c"])
            if loc is not None and d < upper:
                upper = d
        kd = KDTree(len(outer_tris))
        for k, t in enumerate(outer_tris):
            kd.insert(t["c"], k)
        kd.balance()
        max_outer_r = max(t["r"] for t in outer_tris)
        best = (float("inf"), None, None, None, None)
        for ta in inner_tris:
            reach = upper + ta["r"] + max_outer_r
            for _co, idx, _dist in kd.find_range(ta["c"], reach):
                tb = outer_tris[idx]
                lb = (ta["c"] - tb["c"]).length - ta["r"] - tb["r"]
                if lb > best[0] or lb > upper:
                    continue
                d2, pa, pb = _tri_tri(ta["v"], tb["v"])
                if d2 < best[0]:
                    best = (d2, pa, pb, ta["face"], tb["face"])
        if best[1] is not None:
            exact = {
                "distance": round(math.sqrt(best[0]), 5),
                "inner_point": [round(x, 4) for x in best[1]],
                "outer_point": [round(x, 4) for x in best[2]],
                "inner_face": best[3], "outer_face": best[4],
                "method": "exact triangle-triangle (vertex-face + edge-edge)",
            }
    return {"inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
            "face_center_nearest": face_center, "normal_ray": normal_ray,
            "true_min": exact}


# --------------------------------------------------------------- other probe

def self_intersections(bm):
    """Pairs of non-adjacent faces whose triangles intersect."""
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    pairs = tree.overlap(tree)
    bad = set()
    for a, b in pairs:
        if a == b:
            continue
        fa, fb = bm.faces[a], bm.faces[b]
        if set(fa.verts) & set(fb.verts):
            continue
        bad.add((min(a, b), max(a, b)))
    sample = []
    for a, b in sorted(bad)[:5]:
        ca = bm.faces[a].calc_center_median()
        sample.append([[round(c, 4) for c in ca], [round(c, 4) for c in bm.faces[b].calc_center_median()]])
    return len(bad), sample


def hit(bvh, origin, direction, dist=10.0):
    loc, _n, index, _d = bvh.ray_cast(Vector(origin), Vector(direction), dist)
    return None if loc is None else (loc.x, loc.y, loc.z, index)


def rays(bvh, zmin, zmax, rmax):
    ztop = zmax + (zmax - zmin) + 0.5
    out = {"top_center": hit(bvh, (0, 0, ztop), (0, 0, -1)),
           "bottom_center": hit(bvh, (0, 0, zmin - 0.5), (0, 0, 1)),
           "top_r0.30": hit(bvh, (0.30, 0, ztop), (0, 0, -1)),
           "bottom_r0.30": hit(bvh, (0.30, 0, zmin - 0.5), (0, 0, 1)),
           "top_r0.05": hit(bvh, (0.05, 0, ztop), (0, 0, -1)),
           "top_nx0.30": hit(bvh, (-0.30, 0, ztop), (0, 0, -1)),
           "top_ny0.30": hit(bvh, (0, -0.30, ztop), (0, 0, -1))}
    norm = {}
    for pct in (0.10, 0.25, 0.50):
        r = pct * rmax
        norm[f"top_r{int(pct * 100)}pct"] = hit(bvh, (r, 0, ztop), (0, 0, -1))
        norm[f"bottom_r{int(pct * 100)}pct"] = hit(bvh, (r, 0, zmin - 0.5), (0, 0, 1))
    r = 0.50 * rmax
    norm["top_nx50pct"] = hit(bvh, (-r, 0, ztop), (0, 0, -1))
    norm["top_ny50pct"] = hit(bvh, (0, -r, ztop), (0, 0, -1))
    clean = lambda v: (None if v is None else
                       {"x": round(v[0], 5), "y": round(v[1], 5), "z": round(v[2], 5)})
    return {k: clean(v) for k, v in out.items()}, {k: clean(v) for k, v in norm.items()}


def bottom_profile(bvh, radii, zmin):
    profile = []
    for r in radii:
        h = hit(bvh, (r, 0, zmin - 0.5), (0, 0, 1))
        profile.append({"r": round(r, 4), "z": None if h is None else round(h[2], 5)})
    return profile


def radial_wall_rows(bvh, zs):
    rows = []
    for z in zs:
        outer = hit(bvh, (3.0, 0, z), (-1, 0, 0))
        if outer is None:
            rows.append({"z": z, "outer_r": None, "inner_r": None, "thickness": None})
            continue
        inner = hit(bvh, (outer[0] - 1e-4, 0, z), (-1, 0, 0))
        ir = None if inner is None or inner[0] <= 0 else inner[0]
        rows.append({"z": round(z, 4), "outer_r": round(outer[0], 5),
                     "inner_r": None if ir is None else round(ir, 5),
                     "thickness": None if ir is None else round(outer[0] - ir, 5)})
    return rows


def main():
    obj, bm = evaluated_object()
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    coords = [tuple(v.co) for v in bm.verts]
    zs = [c[2] for c in coords]
    rs = [math.hypot(c[0], c[1]) for c in coords]
    zmin, zmax, rmax = min(zs), max(zs), max(rs)
    height = zmax - zmin

    topo = topology(bm)
    nself, self_sample = self_intersections(bm)
    ray_hits, rays_norm = rays(bvh, zmin, zmax, rmax)

    contact = {}
    for tol in (0.0005, 0.001, 0.002, 0.003, 0.005, 0.01, 0.015):
        chosen = [(r, z) for r, z in zip(rs, zs) if z <= zmin + tol]
        contact[f"{tol * 1000:g}mm"] = {
            "vertices": len(chosen),
            "max_r": round(max((r for r, _ in chosen), default=0.0), 4),
            "max_z": round(max((z for _, z in chosen), default=0.0), 5)}
    radii = [0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.42, 0.44,
             0.46, 0.48, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9,
             0.95, 1.0]
    radii = sorted({round(r, 4) for r in radii if r <= rmax + 1e-6})
    profile = bottom_profile(bvh, radii, zmin)
    zc = profile[0]["z"]
    flat = {}
    for tol in (0.001, 0.002, 0.005, 0.01, 0.015):
        ok = [p["r"] for p in profile if p["z"] is not None and zc is not None and p["z"] <= zc + tol]
        flat[f"{tol * 1000:g}mm"] = max(ok) if ok else None

    nscan = 48
    scan = []
    for k in range(nscan):
        z0, z1 = height * k / nscan + zmin, height * (k + 1) / nscan + zmin
        band = [(r, z) for r, z in zip(rs, zs) if z0 <= z <= z1 and r > 0.005]
        scan.append({"z0": round(z0, 4), "z1": round(z1, 4),
                     "r_min": None if not band else round(min(r for r, _ in band), 5),
                     "r_max": None if not band else round(max(r for r, _ in band), 5)})
    stem = [(r, z) for r, z in zip(rs, zs) if 0.25 <= z <= 0.75 and r > 0.005]
    if stem:
        stem_min = min(stem, key=lambda p: p[0])
        stem_waist = {"min_r": round(stem_min[0], 5), "at_z": round(stem_min[1], 5),
                      "ratio_to_max_r": round(stem_min[0] / rmax, 5) if rmax else None}
    else:
        stem_waist = {"min_r": None, "at_z": None, "ratio_to_max_r": None}

    part = classify_faces(bm, bvh)
    inner_ids = sorted(part["inner"])
    outer_ids = sorted(part["outer"])
    rim_ids = sorted(part["rim"])
    inner_comps = face_components([bm.faces[i] for i in inner_ids]) if inner_ids else []
    outer_comps = face_components([bm.faces[i] for i in outer_ids]) if outer_ids else []
    rim_comps = face_components([bm.faces[i] for i in rim_ids]) if rim_ids else []
    loop_info = boundary_loops(bm, inner_ids) if inner_ids else {
        "boundary_edges": 0, "loops": [], "loop_count": 0, "all_closed": True}
    if inner_ids:
        wall = wall_metrics(bm, inner_ids, outer_ids)
        cavity = cavity_mesh(bm, inner_ids, loop_info)
    else:
        wall = {"inner_faces": 0, "outer_faces": len(outer_ids),
                "face_center_nearest": None, "normal_ray": None, "true_min": None}
        cavity = {"volume_m3": None, "liters": None, "pre_cap": {"faces": 0},
                  "post_cap": {"closed": False}, "crosscheck_grid": {}}
    wall["radial_distribution"] = []
    if cavity.get("volume_m3") and ray_hits.get("top_center"):
        floor_z = ray_hits["top_center"]["z"]
        zlist = [floor_z + (zmax - floor_z) * f for f in (0.15, 0.30, 0.45, 0.60, 0.75, 0.88)]
        wall["radial_distribution"] = radial_wall_rows(bvh, zlist)
    wall["radial_wall_at_heights"] = radial_wall_rows(bvh, [1.15, 1.30, 1.45, 1.60, 1.75, 1.85])
    inner_zs = [bm.faces[i].calc_center_median().z for i in inner_ids]
    outer_zs = [bm.faces[i].calc_center_median().z for i in outer_ids]
    wall["classification"] = {
        "inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
        "rim_faces": len(rim_ids), "inner_components": len(inner_comps),
        "outer_components": len(outer_comps), "rim_components": len(rim_comps),
        "inner_min_z": None if not inner_zs else round(min(inner_zs), 4),
        "inner_max_z": None if not inner_zs else round(max(inner_zs), 4),
        "outer_min_z": None if not outer_zs else round(min(outer_zs), 4),
        "outer_max_z": None if not outer_zs else round(max(outer_zs), 4),
        "boundary_loops": loop_info["loop_count"],
        "boundary_loop_detail": loop_info["loops"],
        "boundary_edges": loop_info["boundary_edges"],
        "floor_face": part.get("floor_index"),
        "reason": part.get("reason"),
        "rim_band_m": part.get("rim_band_m"),
        "method": "flood fill from top-centre hit through connected faces, stopping at rim band",
    }
    loops_info = control_loops(obj)
    evidence = {
        "object": "高脚花器",
        "schema": 2,
        "control_loops": loops_info,
        "control_rings": _rings_for_compat(loops_info),
        "wall": wall,
        "cavity": cavity,
        "evaluated": topo,
        "self_intersections": {"pairs": nself, "sample_face_centers": self_sample},
        "rays": ray_hits,
        "rays_normalized": rays_norm,
        "bounds": {"z_min": round(zmin, 5), "z_max": round(zmax, 5), "max_radius": round(rmax, 5)},
        "contact": {"lowest_vertex_z": round(zmin, 5), "vertex_bands": contact,
                    "bottom_profile": profile, "flat_contact_radius": flat},
        "wall_thickness": wall["radial_wall_at_heights"],
        "radial_scan": scan,
        "stem_waist": stem_waist,
        "rim_top_band_vertices": len([z for z in zs if z >= zmax - 0.005]),
    }
    bm.free()
    text = json.dumps(evidence, ensure_ascii=False, indent=1)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        Path(args[0]).write_text(text + "\n", encoding="utf-8")
    print("===VESSEL_PROBE===")
    print(text)
    print("===END_VESSEL_PROBE===")


def _rings_for_compat(loops_info):
    """Compatibility view: z-level groups (r_min/r_max merged at the rim)."""
    levels = {}
    for lp in loops_info["loops"]:
        key = round(lp["z"], 2)
        cur = levels.setdefault(key, {"z": lp["z"], "r_min": lp["r_min"],
                                      "r_max": lp["r_max"], "vertices": 0, "loops": 0})
        cur["r_min"] = min(cur["r_min"], lp["r_min"])
        cur["r_max"] = max(cur["r_max"], lp["r_max"])
        cur["vertices"] += lp["vertices"]
        cur["loops"] += 1
    return [levels[k] for k in sorted(levels)]


if __name__ == "__main__":
    main()