"""Blender probe: measure the evaluated final model of the goblet lesson.

Open the built model.blend and run with Blender:

    blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
        --python courses/goblet/vessel_probe.py -- /tmp/goblet-probe.json

Prints one JSON document between ===VESSEL_PROBE=== markers (and also writes it
to the optional output path). The probe measures geometry intent, not just mesh
validity: a closed manifold can still be an open tube that cannot hold water.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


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


def topology(bm):
    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nonmanifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    wire = sum(1 for e in bm.edges if len(e.link_faces) == 0)
    v, e, f = len(bm.verts), len(bm.edges), len(bm.faces)
    chi = v - e + f
    closed = boundary == 0 and nonmanifold == 0
    genus = (2 - chi) // 2 if closed and (2 - chi) % 2 == 0 else None
    return {"vertices": v, "edges": e, "faces": f, "euler": chi,
            "boundary_edges": boundary, "nonmanifold_edges": nonmanifold,
            "wire_edges": wire, "closed": closed, "genus": genus}


def control_rings(obj):
    """Control-cage vertex rings (pre-modifier), grouped by height."""
    mw = obj.matrix_world
    pts = sorted((mw @ v.co for v in obj.data.vertices), key=lambda p: p.z)
    groups, cur = [], [pts[0]]
    for p in pts[1:]:
        if p.z - cur[-1].z > 0.01:
            groups.append(cur)
            cur = [p]
        else:
            cur.append(p)
    groups.append(cur)
    rings = []
    for group in groups:
        z = sum(p.z for p in group) / len(group)
        rs = [math.hypot(p.x, p.y) for p in group]
        rings.append({"z": round(z, 4), "r_min": round(min(rs), 4),
                      "r_max": round(max(rs), 4), "vertices": len(group)})
    return rings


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
        face = bm.faces[i]
        vs = [v.co.copy() for v in face.verts]
        for k in range(1, len(vs) - 1):
            tri = (vs[0], vs[k], vs[k + 1])
            cen = (tri[0] + tri[1] + tri[2]) / 3.0
            rad = max((tri[m] - cen).length for m in range(3))
            out.append({"v": tri, "c": cen, "r": rad, "face": i})
    return out


def exact_min_wall(bm, inner_faces, outer_faces, upper):
    """Exact minimum distance between non-adjacent inner and outer triangles."""
    inner_tris = _triangles(bm, inner_faces)
    outer_tris = _triangles(bm, outer_faces)
    if not inner_tris or not outer_tris:
        return None
    face_verts = {f.index: {v.index for v in f.verts} for f in bm.faces}
    kd = KDTree(len(outer_tris))
    for k, t in enumerate(outer_tris):
        kd.insert(t["c"], k)
    kd.balance()
    max_outer_r = max(t["r"] for t in outer_tris)
    best = (upper * upper if upper else float("inf"), None, None, None, None)
    for ta in inner_tris:
        reach = math.sqrt(best[0]) + ta["r"] + max_outer_r
        for _co, idx, _dist in kd.find_range(ta["c"], reach):
            tb = outer_tris[idx]
            if face_verts[ta["face"]] & face_verts[tb["face"]]:
                continue  # adjacent at the lip: a shared vertex is not a wall measurement
            lb = (ta["c"] - tb["c"]).length - ta["r"] - tb["r"]
            if lb > 0 and lb * lb > best[0]:
                continue
            d2, pa, pb = _tri_tri(ta["v"], tb["v"])
            if d2 < best[0]:
                best = (d2, pa, pb, ta["face"], tb["face"])
    if best[1] is None:
        return None
    return {
        "distance": round(math.sqrt(best[0]), 5),
        "inner_point": [round(x, 4) for x in best[1]],
        "outer_point": [round(x, 4) for x in best[2]],
        "inner_face": best[3], "outer_face": best[4],
        "method": "exact triangle-triangle (vertex-face + edge-edge, non-adjacent faces)",
    }


def wall_and_cavity(bm, inner_faces):
    """Minimum inner-to-outer surface distance and exact cavity volume."""
    bm.verts.index_update()
    bm.faces.index_update()
    inner_set = set(inner_faces)
    outer_faces = [f.index for f in bm.faces if f.index not in inner_set]
    verts = [v.co.copy() for v in bm.verts]

    # Minimum distance from inner surface face centers to the outer surface.
    outer_polys = [[v.index for v in bm.faces[i].verts] for i in outer_faces]
    outer_tree = BVHTree.FromPolygons(verts, outer_polys, all_triangles=False)
    best = None
    for i in inner_faces:
        p = bm.faces[i].calc_center_median()
        loc, _n, _i, d = outer_tree.find_nearest(p)
        if d is not None and (best is None or d < best[0]):
            best = (d, tuple(p), tuple(loc))
    min_wall = None if best is None else {
        "distance": round(best[0], 5),
        "inner_point": [round(x, 4) for x in best[1]],
        "outer_point": [round(x, 4) for x in best[2]],
        "method": "inner face centre -> nearest point on outer surface"}

    # Exact wall thickness: triangle-triangle closest points (same caliber as the
    # cavity baseline probe's true_min).  Adjacent lip faces are skipped because
    # they meet at a shared vertex rather than across the wall.
    exact_wall = exact_min_wall(bm, inner_faces, outer_faces,
                                best[0] if best is not None else None)

    # Exact cavity volume: inner faces + cap over their boundary loop at the mouth.
    cav = bmesh.new()
    vmap = {}
    for i in inner_faces:
        face = bm.faces[i]
        nv = []
        for v in face.verts:
            if v.index not in vmap:
                vmap[v.index] = cav.verts.new(v.co.copy())
            nv.append(vmap[v.index])
        try:
            cav.faces.new(nv)
        except ValueError:
            pass
    boundary = [e for e in cav.edges if len(e.link_faces) == 1]
    if boundary:
        bmesh.ops.holes_fill(cav, edges=boundary)
    cav.normal_update()
    volume = abs(cav.calc_volume(signed=True))
    cav.free()
    max_r = max((math.hypot(v.co.x, v.co.y) for v in bm.verts if v.index in
                 {v.index for f in inner_faces for v in bm.faces[f].verts}), default=0.0)
    cavity = {"volume_m3": round(volume, 4), "liters": round(volume * 1000, 1),
              "method": "inner-faces + mouth cap volume", "max_radius_projected": round(max_r, 4)}
    return {"inner_faces": len(inner_faces), "outer_faces": len(outer_faces),
            "min_wall": min_wall, "true_min": exact_wall}, cavity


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
            continue  # neighbours share edge/vertex by design
        bad.add((min(a, b), max(a, b)))
    sample = []
    for a, b in sorted(bad)[:5]:
        ca = bm.faces[a].calc_center_median()
        sample.append([[round(c, 4) for c in ca], [round(c, 4) for c in bm.faces[b].calc_center_median()]])
    return len(bad), sample


def hit(bvh, origin, direction, dist=10.0):
    loc, _n, index, _d = bvh.ray_cast(Vector(origin), Vector(direction), dist)
    return None if loc is None else (loc.x, loc.y, loc.z, index)


def rays(bvh, zmax):
    out = {"top_center": hit(bvh, (0, 0, zmax + 0.5), (0, 0, -1)),
           "bottom_center": hit(bvh, (0, 0, -0.5), (0, 0, 1)),
           "top_r0.30": hit(bvh, (0.30, 0, zmax + 0.5), (0, 0, -1)),
           "bottom_r0.30": hit(bvh, (0.30, 0, -0.5), (0, 0, 1)),
           "top_r0.05": hit(bvh, (0.05, 0, zmax + 0.5), (0, 0, -1)),
           "top_nx0.30": hit(bvh, (-0.30, 0, zmax + 0.5), (0, 0, -1)),
           "top_ny0.30": hit(bvh, (0, -0.30, zmax + 0.5), (0, 0, -1))}
    return {k: (None if v is None else {"x": round(v[0], 5), "y": round(v[1], 5), "z": round(v[2], 5)})
            for k, v in out.items()}


def bottom_profile(bvh, radii):
    profile = []
    for r in radii:
        h = hit(bvh, (r, 0, -0.5), (0, 0, 1))
        profile.append({"r": r, "z": None if h is None else round(h[2], 5)})
    return profile


def wall_thickness(bvh, heights):
    table = []
    for z in heights:
        outer = hit(bvh, (1.5, 0, z), (-1, 0, 0))
        if outer is None:
            table.append({"z": z, "outer_r": None, "inner_r": None, "thickness": None})
            continue
        inner = hit(bvh, (outer[0] - 1e-4, 0, z), (-1, 0, 0))
        ir = None if inner is None or inner[0] <= 0 else inner[0]
        table.append({"z": z, "outer_r": round(outer[0], 5),
                      "inner_r": None if ir is None else round(ir, 5),
                      "thickness": None if ir is None else round(outer[0] - ir, 5)})
    return table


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

    topo = topology(bm)
    nself, self_sample = self_intersections(bm)
    ray_hits = rays(bvh, zmax)

    # Contact region: lowest vertices within a vertical tolerance.
    contact = {}
    for tol in (0.0005, 0.001, 0.002, 0.003, 0.005, 0.01, 0.015):
        chosen = [(r, z) for r, z in zip(rs, zs) if z <= zmin + tol]
        contact[f"{tol * 1000:g}mm"] = {
            "vertices": len(chosen),
            "max_r": round(max((r for r, _ in chosen), default=0.0), 4),
            "max_z": round(max((z for _, z in chosen), default=0.0), 5)}
    profile = bottom_profile(bvh, [0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.42, 0.44, 0.46, 0.48, 0.5])
    zc = profile[0]["z"]
    flat = {}
    for tol in (0.001, 0.002, 0.005, 0.01, 0.015):
        ok = [p["r"] for p in profile if p["z"] is not None and zc is not None and p["z"] <= zc + tol]
        flat[f"{tol * 1000:g}mm"] = max(ok) if ok else None

    stem = [(r, z) for r, z in zip(rs, zs) if 0.25 <= z <= 0.75 and r > 0.005]
    if stem:
        stem_min = min(stem, key=lambda p: p[0])
        stem_waist = {"min_r": round(stem_min[0], 5), "at_z": round(stem_min[1], 5),
                      "ratio_to_max_r": round(stem_min[0] / rmax, 5) if rmax else None}
    else:
        stem_waist = {"min_r": None, "at_z": None, "ratio_to_max_r": None}

    rim_zs = [z for z in zs if z >= zmax - 0.005]
    rings = control_rings(obj)
    inner_faces = []
    zmax = max(v.co.z for v in bm.verts)
    for f in bm.faces:
        c = f.calc_center_median()
        n = f.normal
        r = math.hypot(c.x, c.y)
        radial = Vector((c.x / r, c.y / r, 0.0)) if r > 1e-6 else Vector((0.0, 0.0, 0.0))
        if (n.dot(radial) < -0.15 or
                (n.z > 0.5 and n.dot(radial) <= 0.05 and c.z < zmax - 0.03)):
            inner_faces.append(f.index)
    wall, cavity = wall_and_cavity(bm, inner_faces)
    evidence = {
        "object": "高脚花器",
        "control_rings": rings,
        "wall": wall,
        "cavity": cavity,
        "evaluated": topo,
        "self_intersections": {"pairs": nself, "sample_face_centers": self_sample},
        "rays": ray_hits,
        "bounds": {"z_min": round(zmin, 5), "z_max": round(zmax, 5), "max_radius": round(rmax, 5)},
        "contact": {"lowest_vertex_z": round(zmin, 5), "vertex_bands": contact,
                    "bottom_profile": profile, "flat_contact_radius": flat},
        "wall_thickness": wall_thickness(bvh, [1.15, 1.30, 1.45, 1.60, 1.75, 1.85]),
        "stem_waist": stem_waist,
        "rim_top_band_vertices": len(rim_zs),
    }
    bm.free()
    text = json.dumps(evidence, ensure_ascii=False, indent=1)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        Path(args[0]).write_text(text + "\n", encoding="utf-8")
    print("===VESSEL_PROBE===")
    print(text)
    print("===END_VESSEL_PROBE===")


if __name__ == "__main__":
    main()