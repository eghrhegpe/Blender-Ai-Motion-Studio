"""Shared triangle/bounds helpers for zero-rule structure research modules."""
import numpy as np


def tri_infos(parts, axes=None):
    rows = []
    tid = 0
    for pidx, part in enumerate(parts):
        verts = part.get("vertices") or []
        for tri in part.get("triangles") or []:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts)
                                    for i in tri):
                continue
            a, b, c = (np.array(verts[i], float) for i in tri)
            if axes is not None:
                a = np.array([float(np.dot(a, ax)) for ax in axes])
                b = np.array([float(np.dot(b, ax)) for ax in axes])
                c = np.array([float(np.dot(c, ax)) for ax in axes])
            rows.append({"tid": tid, "part": pidx, "a": a, "b": b, "c": c,
                         "centroid": (a + b + c) / 3.0})
            tid += 1
    return rows


def model_bounds(parts, axes=None):
    pts = []
    for p in parts:
        for v in p.get("vertices") or []:
            pv = np.array(v, float)
            if axes is not None:
                pv = np.array([float(np.dot(pv, ax)) for ax in axes])
            pts.append(pv)
    if not pts:
        return np.zeros(3), 1.0
    X = np.array(pts, float)
    lo = X.min(0)
    hi = X.max(0)
    scale = float(np.max(hi - lo))
    return lo, max(scale, 1e-9)


# Backwards-compatible private aliases used by early prototypes.
_tri_info = tri_infos
_model_bounds = model_bounds
