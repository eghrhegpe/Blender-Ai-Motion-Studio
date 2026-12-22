"""Small non-physical XY edge projection on two frozen radial corrective keys."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from engine.geometry_structure import boundary_loops
from stride_corrective import MAIN, _correct, _strength

LEFT, RIGHT = "DrapeProjected.L", "DrapeProjected.R"
ALLOWED_CAPS = (1.30, 1.40, 1.50)
FLOOR = .78
SWEEPS = 32
ANCHOR = .015
RELAX = .9
NEIGHBORHOOD_RINGS = 2
SEED_M = .075


def _ratios(points, edges, rest):
    return np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1) / rest


def _project(base, edges, locked, side, cap):
    a, b = edges.T
    rest = np.linalg.norm(base[a] - base[b], axis=1)
    if len(rest) == 0 or np.any(rest <= 1e-8):
        raise ValueError("projected fit requires nondegenerate cage edges")
    seed = np.asarray([_correct(q, side, SEED_M, "radial") for q in base])
    active = np.linalg.norm(seed-base, axis=1) > 1e-8
    if not np.any(active):
        raise ValueError("radial reference has no seed points")
    for _ in range(NEIGHBORHOOD_RINGS):
        active[np.r_[a[active[b]], b[active[a]]]] = True
    active &= (side * base[:, 0] > 1e-7)
    active[locked] = False
    seed[~active] = base[~active]
    weights = active.astype(float)
    degree = np.maximum(np.bincount(edges.ravel(), minlength=len(base)), 1)
    pts = seed.copy()
    for _ in range(SWEEPS):
        diff = pts[a] - pts[b]
        length = np.linalg.norm(diff, axis=1)
        xy = diff[:, :2]
        g = xy / np.maximum(length[:, None], 1e-12)
        denom = (weights[a] + weights[b]) * np.sum(g*g, axis=1)
        excess = length - np.clip(length, FLOOR*rest, cap*rest)
        corr = np.zeros_like(g)
        valid = denom > 1e-10
        corr[valid] = (excess[valid]/denom[valid])[:, None]*g[valid]
        acc = np.zeros((len(base), 2))
        np.add.at(acc, a, -weights[a, None]*corr)
        np.add.at(acc, b, weights[b, None]*corr)
        pts[:, :2] += RELAX*acc/degree[:, None]
        pts[:, :2] += ANCHOR * (seed[:, :2]-pts[:, :2])
        # Stay in the same half-plane; do not move inward relative to
        # standing radial position. No body-specific collision projection.
        pts[active, 0] = side*np.maximum(side*pts[active, 0], 1e-7)
        p = base[active, :2]
        q = pts[active, :2]
        radial_deficit = np.sum((p-q)*p, axis=1)/np.sum(p*p, axis=1)
        pts[active, :2] += np.maximum(radial_deficit, 0.)[:, None]*p
        pts[~active] = base[~active]
    observed = _ratios(pts, edges, rest)
    reference = _ratios(seed, edges, rest)
    info = dict(active_vertices=int(active.sum()),
                moved_vertices=int(np.count_nonzero(np.linalg.norm(pts-base, axis=1)>1e-8)),
                baseline_ratio=[float(reference.min()), float(reference.max())],
                projected_ratio=[float(observed.min()), float(observed.max())],
                edges_above_requested_cap=int(np.count_nonzero(observed>cap+1e-5)))
    return pts, info


def install(*, cap=1.40):
    if cap not in ALLOWED_CAPS:
        raise ValueError("use one of the three preregistered projection caps")
    obj = bpy.context.scene.objects[MAIN]
    if obj.type != "MESH" or obj.data.shape_keys is not None:
        raise ValueError("open fresh fitted standing skirt to install projected keys")
    if any(abs(obj.matrix_world[i][j]-(i==j))>1e-6 for i in range(4) for j in range(4)):
        raise ValueError("requires the fitted skirt world XYZ frame")
    base = np.asarray([tuple(v.co) for v in obj.data.vertices])
    if not np.all(np.isfinite(base)):
        raise ValueError("nonfinite skirt cage")
    edges = np.asarray(sorted(tuple(sorted(e.vertices)) for e in obj.data.edges), dtype=int)
    loops = boundary_loops(len(base), [list(p.vertices) for p in obj.data.polygons])
    if len(loops) != 2 or any(not r["closed"] or r["vertices"] != 32 for r in loops):
        raise ValueError("expected two fixed 32-point control boundaries")
    locked = [i for r in loops for i in r["vertex_list"]]
    candidates = {name: _project(base, edges, locked, side, cap)
                  for name, side in ((LEFT, -1), (RIGHT, 1))}
    obj.shape_key_add(name="Basis", from_mix=False)
    for name, (pts, _) in candidates.items():
        key = obj.shape_key_add(name=name, from_mix=False)
        for p, q in zip(key.data, pts, strict=True):
            p.co = q
        key.value = 0.0
    bpy.context.view_layer.update()
    return dict(cap=cap, floor=FLOOR, sweeps=SWEEPS, anchor=ANCHOR, relax=RELAX,
                neighborhood_rings=NEIGHBORHOOD_RINGS, radial_seed_m=SEED_M,
                keys={name: info for name, (_, info) in candidates.items()},
                scope="experimental edge strain relaxation; no collision constraints or cloth simulation")


def set_pose(left, right):
    weights = {LEFT: _strength(left), RIGHT: _strength(right)}
    keys = bpy.context.scene.objects[MAIN].data.shape_keys.key_blocks
    for name, value in weights.items():
        keys[name].value = value
    bpy.context.view_layer.update()
    return weights
