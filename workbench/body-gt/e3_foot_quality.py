"""E3 quality pass: foot capacity (E3.1), mesh quality (E3.2), animation stability (E3.3).

Follow-up to e3_topology_transfer.py.  The stylised SDF leg (C-fit Anny leg, then
narrower ankle / fuller calf / slimmer knee) is reused unchanged; this script asks
three questions the first E3 round left open:

  E3.1  Foot capacity: the baseline analytic foot is one ellipsoid (no toes), which
        caused all 32 residual triangle flips.  Compare three target SDFs with the
        same topology-transfer optimiser:
          ellipsoid   one smooth foot ellipsoid (baseline, = previous E3 target)
          toes        baseline ellipsoid + five rounded-cone toe primitives
          template    independent foot template SDF (heel + midfoot/arch + ball +
                      five toes, flat sole plane, smooth-unioned to the leg shaft)
        Accept: flips in the foot drop to zero; toe outline / forefoot width / heel /
        midfoot residual reported separately.

  E3.2  Mesh quality: quad aspect (max/min edge), diagonal ratio, warp angle,
        edge-length and quad-area ratios, local deformation-gradient singular values
        (in-plane stretch, anisotropy), non-adjacent self-intersections, plus the top
        cut-ring planarity / perimeter / local edge lengths.

  E3.3  Anatomy + animation: knee / ankle joint centres read from posed bone matrices,
        heel / toe / ball landmarks before and after transfer; poses knee 40/60/90,
        ankle plantar/dorsiflexion +/-20, ankle inversion/eversion +/-15, and the
        same-leg hip 30 -> knee 60 -> ankle 20 chain.  For each pose (neutral leg and
        transferred leg): flips, edge stretch, area, Jacobian anisotropy,
        self-intersections.

Usage:
    python workbench/body-gt/e3_foot_quality.py --out workbench/body-gt/out/e3q
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import anny
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))

import body_metrics as bm  # noqa: E402
from body_sdf import leg_experiment as le  # noqa: E402
from body_sdf import metrics as sdfm  # noqa: E402
from body_sdf.sdf import LegSDF, _v, sd_round_cone, sd_ellipsoid, smin, SMOOTH_K  # noqa: E402
import e3_topology_transfer as e3  # noqa: E402

Z_CUT = e3.Z_CUT
RES = e3.RES
GROUND_Z = -0.866

# Toe primitives fitted to the neutral Anny right foot: each toe's (centre, radii)
# from the x/y/z bounding box of its vertices (medial big toe is the widest/longest).
TOE_ELLIPSOIDS = [
    ((0.1480, -0.1596, -0.8475), (0.0170, 0.0304, 0.0188)),
    ((0.1741, -0.1616, -0.8488), (0.0091, 0.0278, 0.0151)),
    ((0.1896, -0.1547, -0.8496), (0.0065, 0.0260, 0.0132)),
    ((0.2020, -0.1458, -0.8500), (0.0061, 0.0209, 0.0121)),
    ((0.2150, -0.1394, -0.8500), (0.0070, 0.0138, 0.0111)),
]


class ShaftSDF:
    """LegSDF without the foot ellipsoid (thigh + calf + calf muscle only)."""

    def __init__(self, base):
        self.v = base.v

    def sdf(self, p):
        v = self.v
        g = {k: _v(v[k]) for k in ("hip_r", "knee_r", "ankle_r")}
        hip = _v([v["hip_x"], v["hip_y"], v["hip_z"]])
        knee = _v([v["knee_x"], v["knee_y"], v["knee_z"]])
        ankle = _v([v["ankle_x"], v["ankle_y"], v["ankle_z"]])
        calf_c = _v([v["calf_x"], v["calf_y"], v["calf_z"]])
        calf_r = _v([v["calf_rx"], v["calf_ry"], v["calf_rz"]])
        d = smin(sd_round_cone(p, hip, knee, g["hip_r"], g["knee_r"]),
                 sd_round_cone(p, knee, ankle, g["knee_r"], g["ankle_r"]), SMOOTH_K)
        d = smin(d, sd_ellipsoid(p, calf_c, calf_r), SMOOTH_K)
        return d


def toes_sdf(p, k=0.006):
    d = None
    for c, r in TOE_ELLIPSOIDS:
        dt = sd_ellipsoid(p, _v(c), _v(r))
        d = dt if d is None else smin(d, dt, k)
    return d


def template_foot_sdf(p):
    """Independent foot template SDF: heel + instep + sole/arch + ball + five toe
    ellipsoids, flat sole plane at GROUND_Z (4 mm arch lift at the sole ellipsoid)."""
    d_heel = sd_ellipsoid(p, _v([0.1785, 0.025, -0.846]), _v([0.031, 0.032, 0.022]))
    d_instep = sd_ellipsoid(p, _v([0.176, -0.035, -0.812]), _v([0.038, 0.062, 0.027]))
    d_sole = sd_ellipsoid(p, _v([0.176, -0.045, -0.843]), _v([0.036, 0.048, 0.019]))
    d_ball = sd_ellipsoid(p, _v([0.176, -0.112, -0.847]), _v([0.0475, 0.034, 0.021]))
    d = smin(d_heel, d_instep, 0.010)
    d = smin(d, d_sole, 0.010)
    d = smin(d, d_ball, 0.012)
    d = smin(d, toes_sdf(p, k=0.006), 0.008)
    # keep z >= GROUND_Z inside (flat sole); the sole ellipsoid lifts the arch by ~4 mm
    return torch.maximum(d, GROUND_Z - p[:, 2])


class TargetSDF:
    def __init__(self, base, mode, z_cut=Z_CUT):
        self.base = base
        self.mode = mode
        self.z_cut = z_cut
        self.shaft = ShaftSDF(base)

    def raw(self, p):
        if self.mode == "ellipsoid":
            return self.base.sdf(p)
        if self.mode == "toes":
            d = smin(self.base.sdf(p), toes_sdf(p, 0.006), 0.008)
            return torch.maximum(d, GROUND_Z - p[:, 2])
        if self.mode == "template":
            return smin(self.shaft.sdf(p), template_foot_sdf(p), 0.018)
        raise ValueError(self.mode)

    def sdf(self, p):
        return torch.maximum(self.raw(p), p[:, 2] - self.z_cut)


# ---------------------------------------------------------------- E3.2 metrics
def jacobian_metrics(v_new, quads, rest_v):
    """Per-triangle 3D deformation gradient singular values from the known rest/current mesh."""
    tris = e3.fan_tris(quads)
    r0, r1, r2 = rest_v[tris[:, 0]], rest_v[tris[:, 1]], rest_v[tris[:, 2]]
    n0, n1, n2 = v_new[tris[:, 0]], v_new[tris[:, 1]], v_new[tris[:, 2]]
    Er = np.stack([r1 - r0, r2 - r0], axis=1)  # (T,2,3)
    En = np.stack([n1 - n0, n2 - n0], axis=1)
    G = Er @ Er.transpose(0, 2, 1) + 1e-18 * np.eye(2)
    F = En.transpose(0, 2, 1) @ np.linalg.inv(G) @ Er  # (T,3,3)
    S = np.linalg.svd(F, compute_uv=False)[:, :2]  # in-plane stretches, descending
    s1 = np.clip(S[:, 0], 1e-9, None)
    s2 = np.clip(S[:, 1], 1e-9, None)
    aniso = s1 / s2
    return {
        "s1_p05": round(float(np.percentile(s1, 5)), 4),
        "s1_p50": round(float(np.median(s1)), 4),
        "s1_p95": round(float(np.percentile(s1, 95)), 4),
        "s2_p05": round(float(np.percentile(s2, 5)), 4),
        "s2_p50": round(float(np.median(s2)), 4),
        "s2_min": round(float(s2.min()), 4),
        "anisotropy_p50": round(float(np.median(aniso)), 3),
        "anisotropy_p95": round(float(np.percentile(aniso, 95)), 3),
        "anisotropy_max": round(float(aniso.max()), 3),
    }


def extra_quad_metrics(v_new, quads, rest_v):
    v = v_new
    q = v[quads]
    edges = np.stack([np.linalg.norm(q[:, (i + 1) % 4] - q[:, i], axis=1) for i in range(4)], axis=1)
    ratio = edges.max(1) / np.maximum(edges.min(1), 1e-30)
    d02 = np.linalg.norm(q[:, 0] - q[:, 2], axis=1)
    d13 = np.linalg.norm(q[:, 1] - q[:, 3], axis=1)
    diag_ratio = np.minimum(d02, d13) / np.maximum(np.maximum(d02, d13), 1e-30)

    def warp(vv):
        qq = vv[quads]
        n1 = np.cross(qq[:, 1] - qq[:, 0], qq[:, 2] - qq[:, 0])
        n2 = np.cross(qq[:, 2] - qq[:, 0], qq[:, 3] - qq[:, 0])
        c = (n1 * n2).sum(1) / (np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1) + 1e-30)
        return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))

    w_new = warp(v)
    w_rest = warp(rest_v)
    return {
        "quad_edge_aspect_p50": round(float(np.median(ratio)), 3),
        "quad_edge_aspect_p95": round(float(np.percentile(ratio, 95)), 3),
        "quad_edge_aspect_max": round(float(ratio.max()), 3),
        "quad_edge_aspect_gt4": int((ratio > 4.0).sum()),
        "diagonal_ratio_p05": round(float(np.percentile(diag_ratio, 5)), 3),
        "diagonal_ratio_p50": round(float(np.median(diag_ratio)), 3),
        "warp_deg_p50": round(float(np.median(w_new)), 2),
        "warp_deg_p95": round(float(np.percentile(w_new, 95)), 2),
        "warp_deg_max": round(float(w_new.max()), 2),
        "rest_warp_deg_p50": round(float(np.median(w_rest)), 2),
        "rest_warp_deg_p95": round(float(np.percentile(w_rest, 95)), 2),
    }


def self_intersections(v, tris, grid=0.02, max_report=400, eps=2e-5):
    """Non-adjacent triangle pairs with > eps penetration (vectorised SAT test).

    eps (0.02 mm) keeps shared-position seam / touching triangles out.  The fan
    triangulation itself is not counted because pairs sharing a vertex are skipped.
    """
    pts = v[tris]
    lo, hi = pts.min(1), pts.max(1)
    cells = np.floor((pts.mean(1) - pts.min()) / grid).astype(int)
    buckets = {}
    for i, c in enumerate(map(tuple, cells)):
        buckets.setdefault(c, []).append(i)
    offsets = [(0, 0, 0)]
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if (dx, dy, dz) > (0, 0, 0):
                    offsets.append((dx, dy, dz))
    pairs = []
    tri_sets = [set(map(int, t)) for t in tris]
    for key, ka in buckets.items():
        for dx, dy, dz in offsets:
            kb = buckets.get((key[0] + dx, key[1] + dy, key[2] + dz))
            if not kb:
                continue
            for a in ka:
                for b in kb:
                    if b <= a:
                        continue
                    if len(tri_sets[a] & tri_sets[b]) > 0:
                        continue
                    if np.any(hi[a] < lo[b] + eps) or np.any(hi[b] < lo[a] + eps):
                        continue
                    pairs.append((a, b))
    if not pairs:
        return {"self_intersections": 0, "self_intersection_pairs": []}
    ia = np.array([p[0] for p in pairs])
    ib = np.array([p[1] for p in pairs])
    P, Q = pts[ia], pts[ib]
    axes = [np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]),
            np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])]
    for i in range(3):
        ei = P[:, (i + 1) % 3] - P[:, i]
        for j in range(3):
            ej = Q[:, (j + 1) % 3] - Q[:, j]
            axes.append(np.cross(ei, ej))
    alive = np.ones(len(P), dtype=bool)
    for a in axes:
        n = np.linalg.norm(a, axis=1)
        valid = n > 1e-12
        an = a / np.maximum(n, 1e-12)[:, None]
        pp = np.einsum("mij,mj->mi", P, an)
        qq = np.einsum("mij,mj->mi", Q, an)
        overlap = np.minimum(pp.max(1), qq.max(1)) - np.maximum(pp.min(1), qq.min(1))
        alive &= (~valid) | (overlap > eps)
        if not alive.any():
            break
    idx = np.where(alive)[0]
    hits = [(int(ia[k]), int(ib[k])) for k in idx]
    return {"self_intersections": int(len(hits)), "self_intersection_pairs": hits[:max_report]}


def ring_metrics(v_rest, v_new, quads):
    edges, mult = e3.edge_struct(quads)
    sel = edges[mult == 1]  # the leg mesh has a single boundary loop (jagged staircase top cut)
    # order the boundary loop
    adj = {}
    for a, b in sel:
        adj.setdefault(int(a), []).append(int(b))
        adj.setdefault(int(b), []).append(int(a))
    start = int(sel[0, 0])
    loop = [start]
    prev = None
    cur = start
    while True:
        nxts = [x for x in adj[cur] if x != prev]
        nxt = nxts[0]
        if nxt == start or nxt in loop:
            break
        loop.append(nxt)
        prev, cur = cur, nxt
        if len(loop) > len(adj) + 1:
            break
    loop = np.array(loop, dtype=np.int64)

    def stats(v):
        p = v[loop]
        c = p.mean(0)
        d = np.linalg.norm(p - c, axis=1)
        # plane fit (smallest singular vector)
        _, _, vh = np.linalg.svd(p - c, full_matrices=False)
        nrm = vh[2]
        plane = (p - c) @ nrm
        seg = np.linalg.norm(p - np.roll(p, -1, axis=0), axis=1)
        # shoelace area in XY
        x, y = p[:, 0], p[:, 1]
        area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
        r = np.linalg.norm(p[:, :2] - c[:2], axis=1)
        return (c, d, plane, seg, area, r)

    c0, d0, pl0, seg0, a0, r0 = stats(v_rest)
    c1, d1, pl1, seg1, a1, r1 = stats(v_new)
    seg_ratio = seg1 / np.maximum(seg0, 1e-30)
    return {
        "ring_vertices": int(len(loop)),
        "rest_perimeter_mm": round(float(seg0.sum() * 1000), 2),
        "new_perimeter_mm": round(float(seg1.sum() * 1000), 2),
        "perimeter_ratio": round(float(seg1.sum() / seg0.sum()), 4),
        "new_z_range_mm": round(float((v_new[loop, 2].max() - v_new[loop, 2].min()) * 1000), 3),
        "rest_z_range_mm": round(float((v_rest[loop, 2].max() - v_rest[loop, 2].min()) * 1000), 3),
        "rest_z_min_mm": round(float(v_rest[loop, 2].min() * 1000), 2),
        "rest_z_max_mm": round(float(v_rest[loop, 2].max() * 1000), 2),
        "new_z_mean_minus_cut_mm": round(float((v_new[loop, 2].mean() - Z_CUT) * 1000), 3),
        "new_plane_rms_mm": round(float(np.sqrt((pl1 ** 2).mean()) * 1000), 3),
        "rest_plane_rms_mm": round(float(np.sqrt((pl0 ** 2).mean()) * 1000), 3),
        "edge_len_ratio_min": round(float(seg_ratio.min()), 4),
        "edge_len_ratio_p05": round(float(np.percentile(seg_ratio, 5)), 4),
        "edge_len_ratio_p50": round(float(np.median(seg_ratio)), 4),
        "edge_len_ratio_max": round(float(seg_ratio.max()), 4),
        "local_edge_cv_new": round(float(seg1.std() / seg1.mean()), 4),
        "local_edge_cv_rest": round(float(seg0.std() / seg0.mean()), 4),
        "radial_std_mm_new": round(float(r1.std() * 1000), 3),
        "radial_std_mm_rest": round(float(r0.std() * 1000), 3),
        "xy_area_ratio": round(float(a1 / a0), 4),
        "centroid_shift_mm": round(float(np.linalg.norm(c1 - c0) * 1000), 3),
    }


def foot_metrics(target, target_v, target_f, v_new, tris):
    """Regional residuals (candidate->target SDF, target->candidate mesh), widths, extents."""
    pts = bm.sample_surface(v_new, tris, 12000, np.random.default_rng(7))
    with torch.no_grad():
        d = target.sdf(torch.from_numpy(pts.astype(np.float32))).abs().numpy() * 1000.0
    # target -> candidate mesh distance (does the candidate reach target toes?)
    tpts = bm.sample_surface(target_v, target_f, 15000, np.random.default_rng(8))
    cand_tree = cKDTree(pts)
    d_tc = cand_tree.query(tpts)[0] * 1000.0

    def region(p):
        y, z = p[:, 1], p[:, 2]
        foot = z < -0.78
        return {
            "foot": foot,
            "toes": foot & (y < -0.148),
            "forefoot": foot & (y >= -0.148) & (y < -0.06),
            "midfoot_arch": foot & (y >= -0.06) & (y < -0.005),
            "heel": foot & (y >= -0.005),
        }

    res = {}
    rc = region(pts)
    rt = region(tpts)
    for k, m in rc.items():
        vals = d[m]
        vals_tc = d_tc[rt[k]]
        res[k] = {
            "cand_pts": int(m.sum()),
            "sdf_res_mean_mm": round(float(vals.mean()), 3) if len(vals) else None,
            "sdf_res_p95_mm": round(float(np.percentile(vals, 95)), 3) if len(vals) else None,
            "sdf_res_max_mm": round(float(vals.max()), 3) if len(vals) else None,
            "target_to_cand_mean_mm": round(float(vals_tc.mean()), 3) if len(vals_tc) else None,
            "target_to_cand_p95_mm": round(float(np.percentile(vals_tc, 95)), 3) if len(vals_tc) else None,
        }

    def extents(v):
        f = v[v[:, 2] < -0.78]
        y, x, z = f[:, 1], f[:, 0], f[:, 2]
        out = {
            "foot_length_mm": round(float((y.max() - y.min()) * 1000), 2),
            "foot_x_range_mm": round(float((x.max() - x.min()) * 1000), 2),
            "toe_tip_y_mm": round(float(y.min() * 1000), 2),
            "heel_back_y_mm": round(float(y.max() * 1000), 2),
            "foot_z_top_mm": round(float(z.max() * 1000), 2),
        }
        for name, (y0, y1) in {"ball": (-0.125, -0.095), "arch": (-0.06, -0.02),
                               "heel": (0.005, 0.03)}.items():
            m = (y >= y0) & (y <= y1)
            if m.any():
                out[f"{name}_width_mm"] = round(float((x[m].max() - x[m].min()) * 1000), 2)
                out[f"{name}_zmin_mm"] = round(float(z[m].min() * 1000), 2)
        return out

    return {"regions": res, "target_extents": extents(target_v), "cand_extents": extents(v_new)}


def flip_regions(v_rest, v_new, tris, edges):
    def reg(p):
        y, z = p[:, 1], p[:, 2]
        foot = z < -0.78
        return {"shaft": z >= -0.78, "foot": foot, "toes": foot & (y < -0.148),
                "forefoot": foot & (y >= -0.148) & (y < -0.06),
                "midfoot": foot & (y >= -0.06) & (y < -0.005),
                "heel": foot & (y >= -0.005)}
    return e3.orientation_flips(v_rest, v_new, tris, edges, region_vertex_mask=reg)


def fast_mask(v, f, view, bounds, res):
    """PIL rasterised silhouette mask (same pixel grid convention as sdfm.silhouette_mask)."""
    from PIL import Image, ImageDraw
    uv = np.stack([v[:, 0], v[:, 2]], 1) if view == "front" else np.stack([v[:, 1], v[:, 2]], 1)
    u0, u1, z0, z1 = bounds
    cols = int(round((u1 - u0) / res)) + 1
    rows = int(round((z1 - z0) / res)) + 1
    im = Image.new("L", (cols, rows), 0)
    dr = ImageDraw.Draw(im)
    c = (uv[:, 0] - u0) / res
    r = (z1 - uv[:, 1]) / res
    tri = np.stack([c[f], r[f]], axis=-1)
    for t in tri:
        dr.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=1)
    return np.asarray(im, dtype=bool)


def fast_silhouette_metrics(v, tris, tv, tf, bnd):
    out = {}
    for view in ("front", "side"):
        b = bnd[view]
        mg = fast_mask(v, tris, view, b, RES)
        mt = fast_mask(tv, tf, view, b, RES)
        out[f"iou_{view}"] = round(sdfm.iou(mg, mt), 4)
        pg = sdfm.section_profile(mg, b, RES, e3.HEIGHTS)
        pt = sdfm.section_profile(mt, b, RES, e3.HEIGHTS)
        errs = [abs(pg[z][0] - pt[z][0]) for z in pg]
        out[f"width_mae_mm_{view}"] = round(float(np.mean(errs)) * 1000.0, 2)
        if view == "front":
            out["target_widths_mm"] = {str(z): round(pt[z][0] * 1000, 1) for z in pt}
            out["candidate_widths_mm"] = {str(z): round(pg[z][0] * 1000, 1) for z in pg}
    return out


def foot_silhouette_iou(v_new, tris, tv, tf, bnd):
    """Foot-only silhouette IoU (z in [-0.87, -0.78]) in front and side views."""
    out = {}
    for view in ("front", "side"):
        b = (bnd[view][0], bnd[view][1], -0.872, -0.778)
        def sub(vv, ff):
            z = vv[:, 2]
            keep = np.any((z[ff] < -0.77) & (z[ff] > -0.88), axis=1)
            return ff[keep]
        mg = fast_mask(v_new, sub(v_new, tris), view, b, RES)
        mt = fast_mask(tv, sub(tv, tf), view, b, RES)
        out[f"foot_iou_{view}"] = round(sdfm.iou(mg, mt), 4)
    return out


def transfer_with_boundary(styled, z_cut, v_rest, quads, outer=50, inner=20, lr=0.002,
                           lam_arap=1.0, boundary_weight=0.25, eps_m=0.0005):
    """Same topology transfer as e3.transfer_anneal, plus a separate mean boundary
    residual (raw SDF + |z - z_cut|).  The original script folded boundary vertices into
    the all-vertex mean, giving the 34-vertex ring only a 34/1635 weight."""
    v0 = torch.tensor(v_rest, dtype=torch.float32)
    edges, mult = e3.edge_struct(quads)
    boundary = np.zeros(len(v_rest), dtype=bool)
    boundary[edges[mult == 1].ravel()] = True
    bmask = torch.tensor(boundary)
    src = torch.tensor(np.concatenate([edges[:, 0], edges[:, 1]]), dtype=torch.long)
    dst = torch.tensor(np.concatenate([edges[:, 1], edges[:, 0]]), dtype=torch.long)
    e0 = v0[src] - v0[dst]

    def smooth_abs(d):
        return torch.sqrt(d * d + eps_m * eps_m) * 1000.0

    disp = torch.zeros_like(v0, requires_grad=True)
    opt = torch.optim.Adam([disp], lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=outer * inner, eta_min=lr * 0.1)
    R = torch.eye(3).unsqueeze(0).repeat(len(v_rest), 1, 1)
    for o in range(outer):
        with torch.no_grad():
            R = e3.arap_rotations(v0 + disp, v0, src, dst)
        for i in range(inner):
            opt.zero_grad()
            v = v0 + disp
            e = v[src] - v[dst]
            r = e - (R[src] @ e0.unsqueeze(-1)).squeeze(-1)
            arap = torch.sqrt((r * r).sum(dim=1).mean() + 1e-16) * 1000.0
            de = smooth_abs(styled.sdf(v)).mean()
            if boundary_weight > 0:
                vb = v[bmask]
                db = smooth_abs(styled.raw(vb)) + (vb[:, 2] - z_cut).abs() * 1000.0
                de = de + boundary_weight * db.mean()
            loss = de + lam_arap * arap
            loss.backward()
            opt.step()
            sched.step()
    return (v0 + disp).detach().numpy().astype(np.float64)


# ---------------------------------------------------------------- E3.3 poses
def build_pose(Q, chain, parent, moves):
    """moves: list of (joint_idx, axis 'x'|'y'|'z', degrees, pivot_mode)."""
    from probe_anny_reference import descendants
    W = Q.copy()
    for joint, axis, deg in moves:
        h = W[joint, :3, 3].copy()
        t = math.radians(deg)
        c, s = math.cos(t), math.sin(t)
        if axis == "x":
            R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        elif axis == "y":
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        else:
            R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        C = np.eye(4)
        C[:3, :3] = R
        C[:3, 3] = h - R @ h
        idx = descendants(int(joint), parent)
        W[idx] = C @ W[idx]
    return W


def pose_quality(v_base, posed, quads, tris, edges, knee_z_band=None):
    q = e3.quad_quality(posed, quads, rest_v=v_base)
    q["orientation"] = e3.orientation_flips(v_base, posed, tris, edges)
    extra = extra_quad_metrics(posed, quads, v_base)
    jac = jacobian_metrics(posed, quads, v_base)
    si = self_intersections(posed, tris)
    out = {
        "flips": q["orientation"]["flipped_tris"],
        "severe_flips": q["orientation"]["severe_flipped_tris"],
        "edge_len_ratio_p05": q["edge_len_ratio_p05"],
        "edge_len_ratio_p50": q["edge_len_ratio_p50"],
        "edge_len_ratio_p95": q["edge_len_ratio_p95"],
        "edge_len_ratio_min": q["edge_len_ratio_min"],
        "quad_area_ratio_p05": q["quad_area_ratio_p05"],
        "quad_area_ratio_p50": q["quad_area_ratio_p50"],
        "quad_area_ratio_p95": q["quad_area_ratio_p95"],
        "quad_area_ratio_min": q["quad_area_ratio_min"],
        "anisotropy_p50": jac["anisotropy_p50"],
        "anisotropy_p95": jac["anisotropy_p95"],
        "s2_min": jac["s2_min"],
        "self_intersections": si["self_intersections"],
        "moved_mean_mm": round(float(np.linalg.norm(posed - v_base, axis=1).mean() * 1000), 2),
        "moved_max_mm": round(float(np.linalg.norm(posed - v_base, axis=1).max() * 1000), 2),
        "quad_aspect_p95": extra["quad_edge_aspect_p95"],
        "diag_ratio_p05": extra["diagonal_ratio_p05"],
    }
    if knee_z_band is not None:
        z0, z1 = knee_z_band
        cent_rest = v_base[tris].mean(1)
        cent_pose = posed[tris].mean(1)
        m = (cent_rest[:, 2] > z0) & (cent_rest[:, 2] < z1)
        if m.any():
            # knee-band quad area ratio p05/min + thickness along Y (front-back depth)
            qt = e3.fan_tris(quads)
            ar = 0.5 * np.linalg.norm(np.cross(posed[qt[:, 1]] - posed[qt[:, 0]], posed[qt[:, 2]] - posed[qt[:, 0]]), axis=1)
            ar0 = 0.5 * np.linalg.norm(np.cross(v_base[qt[:, 1]] - v_base[qt[:, 0]], v_base[qt[:, 2]] - v_base[qt[:, 0]]), axis=1)
            qa = ar[0::2] + ar[1::2]
            qa0 = ar0[0::2] + ar0[1::2]
            qc = v_base[quads].mean(1)
            qm = (qc[:, 2] > z0) & (qc[:, 2] < z1)
            ratios = qa[qm] / np.maximum(qa0[qm], 1e-30)
            out["knee_band_quad_area_ratio_p05"] = round(float(np.percentile(ratios, 5)), 3)
            out["knee_band_quad_area_ratio_min"] = round(float(ratios.min()), 3)
            # depth of the band (max-min in Y) rest vs posed
            out["knee_band_depth_ratio"] = round(float(
                (cent_pose[m, 1].max() - cent_pose[m, 1].min()) /
                max(cent_rest[m, 1].max() - cent_rest[m, 1].min(), 1e-30)), 3)
    return out


def animation_suite(model, used, v_rest, v_fit, quads, shot=40.0):
    from probe_anny_reference import anchors, descendants
    out = model()
    rest = out["rest_bone_poses"][0].numpy().astype(np.float64)
    Q = out["bone_poses"][0].numpy().astype(np.float64)
    names = list(model.bone_labels)
    parent = np.asarray(model.bone_parents)
    heads = out["rest_bone_heads"][0].numpy()
    canon, chains = anchors(names, parent, heads)
    sign_y = float(canon[1, 1])  # forward sign
    side = float(np.sign(v_rest[:, 0].mean()))
    chain = [ch for ch in chains if Q[ch[0], 0, 3] * side > 0.01][0]
    thigh, shin, foot = chain
    # canonical knee flexion = rotation about X by sign_y * angle (matches e3 rig_smoke)
    knee_axis = 1 if sign_y > 0 else 1
    w_all = model.vertex_bone_weights.numpy().astype(np.float64)
    ids_all = model.vertex_bone_indices.numpy().astype(np.int64)
    w_leg, ids_leg = w_all[used], ids_all[used]
    tris = e3.fan_tris(quads)
    edges = e3.edge_struct(quads)[0]
    knee_rest = Q[shin, :3, 3]
    ankle_rest = Q[foot, :3, 3]

    def kx(deg):
        return (shin, "x", sign_y * deg)

    poses = {
        "rest": [],
        "knee_40": [kx(40.0)],
        "knee_60": [kx(60.0)],
        "knee_90": [kx(90.0)],
        "ankle_plantar_20": [(foot, "x", sign_y * 20.0)],
        "ankle_dorsi_20": [(foot, "x", -sign_y * 20.0)],
        "ankle_invert_15": [(foot, "y", sign_y * 15.0)],
        "ankle_eversion_15": [(foot, "y", -sign_y * 15.0)],
        "combo_hip30_knee60_ankle20": [
            (thigh, "x", sign_y * 30.0), kx(60.0), (foot, "x", sign_y * 20.0)],
    }
    results = {}
    for pname, moves in poses.items():
        W = build_pose(Q, chain, parent, moves)
        T_rel = W @ np.linalg.inv(Q)
        for label, mesh in (("neutral", v_rest), ("transferred", v_fit)):
            posed = e3.lbs(mesh, T_rel, w_leg, ids_leg)
            q = pose_quality(mesh, posed, quads, tris, edges,
                             knee_z_band=(knee_rest[2] - 0.035, knee_rest[2] + 0.035))
            q["neutral_or_transferred"] = label
            results.setdefault(pname, {})[label] = q

    # landmarks: skeleton joints (unchanged) + heel/toe/ball on mesh + joint-to-surface distances
    def landmarks(v):
        f = v[v[:, 2] < -0.78]
        heel = f[np.argmax(f[:, 1])]
        toe = f[np.argmin(f[:, 1])]
        ballm = f[(f[:, 1] > -0.125) & (f[:, 1] < -0.095)]
        ball_center = np.array([ballm[:, 0].mean(), -0.11, ballm[:, 2].min()])
        return {"heel": heel, "toe_tip": toe, "ball_sole": ball_center}

    def joint_surface(v, joint, z0, z1, axis_xy=None):
        m = (v[:, 2] > z0) & (v[:, 2] < z1)
        p = v[m]
        c = p.mean(0)
        return c, float(np.linalg.norm(p - joint, axis=1).mean() * 1000), float(np.linalg.norm(p - joint, axis=1).max() * 1000)

    kz, az = knee_rest[2], ankle_rest[2]
    lm_rest, lm_fit = landmarks(v_rest), landmarks(v_fit)
    lm = {}
    for k in lm_rest:
        lm[k] = {"rest": [round(float(x), 4) for x in lm_rest[k]],
                 "transferred": [round(float(x), 4) for x in lm_fit[k]],
                 "moved_mm": round(float(np.linalg.norm(lm_fit[k] - lm_rest[k]) * 1000), 2)}
    jc = {"knee_center": [round(float(x), 4) for x in knee_rest],
          "ankle_center": [round(float(x), 4) for x in ankle_rest],
          "skeleton_moved_mm": 0.0}
    for jn, joint, z0, z1 in (("knee", knee_rest, kz - 0.035, kz + 0.035),
                               ("ankle", ankle_rest, az - 0.025, az + 0.025)):
        c0, d0m, d0x = joint_surface(v_rest, joint, z0, z1)
        c1, d1m, d1x = joint_surface(v_fit, joint, z0, z1)
        jc[jn] = {
            "center": [round(float(x), 4) for x in joint],
            "centroid_rest": [round(float(x), 4) for x in c0],
            "centroid_transferred": [round(float(x), 4) for x in c1],
            "centroid_shift_mm": round(float(np.linalg.norm(c1 - c0) * 1000), 2),
            "joint_to_surface_mean_mm_rest": round(d0m, 2),
            "joint_to_surface_mean_mm_transferred": round(d1m, 2),
            "joint_to_surface_max_mm_rest": round(d0x, 2),
            "joint_to_surface_max_mm_transferred": round(d1x, 2),
        }
    return {"chain": [names[i] for i in chain], "canonical_forward_sign": sign_y,
            "poses": results, "landmarks": lm, "joints": jc}


# ---------------------------------------------------------------- figures
def make_foot_figure(rows, out_png):
    """rows: list of (label, target_v, target_f, cand_v, cand_f, note, bnd)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image, ImageDraw

    def crop(rgb):
        m = np.any(np.abs(rgb - 1.0) > 1e-3, axis=2)
        ys, xs = np.where(m)
        if len(ys) == 0:
            return rgb
        return rgb[max(ys.min() - 1, 0):ys.max() + 2, max(xs.min() - 1, 0):xs.max() + 2]

    def overlay_mask(tv, tf, cv, cf, view, bounds=(-2, 2, -2, 2)):
        # target/candidate silhouettes in the requested projection, foot slab only
        def mask(v, f, vw):
            if vw == "top":
                uv = np.stack([v[:, 0], v[:, 1]], 1)
                b = (0.122, 0.232, -0.200, 0.066)
            else:
                uv = np.stack([v[:, 0], v[:, 2]], 1) if vw == "front" else np.stack([v[:, 1], v[:, 2]], 1)
                b = (0.122, 0.232, -0.872, -0.800) if vw == "front" else (-0.200, 0.066, -0.872, -0.800)
            u0, u1, z0, z1 = b
            cols = int(round((u1 - u0) / RES)) + 1
            rws = int(round((z1 - z0) / RES)) + 1
            im = Image.new("L", (cols, rws), 0)
            dr = ImageDraw.Draw(im)
            c = (uv[:, 0] - u0) / RES
            r = (z1 - uv[:, 1]) / RES
            z = v[:, 2]
            if vw != "top":
                f = f[np.any((z[f] < -0.79) & (z[f] > -0.88), axis=1)]
            tri = np.stack([c[f], r[f]], axis=-1)
            for t in tri:
                dr.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=1)
            return np.asarray(im, dtype=bool)
        gm, pm = mask(tv, tf, view), mask(cv, cf, view)
        rgb = np.ones(gm.shape + (3,), dtype=np.float32)
        rgb[gm & ~pm] = (0.15, 0.35, 0.95)
        rgb[pm & ~gm] = (0.92, 0.25, 0.2)
        rgb[gm & pm] = (0.62, 0.62, 0.62)
        return crop(rgb)

    views = ("side", "top", "front")
    fig, axes = plt.subplots(len(rows), 4, figsize=(13.5, 3.0 * len(rows)), squeeze=False,
                             gridspec_kw={"width_ratios": [1.25, 1.0, 0.85, 1.35]})
    for r, (label, tv, tf, cv, cf, note, bnd) in enumerate(rows):
        for c, vw in enumerate(views):
            # candidate tris from OBJ are quad-fan triangles; target too
            axes[r][c].imshow(overlay_mask(tv, tf, cv, cf, vw), interpolation="nearest")
            axes[r][c].set_title(f"{label}: {vw}", fontsize=9)
            axes[r][c].set_xticks([]); axes[r][c].set_yticks([])
        axes[r][3].text(0.0, 0.5, note, fontsize=8.5, va="center")
        axes[r][3].axis("off")
    fig.suptitle("E3.1 foot close-up: blue = target only, red = transfer only, grey = overlap", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out_png, dpi=120)
    plt.close(fig)


