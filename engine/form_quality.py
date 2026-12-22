"""Form quality metrics computed on the evaluated (post-modifier) mesh.

These are geometric proxies for visual form, not aesthetics:
- slice roundness: a horizontal plane cuts the body; the outer loop's radial
  deviation from its best-fit circle (0 = perfect circle).
- max dihedral: largest angle between adjacent triangle normals inside a box,
  used to catch hard creases / bent-square corners on surfaces that should be
  smoothly continuous (handle arc, root transitions, body).
"""
import math
import numpy as np


def _tri_normals(points, tris):
    a = points[tris[:, 0]]
    b = points[tris[:, 1]]
    c = points[tris[:, 2]]
    n = np.cross(b - a, c - a)
    length = np.linalg.norm(n, axis=1)
    ok = length > 1e-12
    n[ok] /= length[ok, None]
    return n, ok


def max_dihedral(points, tris, box=None):
    """Largest dihedral angle in degrees over two-triangle edges inside box.

    box is [xmin, ymin, zmin, xmax, ymax, zmax] in the same coordinates as
    points; both edge endpoints must lie inside. Returns (max_deg, edge_count).
    """
    if not len(tris):
        raise ValueError("form.smooth: evaluated mesh has no triangles")
    points = np.asarray(points, float)
    tris = np.asarray(tris, int)
    if box is not None:
        lo = np.asarray(box[:3], float)
        hi = np.asarray(box[3:], float)
        inside = np.all((points >= lo) & (points <= hi), axis=1)
    else:
        inside = np.ones(len(points), bool)
    n, ok = _tri_normals(points, tris)
    incidence = {}
    for fi, t in enumerate(tris):
        if not ok[fi]:
            continue
        for k in range(3):
            u, v = int(t[k]), int(t[(k + 1) % 3])
            key = (u, v) if u < v else (v, u)
            incidence.setdefault(key, []).append(fi)
    best = 0.0
    count = 0
    for (u, v), faces in incidence.items():
        if len(faces) != 2 or not (inside[u] and inside[v]):
            continue
        d = float(np.clip(n[faces[0]] @ n[faces[1]], -1.0, 1.0))
        angle = math.degrees(math.acos(d))
        count += 1
        if angle > best:
            best = angle
    if count == 0:
        raise ValueError("form.smooth: no edges inside the declared box")
    return best, count


def _slice_segments(points, tris, axis, at):
    k = int(axis)
    d = points[:, k] - at
    # Nudge exactly-on-plane vertices to the positive side so each triangle
    # crosses cleanly without double-counting vertices.
    d = np.where(np.abs(d) < 1e-9, 1e-9, d)
    segs = []
    tri = tris
    p = points[tri]  # (T, 3, 3)
    dv = d[tri]  # (T, 3)
    crosses = ~((dv > 0).all(axis=1) | (dv < 0).all(axis=1))
    for t in np.nonzero(crosses)[0]:
        pts = []
        for i in range(3):
            j = (i + 1) % 3
            di, dj = dv[t, i], dv[t, j]
            if (di > 0) != (dj > 0):
                w = di / (di - dj)
                pts.append(p[t, i] + w * (p[t, j] - p[t, i]))
        if len(pts) == 2:
            segs.append((pts[0], pts[1]))
    return segs


def _link_loops(segs, axis):
    """Chain plane-segment endpoints into closed loops; returns 2D loops."""
    dims = [i for i in range(3) if i != axis]

    def key(pt):
        return (round(float(pt[0]), 5), round(float(pt[1]), 5), round(float(pt[2]), 5))

    adj = {}
    for i, (a, b) in enumerate(segs):
        adj.setdefault(key(a), []).append((i, b))
        adj.setdefault(key(b), []).append((i, a))
    used = set()
    loops = []
    for i, (a, b) in enumerate(segs):
        if i in used:
            continue
        used.add(i)
        loop = [a, b]
        cur = b
        closed = False
        while True:
            nxt = None
            for j, other in adj.get(key(cur), []):
                if j not in used:
                    used.add(j)
                    nxt = other
                    break
            if nxt is None:
                break
            if key(nxt) == key(a):
                closed = True
                break
            loop.append(nxt)
            cur = nxt
        if closed and len(loop) >= 3:
            arr = np.array(loop, float)
            loops.append(arr[:, dims])
    return loops


def _fit_roundness(loop2d):
    x = loop2d[:, 0]
    y = loop2d[:, 1]
    A = np.column_stack([2 * x, 2 * y, np.ones(len(x))])
    b = x * x + y * y
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy, c = sol
    r = np.hypot(x - cx, y - cy)
    mean = float(r.mean())
    if mean <= 0:
        raise ValueError("form.roundness: degenerate loop")
    return float(np.abs(r - mean).max() / mean), mean, len(loop2d)


def slice_roundness(points, tris, axis, at):
    """Roundness of the largest closed loop cut by the plane axis=at.

    Returns dict(roundness, radius, points, loops). roundness is max relative
    radial deviation from the best-fit circle (0 = perfect circle).
    """
    points = np.asarray(points, float)
    tris = np.asarray(tris, int)
    axis = "XYZ".index(axis) if isinstance(axis, str) else int(axis)
    segs = _slice_segments(points, tris, axis, float(at))
    if not segs:
        raise ValueError(f"form.roundness: plane {axis}={at:g} misses the mesh")
    loops = _link_loops(segs, axis)
    if not loops:
        raise ValueError(f"form.roundness: plane {axis}={at:g} produced no closed loops")
    best = None
    for loop in loops:
        x, y = loop[:, 0], loop[:, 1]
        area = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
        if best is None or area > best[0]:
            best = (area, loop)
    ratio, radius, n = _fit_roundness(best[1])
    return dict(roundness=ratio, radius=radius, points=n, loops=len(loops))
