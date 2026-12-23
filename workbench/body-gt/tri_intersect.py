"""Triangle self-intersection predicate shared by offline probes and Blender runs.

One implementation for the whole body/garment line:

  * exact edge-triangle test (Möller–Trumbore segments, both directions) — the same
    predicate E5/E8/E9 used for sock numbers;
  * uniform-grid candidate prefilter on triangle AABBs (pure NumPy, so it also runs
    inside Blender, which has no scipy);
  * pairs sharing a vertex are skipped (fan triangulation is not a fold).

`e5_independent_sock` and `e3_foot_quality` both delegate here, so a count reported
by any probe means exactly the same thing.

History: `e3_foot_quality.self_intersections` used a voxel + SAT test that required
strict overlap on *every* candidate axis. Two crossing sheets have zero overlap
along the sheet normal, so that test silently rejected real folds (a synthetic
crossing case returned 0). The E3.2 self-intersection column therefore undercounts;
E5/E8/E9 sock numbers never used it and are unaffected.
"""
from __future__ import annotations

import numpy as np

EPS_T = 1e-9


def seg_tri_hit(p0, p1, tri, eps=EPS_T) -> bool:
    e1 = tri[1] - tri[0]
    e2 = tri[2] - tri[0]
    d = p1 - p0
    h = np.cross(d, e2)
    a = float(np.dot(e1, h))
    if abs(a) < eps:
        return False
    f = 1.0 / a
    s = p0 - tri[0]
    u = f * float(np.dot(s, h))
    if u < -1e-9 or u > 1 + 1e-9:
        return False
    q = np.cross(s, e1)
    v = f * float(np.dot(d, q))
    if v < -1e-9 or u + v > 1 + 1e-9:
        return False
    t = f * float(np.dot(e2, q))
    return EPS_T < t < 1 - EPS_T


def tri_tri(t1, t2) -> bool:
    for i in range(3):
        if seg_tri_hit(t1[i], t1[(i + 1) % 3], t2):
            return True
        if seg_tri_hit(t2[i], t2[(i + 1) % 3], t1):
            return True
    return False


def _candidate_pairs(T: np.ndarray, cell: float) -> list[tuple[int, int]]:
    lo, hi = T.min(1), T.max(1)
    origin = lo.min(0)
    lo_c = np.floor((lo - origin) / cell).astype(np.int64)
    hi_c = np.floor((hi - origin) / cell).astype(np.int64)
    buckets: dict[tuple[int, int, int], list[int]] = {}
    for i in range(len(T)):
        for x in range(lo_c[i, 0], hi_c[i, 0] + 1):
            for y in range(lo_c[i, 1], hi_c[i, 1] + 1):
                for z in range(lo_c[i, 2], hi_c[i, 2] + 1):
                    buckets.setdefault((x, y, z), []).append(i)
    pairs: set[tuple[int, int]] = set()
    for ids in buckets.values():
        if len(ids) < 2:
            continue
        for m in range(len(ids)):
            a = ids[m]
            for n in range(m + 1, len(ids)):
                b = ids[n]
                pairs.add((a, b) if a < b else (b, a))
    return sorted(pairs)


def pairs_from_tris(T: np.ndarray, tri_vertex_sets: list[set[int]] | None = None,
                    cell: float | None = None) -> list[tuple[int, int]]:
    """Exact intersecting triangle pairs (indices into T)."""
    T = np.asarray(T, dtype=np.float64)
    if len(T) < 2:
        return []
    if tri_vertex_sets is None:
        tri_vertex_sets = [set() for _ in range(len(T))]
    if cell is None:
        extent = T.max(0) - T.min(0)
        cell = max(float(np.max(extent)) / 24.0, 1e-4)
    hits = []
    for a, b in _candidate_pairs(T, cell):
        if tri_vertex_sets[a] & tri_vertex_sets[b]:
            continue
        if tri_tri(T[a], T[b]):
            hits.append((a, b))
    return hits


def self_intersections(v, tris, grid=None, max_report=400, eps=EPS_T):
    """Non-adjacent intersecting triangle pairs of one mesh.

    Returns {"self_intersections": int, "self_intersection_pairs": [(i, j), ...]}.
    `grid` is the candidate cell size in model units; None picks one from the extent.
    `eps` is kept for call-site compatibility (the exact test keeps its own tolerance).
    """
    v = np.asarray(v, dtype=np.float64)
    tris = np.asarray(tris, dtype=np.int64)
    T = v[tris]
    sets = [set(map(int, t)) for t in tris]
    hits = pairs_from_tris(T, sets, cell=grid)
    return {"self_intersections": int(len(hits)), "self_intersection_pairs": hits[:max_report]}


def count(v, tris, grid=None) -> int:
    return self_intersections(v, tris, grid=grid)["self_intersections"]