def make_pose_figure(v_rest_best, quads, poses_side, out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    edges, _ = e3.edge_struct(quads)
    n = len(poses_side)
    fig, axes = plt.subplots(2, (n + 1) // 2, figsize=(4.2 * ((n + 1) // 2), 7.2), squeeze=False)
    for k, (name, v) in enumerate(poses_side):
        ax = axes[k // axes.shape[1]][k % axes.shape[1]]
        for i, j in edges:
            ax.plot([v[i, 1], v[j, 1]], [v[i, 2], v[j, 2]], color=(0.10, 0.35, 0.85), lw=0.45)
        ax.set_aspect("equal"); ax.set_title(name, fontsize=9)
        ax.set_xticks([]); ax.set_yticks([])
    for k in range(len(poses_side), axes.shape[0] * axes.shape[1]):
        axes[k // axes.shape[1]][k % axes.shape[1]].axis("off")
    fig.suptitle("Transferred leg (template target): side-view wireframe under animation poses", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out_png, dpi=120)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e3q")
    ap.add_argument("--voxel", type=float, default=0.0025)
    ap.add_argument("--fit-iters", type=int, default=400)
    ap.add_argument("--outer", type=int, default=50)
    ap.add_argument("--inner", type=int, default=20)
    ap.add_argument("--lr", type=float, default=0.002)
    ap.add_argument("--lam-arap", type=float, default=1.0)
    ap.add_argument("--targets", default="ellipsoid,toes,template")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    t_all = time.time()

    model = anny.Anny(local_changes="default", facial_actions="all",
                      topology="anny-quads", rig="anny")
    out0 = model()
    v_full = out0["vertices"][0].detach().cpu().numpy().astype(np.float64)
    faces_q = model.faces.detach().cpu().numpy().astype(np.int64)
    keep = np.all((v_full[faces_q][:, :, 2] < Z_CUT) & (v_full[faces_q][:, :, 0] > le.X_KEEP), axis=1)
    lf_global = faces_q[keep]
    used = np.unique(lf_global)
    remap = -np.ones(len(v_full), dtype=np.int64)
    remap[used] = np.arange(len(used))
    leg_quads = remap[lf_global]
    v_rest = v_full[used]
    leg_tris = e3.fan_tris(leg_quads)
    edges = e3.edge_struct(leg_quads)[0]
    topo_before = e3.topology_summary(leg_quads)

    t0 = time.time()
    # Reuse the archived E3 C-fit + style so the ellipsoid baseline is bit-identical to
    # docs/BODY-GT-E3.md (leg_experiment.fit_to_reference samples with unseeded trimesh RNG,
    # so refitting gives a slightly different target each run).
    ref_path = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e3_report.json"
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    fit_params = ref["target_sdf"]["fitted_params"]
    styled_params = ref["target_sdf"]["styled_params"]
    styled_base = LegSDF(styled_params).clamp_()
    print(f"archived E3 target params loaded ({time.time() - t0:.1f}s)", flush=True)

    target_names = [x.strip() for x in args.targets.split(",") if x.strip()]
    targets = {m: TargetSDF(styled_base, m, Z_CUT) for m in target_names}
    target_meshes = {}
    lo, hi = v_rest.min(0) - 0.03, v_rest.max(0) + 0.03
    for m in target_names:
        t1 = time.time()
        tv, tf = le.sdf_to_mesh(targets[m], lo, hi, args.voxel)
        target_meshes[m] = (tv, tf)
        print(f"target[{m}] mesh {len(tv)}v/{len(tf)}t in {time.time() - t1:.1f}s", flush=True)
    bnd = e3.bounds_for(np.vstack([v_rest] + [target_meshes[m][0] for m in target_names]))
    tmasks_res = {"bounds": bnd, "res": RES}

    # E3.1 + E3.2 per target
    results = {}
    transfer_objs = {}
    for m in target_names:
        t1 = time.time()
        tv, tf = target_meshes[m]
        v_fit, trace, t_tr = e3.transfer_anneal(
            targets[m], Z_CUT, v_rest, leg_quads, outer=args.outer, inner=args.inner,
            lr=args.lr, lam_arap=args.lam_arap)
        transfer_objs[m] = v_fit
        geo = {
            "silhouette": fast_silhouette_metrics(v_fit, leg_tris, tv, tf, bnd),
            "foot_silhouette": foot_silhouette_iou(v_fit, leg_tris, tv, tf, bnd),
            "chamfer": {k: round(float(x), 3) for k, x in
                        sdfm.chamfer(v_fit, leg_tris, tv, tf, n=30000, seed=0).items()},
            "sdf_surface_residual": e3.sdf_residual(targets[m], v_fit, leg_tris, n=8000),
            "foot": foot_metrics(targets[m], tv, tf, v_fit, leg_tris),
            "quad_quality": e3.quad_quality(v_fit, leg_quads, rest_v=v_rest),
            "extra_quad_quality": extra_quad_metrics(v_fit, leg_quads, v_rest),
            "jacobian": jacobian_metrics(v_fit, leg_quads, v_rest),
            "self_intersection": self_intersections(v_fit, leg_tris),
            "regional": e3.region_breakdown(v_rest, v_fit, leg_tris, leg_quads, edges),
            "flip_regions": flip_regions(v_rest, v_fit, leg_tris, edges),
            "cut_ring": ring_metrics(v_rest, v_fit, leg_quads),
            "topology": e3.topology_summary(leg_quads),
        }
        results[m] = {
            "outer": args.outer, "inner": args.inner, "lr": args.lr, "lambda_arap": args.lam_arap,
            "seconds": t_tr, "trace": trace,
            "target": {"mesh_vertices": int(len(tv)), "mesh_tris": int(len(tf))},
            "geometry": geo,
        }
        print(f"transfer[{m}] {t_tr}s flips={geo['flip_regions']['flipped_tris']} "
              f"foot_flips={geo['flip_regions']['flipped_tris_foot']} "
              f"toe_flips={geo['flip_regions']['flipped_tris_toes']} "
              f"footIoU={geo['foot_silhouette']['foot_iou_front']}/{geo['foot_silhouette']['foot_iou_side']} "
              f"sdf={geo['sdf_surface_residual']['mean_mm']}mm "
              f"selfint={geo['self_intersection']['self_intersections']}", flush=True)

    # pick best target for animation: template > toes > ellipsoid by flips then sdf residual
    def score(m):
        g = results[m]["geometry"]
        return (g["flip_regions"]["flipped_tris"], g["sdf_surface_residual"]["mean_mm"],
                -g["foot_silhouette"]["foot_iou_side"])
    best_m = min(target_names, key=score) if target_names else "template"
    best_v = transfer_objs.get(best_m)

    # E3.3 animation on best transferred mesh vs neutral leg
    rig_model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads",
                          rig="anny", skinning_method="lbs")
    with torch.no_grad():
        v_rig = rig_model()["vertices"][0].detach().cpu().numpy()
    assert float(np.abs(v_rig - v_full).max()) < 1e-5
    anim = animation_suite(rig_model, used, v_rest, best_v, leg_quads)
    print("animation poses done", flush=True)

    # boundary-ring audit probe: strengthen the boundary residual on the best target
    t1 = time.time()
    v_bw = transfer_with_boundary(targets[best_m], Z_CUT, v_rest, leg_quads, outer=args.outer,
                                  inner=args.inner, lr=args.lr, lam_arap=args.lam_arap,
                                  boundary_weight=0.25)
    bw_probe = {
        "target": best_m, "boundary_weight": 0.25, "seconds": round(time.time() - t1, 1),
        "ring": ring_metrics(v_rest, v_bw, leg_quads),
        "flip_regions": flip_regions(v_rest, v_bw, leg_tris, edges),
        "sdf_surface_residual": e3.sdf_residual(targets[best_m], v_bw, leg_tris, n=8000),
        "quad_quality": e3.quad_quality(v_bw, leg_quads, rest_v=v_rest),
        "extra_quad_quality": extra_quad_metrics(v_bw, leg_quads, v_rest),
        "self_intersection": self_intersections(v_bw, leg_tris),
    }
    print(f"boundary probe: ring z_range={bw_probe['ring']['new_z_range_mm']}mm "
          f"plane={bw_probe['ring']['new_plane_rms_mm']}mm "
          f"edge_ratio p05/min={bw_probe['ring']['edge_len_ratio_p05']}/{bw_probe['ring']['edge_len_ratio_min']} "
          f"flips={bw_probe['flip_regions']['flipped_tris']} "
          f"sdf={bw_probe['sdf_surface_residual']['mean_mm']}mm", flush=True)

    report = {
        "scope": "E3 quality pass on Anny right leg (z<-0.05, x>0.01); research only",
        "source_leg": topo_before,
        "source_vertices": int(len(v_rest)),
        "fitted_params": fit_params,
        "style_multipliers": e3.STYLE,
        "styled_params": styled_params,
        "toe_ellipsoids": [[list(map(float, c)), list(map(float, r))] for c, r in TOE_ELLIPSOIDS],
        "target_order": target_names,
        "targets": results,
        "best_target": best_m,
        "bounds": tmasks_res,
        "animation": anim,
        "boundary_probe": bw_probe,
        "wall_s": round(time.time() - t_all, 1),
    }
    (out / "e3_quality_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # figures + OBJ for best target
    import trimesh
    rows = []
    for m in target_names:
        tv, tf = target_meshes[m]
        vv = transfer_objs[m]
        g = results[m]["geometry"]
        note = (f"{m} target\n"
                f"flips: total {g['flip_regions']['flipped_tris']} / foot {g['flip_regions']['flipped_tris_foot']} / toes {g['flip_regions']['flipped_tris_toes']}\n"
                f"foot IoU f/s {g['foot_silhouette']['foot_iou_front']}/{g['foot_silhouette']['foot_iou_side']}\n"
                f"toe target->cand mean {g['foot']['regions']['toes']['target_to_cand_mean_mm']} mm\n"
                f"SDF res {g['sdf_surface_residual']['mean_mm']} mm")
        rows.append((m, tv, tf, vv, leg_tris, note, bnd))
        trimesh.Trimesh(vv, leg_tris, process=False).export(str(out / f"e3q_{m}_leg.obj"))
        trimesh.Trimesh(tv, tf, process=False).export(str(out / f"e3q_{m}_target.obj"))
    make_foot_figure(rows, out / "e3q_foot_compare.png")

    # pose wireframes (side view) for best target
    from probe_anny_reference import anchors
    out_q = rig_model()
    Q = out_q["bone_poses"][0].numpy().astype(np.float64)
    names = list(rig_model.bone_labels)
    parent = np.asarray(rig_model.bone_parents)
    heads = out_q["rest_bone_heads"][0].numpy()
    _, chains = anchors(names, parent, heads)
    side = float(np.sign(v_rest[:, 0].mean()))
    ch = [c for c in chains if Q[c[0], 0, 3] * side > 0.01][0]
    thigh, shin, foot = ch
    sign_y = float(anchors(names, parent, heads)[0][1, 1])
    w_all = rig_model.vertex_bone_weights.numpy().astype(np.float64)
    ids_all = rig_model.vertex_bone_indices.numpy().astype(np.int64)
    poses_side = [("rest", best_v)]
    for pname, moves in (("knee_60", [(shin, "x", sign_y * 60.0)]),
                         ("knee_90", [(shin, "x", sign_y * 90.0)]),
                         ("combo hip30+knee60+ankle20",
                          [(thigh, "x", sign_y * 30.0), (shin, "x", sign_y * 60.0), (foot, "x", sign_y * 20.0)])):
        W = build_pose(Q, ch, parent, moves)
        posed = e3.lbs(best_v, W @ np.linalg.inv(Q), w_all[used], ids_all[used])
        poses_side.append((pname, posed))
    make_pose_figure(v_rest, leg_quads, poses_side, out / "e3q_pose_wireframe.png")
    print("wrote", out / "e3_quality_report.json", "wall", report["wall_s"], flush=True)


if __name__ == "__main__":
    main()