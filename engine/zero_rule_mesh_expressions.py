"""Standalone deterministic mesh-expression perturbations (round-15 study).

Geometry is unchanged; only triangle organization, vertex sharing, local
density and ordering change.  No production module imports this file.
"""
import copy
import random

import numpy as np


def _copy_parts(parts):
    return [{"name": p.get("name", f"part_{i}"),
             "vertices": [list(v) for v in p.get("vertices") or []],
             "triangles": [list(t) for t in p.get("triangles") or []]}
            for i, p in enumerate(parts)]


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


def nonuniform_subdivide(parts, fraction=0.5, seed=19):
    """Subdivide only triangles above the median centroid projection / area mix."""
    out = _copy_parts(parts)
    rng = random.Random(seed)
    for p in out:
        verts = p["vertices"]
        tris = []
        # Select by a geometry-invariant size/position score; deterministic seeded tie.
        areas = []
        for tri in p["triangles"]:
            a, b, c = (np.array(verts[i], float) for i in tri)
            areas.append(float(np.linalg.norm(np.cross(b - a, c - a))))
        threshold = float(np.percentile(areas, 100.0 * (1.0 - fraction))) if areas else 0.0
        mids = {}

        def mid(i, j):
            key = (min(i, j), max(i, j))
            if key not in mids:
                a, b = np.array(verts[i], float), np.array(verts[j], float)
                verts.append(((a + b) / 2.0).tolist())
                mids[key] = len(verts) - 1
            return mids[key]

        for tri, score in zip(p["triangles"], areas):
            do_split = score > threshold or (score == threshold and rng.random() < 0.5)
            if not do_split:
                tris.append(list(tri))
                continue
            a, b, c = tri
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            tris.extend([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        p["triangles"] = tris
    return out


def local_refine(parts, fraction=0.35, seed=23):
    """Locally refine triangles in a deterministic spatial corner region."""
    out = _copy_parts(parts)
    rng = random.Random(seed)
    all_cent = []
    for p in out:
        verts = p["vertices"]
        for tri in p["triangles"]:
            a, b, c = (np.array(verts[i], float) for i in tri)
            all_cent.append((a + b + c) / 3.0)
    if not all_cent:
        return out
    X = np.array(all_cent)
    lo, hi = X.min(0), X.max(0)
    span = np.maximum(hi - lo, 1e-12)
    # Rank triangles by distance to the (hi,hi,hi) corner; refine the nearest fraction.
    score = np.linalg.norm((X - hi) / span, axis=1)
    cutoff = np.sort(score)[max(0, min(len(score) - 1, int(len(score) * fraction) - 1))]
    cursor = 0
    for p in out:
        verts = p["vertices"]
        mids = {}

        def mid(i, j):
            key = (min(i, j), max(i, j))
            if key not in mids:
                a, b = np.array(verts[i], float), np.array(verts[j], float)
                verts.append(((a + b) / 2.0).tolist())
                mids[key] = len(verts) - 1
            return mids[key]

        tris = []
        for tri in p["triangles"]:
            s = score[cursor]
            cursor += 1
            if s > cutoff + 1e-12:
                tris.append(list(tri))
                continue
            a, b, c = tri
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            tris.extend([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        p["triangles"] = tris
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