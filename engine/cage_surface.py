"""Exact closest point on the previous low-poly cage surface, pruned with a point grid.

The naive loop evaluated every vertex against every triangle (O(V*T)); modifier
snapshots made that a multi-second hotspot. Vertices are bucketed into grid cells,
each triangle only tests vertices in cells touching its bounding box, and any vertex
still farther than one cell is finished by the full scan. Ties keep the smallest
triangle index, so results match the reference loop.
"""
import numpy as np

DIVISIONS = 32


def _evaluate(A, nz, P, pts, tris, best, best_k, BP, BN):
    for k in tris:
        a0, b, c = A[k]
        ab = b-a0; ac = c-a0
        Qp = P[pts]
        ap = Qp-a0
        d1 = ab@ab; d2 = ab@ac; d3 = ac@ac; det = d1*d3-d2*d2
        r1 = ap@ab; r2 = ap@ac
        s = (d3*r1-d2*r2)/det; t = (d1*r2-d2*r1)/det
        q = a0+s[:, None]*ab+t[:, None]*ac
        d = np.where((s >= 0) & (t >= 0) & (s+t <= 1), np.linalg.norm(Qp-q, axis=1), 1e9); Q = q
        for S0, E0 in ((a0, b), (b, c), (c, a0)):
            dv = E0-S0; tt = np.clip(((Qp-S0)@dv)/(dv@dv), 0, 1)
            Qe = S0+tt[:, None]*dv; de = np.linalg.norm(Qp-Qe, axis=1)
            m = de < d; d = np.where(m, de, d); Q = np.where(m[:, None], Qe, Q)
        cur = best[pts]
        m = (d < cur) | ((d == cur) & (d < 1e9) & (k < best_k[pts]))
        if m.any():
            hit = pts[m]
            BP[hit] = Q[m]; BN[hit] = nz[k]
            best[hit] = d[m]; best_k[hit] = k


def closest_cage_surface(A, N, P, divisions=DIVISIONS):
    A = np.asarray(A); N = np.asarray(N); P = np.asarray(P)
    nz = N[:, 0]/np.maximum(np.linalg.norm(N[:, 0], axis=1, keepdims=True), 1e-9)
    best = np.full(len(P), 1e9); best_k = np.full(len(P), len(A))
    BP = np.zeros_like(P); BN = np.zeros_like(P)
    if len(A) == 0 or len(P) == 0:
        return BP, BN
    lo = A.reshape(-1, 3).min(0); hi = A.reshape(-1, 3).max(0)
    s = max(float((hi-lo).max())/divisions, 1e-6)
    def cells(points):
        return np.floor((points-lo)/s).astype(np.int64)
    point_grid = {}
    for idx, cell in enumerate(map(tuple, cells(P).tolist())):
        point_grid.setdefault(cell, []).append(idx)
    tlo = cells(A.min(1)); thi = cells(A.max(1))
    for k in range(len(A)):
        pts = []
        for x in range(tlo[k, 0]-1, thi[k, 0]+2):
            for y in range(tlo[k, 1]-1, thi[k, 1]+2):
                for z in range(tlo[k, 2]-1, thi[k, 2]+2):
                    found = point_grid.get((x, y, z))
                    if found:
                        pts.extend(found)
        if pts:
            _evaluate(A, nz, P, np.array(pts, dtype=np.int64), (k,), best, best_k, BP, BN)
    far = np.nonzero(best >= s)[0]
    if len(far):
        _evaluate(A, nz, P, far, range(len(A)), best, best_k, BP, BN)
    return BP, BN