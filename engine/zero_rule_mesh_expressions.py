"""Standalone deterministic mesh-expression perturbations (round-15/16 study).

Geometry is unchanged; only triangle organization, vertex sharing, local
density and ordering change.  Non-uniform/local refinement uses conforming
red-green edge propagation so shared edges are never left with a T-junction.
No production module imports this file.
"""
import random

import numpy as np

from engine.geometry_math import TriangleBVH


def _copy_parts(parts):
    return [{"name": p.get("name", f"part_{i}"),
             "vertices": [list(v) for v in p.get("vertices") or []],
             "triangles": [list(t) for t in p.get("triangles") or []]}
            for i, p in enumerate(parts)]


def _edge(i, j):
    return (i, j) if i < j else (j, i)


def _tri_area(verts, tri):
    a, b, c = (np.array(verts[i], float) for i in tri)
    return float(np.linalg.norm(np.cross(b - a, c - a)))


def _refine_marked_triangles(part, selected):
    """Conforming red-green refinement with one cached midpoint per shared edge."""
    verts = [list(v) for v in part.get("vertices") or []]
    tris = [list(t) for t in part.get("triangles") or []]
    marked = set()
    for tri, sel in zip(tris, selected):
        if not sel:
            continue
        a, b, c = tri
        marked.update((_edge(a, b), _edge(b, c), _edge(c, a)))
    mid_cache = {}

    def mid(i, j):
        key = _edge(i, j)
        if key not in mid_cache:
            a, b = np.array(verts[i], float), np.array(verts[j], float)
            verts.append(((a + b) / 2.0).tolist())
            mid_cache[key] = len(verts) - 1
        return mid_cache[key]

    out_tris = []
    for tri in tris:
        a, b, c = tri
        fab = _edge(a, b) in marked
        fbc = _edge(b, c) in marked
        fca = _edge(c, a) in marked
        n = int(fab) + int(fbc) + int(fca)
        if n == 0:
            out_tris.append([a, b, c])
        elif n == 3:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            out_tris.extend([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        elif n == 1:
            if fab:
                ab = mid(a, b)
                out_tris.extend([[a, ab, c], [ab, b, c]])
            elif fbc:
                bc = mid(b, c)
                out_tris.extend([[b, bc, a], [bc, c, a]])
            else:
                ca = mid(c, a)
                out_tris.extend([[c, ca, b], [ca, a, b]])
        else:
            if fab and fbc:
                ab, bc = mid(a, b), mid(b, c)
                out_tris.extend([[a, ab, c], [ab, b, bc], [ab, bc, c]])
            elif fab and fca:
                ab, ca = mid(a, b), mid(c, a)
                out_tris.extend([[a, ab, ca], [ab, b, c], [ab, c, ca]])
            else:  # fbc and fca
                bc, ca = mid(b, c), mid(c, a)
                out_tris.extend([[c, ca, bc], [ca, a, b], [ca, b, bc]])
    return {"name": part.get("name", "part"), "vertices": verts,
            "triangles": out_tris}


def _select_by_scores(parts, scores_by_part, fraction):
    all_scores = [s for scores in scores_by_part for s in scores]
    if not all_scores:
        return [[] for _ in parts]
    n_select = max(1, min(len(all_scores), int(round(len(all_scores) * fraction))))
    cutoff = sorted(all_scores, reverse=True)[n_select - 1]
    masks, remaining = [], n_select
    for scores in scores_by_part:
        mask = [False] * len(scores)
        for idx in sorted(range(len(scores)), key=lambda i: (-scores[i], i)):
            if remaining <= 0:
                break
            if scores[idx] >= cutoff - 1e-12:
                mask[idx] = True
                remaining -= 1
        masks.append(mask)
    return masks


def nonuniform_subdivide(parts, fraction=0.5, seed=19):
    """Conforming non-uniform refinement: refine larger triangles + edge propagation."""
    work = _copy_parts(parts)
    scores = [[_tri_area(p["vertices"], tri) for tri in p["triangles"]] for p in work]
    masks = _select_by_scores(work, scores, fraction)
    return [_refine_marked_triangles(p, mask) for p, mask in zip(work, masks)]


def local_refine(parts, fraction=0.35, seed=23):
    """Conforming local refinement in a deterministic spatial corner region."""
    work = _copy_parts(parts)
    all_cent, per_part = [], []
    for p in work:
        verts = p["vertices"]
        part_cent = []
        for tri in p["triangles"]:
            a, b, c = (np.array(verts[i], float) for i in tri)
            cen = (a + b + c) / 3.0
            part_cent.append(cen)
            all_cent.append(cen)
        per_part.append(part_cent)
    if not all_cent:
        return work
    X = np.array(all_cent)
    hi = X.max(0)
    span = np.maximum(hi - X.min(0), 1e-12)
    # Score = closeness to the (hi,hi,hi) corner; larger score is selected.
    scores_by_part, cursor = [], 0
    for p in work:
        n = len(p["triangles"])
        scores = [-float(np.linalg.norm((X[cursor + k] - hi) / span)) for k in range(n)]
        scores_by_part.append(scores)
        cursor += n
    masks = _select_by_scores(work, scores_by_part, fraction)
    return [_refine_marked_triangles(p, mask) for p, mask in zip(work, masks)]


def random_retriangulation(parts, seed=17):
    """Split every triangle at a seeded interior barycentric point (3 triangles)."""
    rng = random.Random(seed)
    out = []
    for p in parts:
        verts = [list(v) for v in p.get("vertices") or []]
        tris = []
        for tri in p.get("triangles") or []:
            a, b, c = (np.array(verts[i], float) for i in tri)
            r1, r2 = rng.random(), rng.random()
            if r1 + r2 > 1.0:
                r1, r2 = 1.0 - r1, 1.0 - r2
            r3 = max(1.0 - r1 - r2, 1e-6)
            total = r1 + r2 + r3
            pnt = ((r1 * a + r2 * b + r3 * c) / total).tolist()
            pi = len(verts)
            verts.append(pnt)
            tris.extend([[tri[0], tri[1], pi], [tri[1], tri[2], pi],
                         [tri[2], tri[0], pi]])
        out.append({"name": p.get("name", "part"), "vertices": verts, "triangles": tris})
    return out


def nonconforming_reference(parts, fraction=0.5):
    """Old local 1-to-4 split WITHOUT edge propagation (diagnostic contrast only)."""
    work = _copy_parts(parts)
    scores = [[_tri_area(p["vertices"], tri) for tri in p["triangles"]] for p in work]
    masks = _select_by_scores(work, scores, fraction)
    out = []
    for p, mask in zip(work, masks):
        verts = p["vertices"]
        cache = {}

        def mid(i, j):
            key = _edge(i, j)
            if key not in cache:
                a, b = np.array(verts[i], float), np.array(verts[j], float)
                verts.append(((a + b) / 2.0).tolist())
                cache[key] = len(verts) - 1
            return cache[key]

        tris = []
        for tri, sel in zip(p["triangles"], mask):
            if not sel:
                tris.append(list(tri))
                continue
            a, b, c = tri
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            tris.extend([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        out.append({"name": p.get("name", "part"), "vertices": verts,
                    "triangles": tris})
    return out


def reorder_mesh(parts, seed=29):
    """Shuffle vertex order, face order and part order without changing geometry."""
    rng = random.Random(seed)
    out = []
    for p in parts:
        verts = [list(v) for v in p.get("vertices") or []]
        tris = [list(t) for t in p.get("triangles") or []]
        order = list(range(len(verts)))
        rng.shuffle(order)
        inverse = [0] * len(order)
        for new_i, old_i in enumerate(order):
            inverse[old_i] = new_i
        new_verts = [verts[old_i] for old_i in order]
        new_tris = [[inverse[t[0]], inverse[t[1]], inverse[t[2]]] for t in tris]
        rng.shuffle(new_tris)
        out.append({"name": p.get("name", "part"), "vertices": new_verts,
                    "triangles": new_tris})
    rng.shuffle(out)
    return out


def duplicate_vertices(parts):
    """Geometrically identical surface with duplicated vertex coordinates."""
    out = _copy_parts(parts)
    for p in out:
        verts = p["vertices"]
        n = len(verts)
        verts.extend([list(v) for v in verts])
        tris = []
        for k, tri in enumerate(p["triangles"]):
            if k % 2 == 0:
                tris.append([tri[0] + n, tri[1] + n, tri[2] + n])
            else:
                tris.append(list(tri))
        p["triangles"] = tris
    return out


def weld_vertices(parts, decimals=7):
    """Merge duplicate vertex coordinates and remap faces."""
    out = _copy_parts(parts)
    for p in out:
        mapping, verts, tris = {}, [], []
        for tri in p["triangles"]:
            new_tri = []
            for idx in tri:
                key = tuple(round(float(x), decimals) for x in p["vertices"][idx])
                if key not in mapping:
                    mapping[key] = len(verts)
                    verts.append(list(p["vertices"][idx]))
                new_tri.append(mapping[key])
            tris.append(new_tri)
        p["vertices"], p["triangles"] = verts, tris
    return out


def _coord_key(v, decimals):
    return tuple(round(float(x), decimals) for x in v)


def mesh_quality_diagnostics(parts, decimals=7):
    """Detect geometric T-junctions, non-manifold edges and boundary edges.

    Diagnostics are computed per part: coincident vertices from different
    assembly parts are not surface adjacency and must not masquerade as a
    T-junction of either part.
    """
    total_edges = tjunctions = boundary = nonmanifold = 0
    for p in parts:
        edges = {}
        verts = p.get("vertices") or []
        keys = [_coord_key(v, decimals) for v in verts]
        vertex_coords = set(keys)
        for tri in p.get("triangles") or []:
            if len(tri) != 3:
                continue
            ks = [keys[i] for i in tri]
            for a, b in ((ks[0], ks[1]), (ks[1], ks[2]), (ks[2], ks[0])):
                key = (a, b) if a < b else (b, a)
                edges[key] = edges.get(key, 0) + 1
        for (a, b) in edges:
            m = tuple(round((a[k] + b[k]) / 2.0, decimals) for k in range(3))
            if m in vertex_coords and m != a and m != b:
                tjunctions += 1
        total_edges += len(edges)
        boundary += sum(1 for c in edges.values() if c == 1)
        nonmanifold += sum(1 for c in edges.values() if c > 2)
    return {
        "geometric_edge_count": total_edges,
        "tjunction_count": tjunctions,
        "boundary_edge_count": boundary,
        "nonmanifold_edge_count": nonmanifold,
        "conforming": bool(tjunctions == 0 and nonmanifold == 0),
    }


def _surface_triangles(parts):
    tris = []
    for p in parts:
        verts = p.get("vertices") or []
        for tri in p.get("triangles") or []:
            if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts)
                                     for i in tri):
                tris.append(tuple(np.array(verts[i], float) for i in tri))
    return tris


def _sample_surface_points(parts, limit=250):
    pts = []
    for p in parts:
        verts = p.get("vertices") or []
        for v in verts:
            pts.append(np.array(v, float))
        for tri in p.get("triangles") or []:
            if len(tri) == 3 and all(0 <= i < len(verts) for i in tri):
                a, b, c = (np.array(verts[i], float) for i in tri)
                pts.append((a + b + c) / 3.0)
                pts.append((a + b) / 2.0)
                pts.append((b + c) / 2.0)
                pts.append((c + a) / 2.0)
    if not pts:
        return np.zeros((0, 3))
    if len(pts) > limit:
        idx = np.linspace(0, len(pts) - 1, limit).astype(int)
        pts = [pts[i] for i in idx]
    return np.array(pts, float)


def surface_hausdorff(parts_a, parts_b, sample_limit=250):
    """Symmetric sampled surface Hausdorff distance (max nearest-triangle error)."""
    tris_a, tris_b = _surface_triangles(parts_a), _surface_triangles(parts_b)
    if not tris_a or not tris_b:
        return None
    bvh_a, bvh_b = TriangleBVH(tris_a), TriangleBVH(tris_b)
    pa = _sample_surface_points(parts_a, sample_limit)
    pb = _sample_surface_points(parts_b, sample_limit)
    da = max(bvh_a.nearest_point(p)[0] for p in pb)
    db = max(bvh_b.nearest_point(p)[0] for p in pa)
    return round(float(max(da, db)), 9)


EXPRESSIONS = {
    "original": lambda parts: _copy_parts(parts),
    "random_retriangulation": random_retriangulation,
    "nonuniform_subdivision": nonuniform_subdivide,
    "local_refinement": local_refine,
    "vertex_face_reorder": reorder_mesh,
    "duplicate_vertices": duplicate_vertices,
    "duplicate_then_weld": lambda parts: weld_vertices(duplicate_vertices(parts)),
}


def apply_expression(parts, name):
    if name not in EXPRESSIONS:
        raise KeyError(name)
    return EXPRESSIONS[name](parts)