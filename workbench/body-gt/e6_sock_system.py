"""E6 close-fitting garment system prototype (full sock, continuous local frames, low-poly ablation,
pose x body-type sweep, Blender export).

Builds on E5-D (`e5d_pose_optimized.py`): independent sock, independent weights
(surface_interp + Laplacian smoothing), DQS skinning, dense-sample clearance acceptance.
New in E6:
  * full sock: one continuous local-frame centreline (vertical shin -> quarter-circle heel turn ->
    Y-section forefoot -> toe cap) instead of a z-slab tube; watertight closed mesh.
  * local per-ring clearance feedback (only rings whose dense samples dip below target are raised).
  * E6-A density ablation: uniform vs adaptive ring distribution (dense at knee/ankle/heel/toe).
  * E6-B acceptance metrics: dense clearance, exact triangle-triangle intersections (sock x body),
    sock self intersections, longitudinal / circumferential edge stretch, shear & bend change,
    local wall thickness, cuff drift.
  * E6-C pose x body-type sweep (hip x knee x ankle x weight phenotype) with coarse dense-clearance
    screen and exact detection on flagged + blind poses.
  * exports an npz for the Blender native check (e6_blender_sock.py).

Convention: min_clearance_mm positive = gap between sock and body surface, negative = penetration.
Run: python3 workbench/body-gt/e6_sock_system.py --phase fullsock|density|sweep|all
"""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
import trimesh

import anny

import e5_independent_sock as e5
import e5d_pose_optimized as d
from e4_rest_binding import descendants

HERE = Path(__file__).resolve().parent
LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
DELTA = 0.05
ROTS = d.ROTS
WALL_MM = 2.0
BASE_IN_MM = 5.0
TARGET_STATIC_MM = 4.0


# ---------------------------------------------------------------- body
def make_body(model, phenotype=None):
    kw = {k: torch.tensor([0.5]) for k in LABELS}
    if phenotype:
        kw.update({k: torch.tensor([float(v)]) for k, v in phenotype.items()})
    with torch.no_grad():
        o = model(phenotype_kwargs=kw)
    names = list(model.bone_labels); parents = [int(x) for x in model.bone_parents]
    v0 = o["rest_vertices"][0].numpy().astype(np.float64)
    rest0 = o["rest_bone_poses"][0].numpy().astype(np.float64)
    heads0 = o["rest_bone_heads"][0].numpy().astype(np.float64)
    W_slots = model.vertex_bone_weights.numpy().astype(np.float64)
    I_slots = model.vertex_bone_indices.numpy().astype(np.int64)
    Wb = np.zeros((len(W_slots), len(names)))
    rows = np.repeat(np.arange(len(W_slots)), W_slots.shape[1])
    ids = I_slots.reshape(-1); ws = W_slots.reshape(-1); ok = (ws > 0) & (ids >= 0)
    np.add.at(Wb, (rows[ok], ids[ok]), ws[ok]); Wb /= Wb.sum(1, keepdims=True)
    quads = model.faces.numpy().astype(np.int64); tris = e5.tris_of(quads)
    z_c = float(heads0[names.index("upperleg02.R"), 2])
    legs = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = sorted(set(legs + descendants(legs[0], parents) + descendants(legs[1], parents)))
    v1 = v0.copy(); m = v0[:, 2] < z_c; v1[m, 2] = z_c + (v0[m, 2] - z_c) * (1 + DELTA)
    rest1 = rest0.copy()
    for i in leg_set:
        if heads0[i, 2] < z_c:
            rest1[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1 + DELTA)
    knee1 = float(rest1[names.index("lowerleg01.R"), 2, 3])
    ankle1 = float(rest1[names.index("foot.R"), 2, 3])
    return {"names": names, "parents": parents, "leg_set": set(leg_set), "v": v1, "tris": tris,
            "Wb": Wb, "rest": rest1, "knee1": knee1, "ankle1": ankle1,
            "body": trimesh.Trimesh(v1, tris, process=False)}


# ---------------------------------------------------------------- stations
def section_center(body, P, N):
    try:
        sec = body.section(plane_origin=P, plane_normal=N)
    except Exception:
        return None
    if sec is None:
        return None
    best = None
    for poly in sec.discrete:
        p = np.asarray(poly); c = p.mean(0); dd = np.linalg.norm(c - P)
        if best is None or dd < best[0]:
            best = (dd, c)
    if best is None:
        return None
    c = best[1]; return c - N * np.dot(c - P, N)


def _quantiles(n, wfun):
    t = np.linspace(0, 1, 4001); w = np.asarray(wfun(t)); cdf = np.cumsum(w); cdf -= cdf[0]; cdf /= cdf[-1]
    q = np.linspace(0, 1, n)
    return np.interp(q, cdf, t)


def make_stations(body, knee1, ankle1, n_shin, n_arc, n_foot, adaptive=False, side=-1):
    # side=-1: right leg (at -x, default); side=+1: left leg (at +x)
    v = body.vertices; sx = 1.0 if side > 0 else -1.0
    foot = v[(sx * v[:, 0] > 0.02) & (v[:, 2] < ankle1 - 0.015)]
    fx = float(np.median(foot[:, 0])); fy0 = float(foot[:, 1].min())
    fz = 0.5 * (float(foot[:, 2].min()) + float(foot[:, 2].max()))
    c_top = section_center(body, np.array([sx * 0.12, 0.0, knee1 + 0.08]), np.array([0, 0, 1.0]))
    c_low = section_center(body, np.array([sx * 0.18, 0.0, ankle1 + 0.06]), np.array([0, 0, 1.0]))
    R = 0.060; x_low, y1 = float(c_low[0]), float(c_low[1]); x_top, y_top = float(c_top[0]), float(c_top[1])
    z1 = fz + R; ztop = knee1 + 0.10
    t_knee = (ztop - knee1) / (ztop - z1)
    stations = []; sval = []
    if adaptive:
        w_shin = lambda t: 1.0 + 1.2 * np.exp(-((t - t_knee) / 0.24) ** 2) + 0.6 * np.exp(-((t - 1.0) / 0.14) ** 2)
        s_shin = _quantiles(n_shin, w_shin)
    else:
        s_shin = np.linspace(0, 1, n_shin)
    for s in s_shin:
        tt = 0.5 - 0.5 * math.cos(math.pi * s); z = ztop + (z1 - ztop) * tt
        f = (ztop - z) / (ztop - z1); x = x_top + (x_low - x_top) * f; y = y_top + (y1 - y_top) * f
        N = np.array([0.0, 0.0, -1.0]); P0 = np.array([x, y, z])
        c = section_center(body, P0, N); stations.append((c if c is not None else P0, N)); sval.append(s * 0.6)
    for i in range(1, n_arc + 1):
        s = i / n_arc
        phi = (math.pi / 2) * s
        N = np.array([0.0, -math.sin(phi), -math.cos(phi)])
        P0 = np.array([x_low, y1 - R + R * math.cos(phi), fz + R - R * math.sin(phi)])
        c = section_center(body, P0, N); stations.append((c if c is not None else P0, N))
        sval.append(0.6 + 0.15 * s)
    y_start = y1 - R; y_end = fy0 + 0.008
    if adaptive:
        s_foot = _quantiles(n_foot, lambda t: 1.0 + 0.5 * np.cos(2 * np.pi * t))
    else:
        s_foot = np.linspace(0, 1, n_foot)
    for i in range(1, n_foot):
        s = s_foot[i]
        # skip the arc's last station (s==0)
        if s <= 0:
            continue
        y = y_start + (y_end - y_start) * s
        N = np.array([0.0, -1.0, 0.0]); P0 = np.array([fx, y, fz])
        c = section_center(body, P0, N); stations.append((c if c is not None else P0, N))
        sval.append(0.75 + 0.25 * s)
    # toe-tip closure: one extra station 4 mm beyond the toe tip (y_min), centred on the last section's
    # centroid. Rays from there miss the body -> ring collapses to the 3 mm min radius -> small cap that
    # closes the sock in front of the toes (earlier versions stopped 8 mm short of the toe tips).
    last_c = stations[-1][0]
    stations.append((np.array([last_c[0], fy0 - 0.004, last_c[2]]), np.array([0.0, -1.0, 0.0]), True))
    sval.append(1.0)
    return stations, np.asarray(sval), {"fx": fx, "fy0": fy0, "fz": fz, "ztop": ztop, "z1": z1, "y1": y1}


# ---------------------------------------------------------------- build
def _rings(body, stations, NS, tgt_mm):
    nst = len(stations)
    ang = np.arange(NS) * 2 * math.pi / NS; ca, sa = np.cos(ang), np.sin(ang)
    P = np.stack([x[0] for x in stations]); N = np.stack([x[1] for x in stations])
    U = np.tile(np.array([1.0, 0.0, 0.0]), (nst, 1)); Vv = np.cross(N, U)
    Vv /= np.maximum(np.linalg.norm(Vv, axis=1, keepdims=True), 1e-12)
    dirs = ca[None, :, None] * U[:, None, :] + sa[None, :, None] * Vv[:, None, :]
    r = np.full((nst, NS), 0.10); tgt = tgt_mm / 1000.0
    for _ in range(9):
        pts = P[:, None, :] + dirs * r[:, :, None]
        _, dist, _ = trimesh.proximity.closest_point(body, pts.reshape(-1, 3))
        dist = dist.reshape(nst, NS)
        r = np.clip(r + (tgt[:, None] - dist), 0.003, 0.20)
    # toe-cap station (flagged by make_stations): reuse the previous ring's radii instead of shrinking to
    # the 3 mm clip -> a flat end cap that is as wide as the toe cross-section (covers all toes).
    if len(stations[-1]) > 2 and stations[-1][2]:
        r[-1, :] = r[-2, :]
    return (P[:, None, :] + dirs * r[:, :, None]).reshape(-1, 3)


def _assemble(Ro, Ri, nst, NS):
    V = np.concatenate([Ro, Ri], axis=0)
    O = lambda r, s: r * NS + (s % NS)
    I = lambda r, s: nst * NS + r * NS + (s % NS)
    F = []
    for r in range(nst - 1):
        for s in range(NS):
            F.append([O(r, s), O(r, s + 1), O(r + 1, s + 1), O(r + 1, s)])
            F.append([I(r, s), I(r + 1, s), I(r + 1, s + 1), I(r, s + 1)])
    for s in range(NS):
        F.append([O(0, s), I(0, s), I(0, s + 1), O(0, s + 1)])
        F.append([O(nst - 1, s), O(nst - 1, s + 1), I(nst - 1, s + 1), I(nst - 1, s)])
    F = np.asarray(F, dtype=np.int64)
    return V, F, e5.tris_of(F)


def _dense_quad_clr(body, V, st):
    fn = body.face_normals
    a, b, c = V[st[:, 0]], V[st[:, 1]], V[st[:, 2]]
    pts = np.concatenate([(a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3], axis=0)
    cp, dist, tid = trimesh.proximity.closest_point(body, pts)
    s = np.einsum("ij,ij->i", pts - cp, fn[tid])
    clr = dist * np.where(s >= 0, 1.0, -1.0) * 1000.0
    clr4 = clr.reshape(4, len(st)).min(0)
    nq = len(st) // 2
    return np.minimum(clr4[:nq], clr4[nq:]), clr


def build_full_sock(body, knee1, ankle1, n_shin, n_arc, n_foot, NS, adaptive=False,
                    base_in_mm=BASE_IN_MM, wall_mm=WALL_MM, target_static_mm=TARGET_STATIC_MM, max_iter=6, side=-1):
    t0 = time.time()
    stations, sval, geo = make_stations(body, knee1, ankle1, n_shin, n_arc, n_foot, adaptive, side=side)
    nst = len(stations); one = np.ones(nst)
    extra = np.zeros(nst); hist = []
    for it in range(max_iter):
        Ro = _rings(body, stations, NS, (base_in_mm + wall_mm) + extra)
        Ri = _rings(body, stations, NS, base_in_mm + extra)
        V, F, st = _assemble(Ro, Ri, nst, NS)
        qc, _ = _dense_quad_clr(body, V, st)
        nq_ring = (nst - 1) * 2 * NS
        deficit = np.full(nst, -9.0)
        for r in range(nst - 1):
            blk = qc[r * 2 * NS:(r + 1) * 2 * NS]
            w = max(0.0, target_static_mm + 0.05 - min(float(blk[0::2].min()), float(blk[1::2].min())))
            deficit[r] = max(deficit[r], w); deficit[r + 1] = max(deficit[r + 1], w)
        cap = qc[nq_ring:]
        deficit[0] = max(deficit[0], max(0.0, target_static_mm + 0.05 - float(cap[:NS].min())))
        deficit[-1] = max(deficit[-1], max(0.0, target_static_mm + 0.05 - float(cap[NS:].min())))
        hist.append({"pass": it, "quads_min_clearance_mm": round(float(qc.min()), 3), "max_deficit_mm": round(float(max(0.0, deficit.max())), 3)})
        if deficit.max() <= 0:
            break
        extra = extra + np.clip(deficit, 0.0, 4.0)
    # Toe closure: replace the last-station rim quads (annulus between outer & inner wall) with two cone fans
    # meeting at an apex vertex T at the ring centre. Why not a fan on the inner ring alone: that ring edge is
    # already shared by the inner wall quad + the rim quad (2 faces), a third face makes the mesh non-manifold.
    # The cone cap keeps the mesh closed & 2-manifold and closes the toe visually (no see-through tunnel).
    # _assemble appends rims interleaved per s: [cuff rim s, toe rim s]; drop the toe-rim entries (odd)
    k_base = (nst - 1) * 2 * NS
    keep = np.ones(len(F), dtype=bool); keep[k_base + 2 * np.arange(NS) + 1] = False
    F = F[keep]
    st = e5.tris_of(F)
    Ol = (nst - 1) * NS + np.arange(NS); Il = nst * NS + (nst - 1) * NS + np.arange(NS)
    n_fwd = np.asarray(stations[-1][1], dtype=np.float64)
    # two apexes with a wall_mm axial offset: outer cap apex wall_mm AHEAD of the ring plane (a shallow cone
    # tip at the toe), inner cavity closes flat IN the ring plane. (One shared apex -> coplanar overlapping
    # fans; an outer apex in the ring plane -> the disk t-junctions the inner tube ring: both count as self
    # intersections.) Faceted look of the shallow cone is removed by smooth shading in the Blender scripts.
    T_out = Ro[(nst - 1) * NS:nst * NS].mean(0) + n_fwd * (wall_mm * 1e-3)
    T_in = Ri[(nst - 1) * NS:nst * NS].mean(0)
    tip_o = len(V); tip_i = len(V) + 1; V = np.vstack([V, T_out[None, :], T_in[None, :]])
    tri_out = np.stack([Ol, np.roll(Ol, -1), np.full(NS, tip_o)], axis=1)
    if float(np.cross(V[tri_out[0, 1]] - V[tri_out[0, 0]], V[tri_out[0, 2]] - V[tri_out[0, 0]]) @ n_fwd) < 0:
        tri_out = tri_out[:, ::-1]
    tri_in = np.stack([np.roll(Il, -1), Il, np.full(NS, tip_i)], axis=1)
    if float(np.cross(V[tri_in[0, 1]] - V[tri_in[0, 0]], V[tri_in[0, 2]] - V[tri_in[0, 0]]) @ n_fwd) > 0:
        tri_in = tri_in[:, ::-1]            # inner cone faces back into the sleeve cavity
    Fcap = np.concatenate([tri_out, tri_in], axis=0)
    st = np.concatenate([st, Fcap], axis=0)
    mesh = trimesh.Trimesh(V, st, process=False)
    # NOTE: tris_of layout = [all quad tri0, all quad tri1] -> repeat whole quad-inner mask twice
    q_inner = ((np.arange(len(F)) % 2) == 1)
    tri_inner = np.concatenate([q_inner, q_inner, np.zeros(len(Fcap), dtype=bool)])
    info = {"stations": nst, "ns": NS, "triangles": int(len(st)), "quads": int(len(F)), "toe_cap_triangles": int(len(Fcap)),
            "vertices": int(len(V)), "vertices_single_layer": int(nst * NS),
            "watertight": bool(mesh.is_watertight), "volume_cm3": round(float(mesh.volume * 1e6), 2),
            "feedback_passes": len(hist), "feedback": hist,
            "rings_raised": int((extra > 0.01).sum()), "max_extra_mm": round(float(extra.max()), 3),
            "adaptive": bool(adaptive), "base_inner_target_mm": base_in_mm, "wall_mm": wall_mm,
            "target_static_mm": target_static_mm, "dense_min_after_build_mm": round(float(qc.min()), 3),
            "geo": {k: round(v, 4) for k, v in geo.items()}, "build_elapsed_s": round(time.time() - t0, 1)}
    return {"V": V, "F": F, "Fcap": Fcap, "st": st, "tri_inner": tri_inner, "stations": np.array([x[0] for x in stations]),
            "station_n": np.array([x[1] for x in stations]), "station_v": sval, "NS": NS, "extra": extra, "info": info}


# ---------------------------------------------------------------- metrics
def surf_metrics(sock, S):
    """longitudinal / circumferential stretch, shear & bend change (outer wall), wall thickness."""
    V0, NS, F = sock["V"], sock["NS"], sock["F"]
    nst = len(sock["stations"])
    # outer wall vertex grid
    g0 = V0[:nst * NS].reshape(nst, NS, 3); g1 = S[:nst * NS].reshape(nst, NS, 3)
    h0 = V0[nst * NS:2 * nst * NS].reshape(nst, NS, 3); h1 = S[nst * NS:2 * nst * NS].reshape(nst, NS, 3)
    l0 = np.linalg.norm(np.roll(g0, -1, axis=1) - g0, axis=2); l1 = np.linalg.norm(np.roll(g1, -1, axis=1) - g1, axis=2)
    c0 = np.linalg.norm(g0[1:] - g0[:-1], axis=2); c1 = np.linalg.norm(g1[1:] - g1[:-1], axis=2)
    zr = g0[:, :, 2].mean(1)
    # shear: angle between circumferential a and longitudinal b per grid node
    a0 = g0 - np.roll(g0, -1, axis=1); b0 = np.zeros_like(g0); a1 = g1 - np.roll(g1, -1, axis=1); b1 = np.zeros_like(g1)
    b0[:-1] = g0[1:] - g0[:-1]; b0[-1] = b0[-2]; b1[:-1] = g1[1:] - g1[:-1]; b1[-1] = b1[-2]
    cos0 = np.einsum("ijk,ijk->ij", a0, b0) / np.maximum(np.linalg.norm(a0, axis=2) * np.linalg.norm(b0, axis=2), 1e-12)
    cos1 = np.einsum("ijk,ijk->ij", a1, b1) / np.maximum(np.linalg.norm(a1, axis=2) * np.linalg.norm(b1, axis=2), 1e-12)
    shear = np.abs(np.degrees(np.arccos(np.clip(cos0, -1, 1)) - np.arccos(np.clip(cos1, -1, 1))))
    # bend: quad normal change between neighbouring station quads (same segment s)
    def qnorm(g):
        n = np.cross(g[1:] - g[:-1], np.roll(g, -1, axis=1)[1:] - np.roll(g, -1, axis=1)[:-1])
        return n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-12)
    n0 = qnorm(g0); n1 = qnorm(g1)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ijk,ijk->ij", n0, n1), -1, 1)))
    # thickness
    th0 = np.linalg.norm(g0 - h0, axis=2); th1 = np.linalg.norm(g1 - h1, axis=2)
    out = {"wall_thickness_rest_mm": [round(float(th0.min() * 1000), 3), round(float(th0.mean() * 1000), 3), round(float(th0.max() * 1000), 3)],
           "wall_thickness_posed_mm": [round(float(th1.min() * 1000), 3), round(float(th1.mean() * 1000), 3), round(float(th1.max() * 1000), 3)],
           "wall_thickness_max_abs_change_mm": round(float(np.abs(th1 - th0).max() * 1000), 3),
           "bend_change_deg": {"mean": round(float(ang.mean()), 2), "p95": round(float(np.percentile(ang, 95)), 2), "max": round(float(ang.max()), 2)},
           "shear_change_deg": {"mean": round(float(shear.mean()), 2), "p95": round(float(np.percentile(shear, 95)), 2), "max": round(float(shear.max()), 2)}}
    return out, l0, l1, c0, c1, zr, shear, ang


def eval_sock_state(sock, S, body_v, body_clr_v, do_exact=True):
    body = trimesh.Trimesh(body_clr_v, BODY_TRIS, process=False)
    out = d.clearance_stats(body, body.face_normals, S, sock["st"])
    out["inner_wall_min_dense_clearance_mm"] = d.clearance_stats(body, body.face_normals, S, sock["st"], sock["tri_inner"])["min_clearance_mm"]
    T_s = S[sock["st"]]
    if do_exact:
        out["triangle_intersections_sock_body"] = int(e5.intersect_pairs(T_s, body_v[BODY_TRIS]))
        out["sock_self_intersections"] = int(e5.self_intersections(T_s, [set(t) for t in sock["st"]]))
    out["sock_volume_cm3"] = round(float(trimesh.Trimesh(S, sock["st"], process=False).volume * 1e6), 2)
    return out


def aniso_report(l0, l1, c0, c1, zr, shear, ang, d_edges, knee1, S):
    rl = l1 / np.maximum(l0, 1e-12); rc = c1 / np.maximum(c0, 1e-12)
    kb = np.abs(zr - knee1) <= 0.06; kc = kb[:-1] & kb[1:]
    rep = {"longitudinal_stretch_all": [round(float(rl.min()), 3), round(float(rl.max()), 3)],
           "circumferential_stretch_all": [round(float(rc.min()), 3), round(float(rc.max()), 3)],
           "longitudinal_stretch_knee_band": [round(float(rl[kb].min()), 3), round(float(rl[kb].max()), 3)] if kb.any() else None,
           "circumferential_stretch_knee_band": [round(float(rc[kc].min()), 3), round(float(rc[kc].max()), 3)] if kc.any() else None,
           "shear_change_deg_all": {"mean": round(float(shear.mean()), 2), "p95": round(float(np.percentile(shear, 95)), 2), "max": round(float(shear.max()), 2)},
           "bend_change_deg_all": {"mean": round(float(ang.mean()), 2), "p95": round(float(np.percentile(ang, 95)), 2), "max": round(float(ang.max()), 2)}}
    return rep


def edge_stats(sock, S):
    e = np.unique(np.concatenate([sock["F"][:, [0, 1]], sock["F"][:, [1, 2]], sock["F"][:, [2, 3]], sock["F"][:, [3, 0]]]), axis=0)
    V0 = sock["V"]
    l0 = np.linalg.norm(V0[e[:, 0]] - V0[e[:, 1]], axis=1); l1 = np.linalg.norm(S[e[:, 0]] - S[e[:, 1]], axis=1)
    ratio = l1 / np.maximum(l0, 1e-12)
    mid = V0[e].mean(1); kb = np.abs(mid[:, 2] - sock["knee1"]) <= 0.06
    return {"max_edge_stretch": round(float(ratio.max()), 3), "min_edge_stretch": round(float(ratio.min()), 3),
            "knee_band_max_edge_stretch": round(float(ratio[kb].max()), 3), "knee_band_min_edge_stretch": round(float(ratio[kb].min()), 3)}


def cuff_drift(sock, S, body_v, body_clr_v):
    NS = sock["NS"]; V0 = sock["V"]
    c0 = V0[:NS].mean(0); c1 = S[:NS].mean(0)
    # nearest body vertex to cuff centre
    j = int(np.argmin(np.linalg.norm(body_v - c0, axis=1)))
    db0 = np.linalg.norm(c0 - body_v[j]); db1 = np.linalg.norm(c1 - body_clr_v[j])
    rel_drift = np.linalg.norm((c1 - c0) - (body_clr_v[j] - body_v[j]))
    return {"cuff_center_to_nearest_body_vertex_gap_rest_mm": round(float(db0 * 1000), 3),
            "cuff_center_to_nearest_body_vertex_gap_posed_mm": round(float(db1 * 1000), 3),
            "cuff_gap_change_mm": round(float(abs(db1 - db0) * 1000), 3),
            "cuff_drift_vs_nearest_body_vertex_mm": round(float(rel_drift * 1000), 3)}


def pose_corrective(S, sock, body_v, body_tris, target_mm=4.0, margin_mm=0.15, max_rounds=24, lam=0.5, n_diff=3, max_step_mm=4.0):
    """E6 corrective: pose-space push-out of sock vertices whose dense samples dip below target.
    Signed clearance of vertices + 3 edge midpoints + face centre (same 4 samples/tri as acceptance);
    displacement along outward body direction, paired inner/outer walls (thickness preserved),
    diffused over sock mesh adjacency. Backtracking line search: a step is only accepted if the
    dense min clearance strictly improves (prevents fold/overshoot on coarse meshes)."""
    body = trimesh.Trimesh(body_v, body_tris, process=False); fn = body.face_normals
    F, st, n = sock["F"], sock["st"], len(S)
    edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
    A = np.zeros((n, n)); A[edges[:, 0], edges[:, 1]] = 1.0; A[edges[:, 1], edges[:, 0]] = 1.0
    A /= np.maximum(A.sum(1, keepdims=True), 1)
    # inner wall vertex i+nw pairs with outer i; extra vertices (toe-cap apexes, index >= 2*nw) pair with self
    nw = sock["NS"] * len(sock["stations"])
    perm = np.concatenate([np.arange(nw, 2 * nw), np.arange(nw), np.arange(2 * nw, n)])

    def dense(Sx):
        a, b, c = Sx[st[:, 0]], Sx[st[:, 1]], Sx[st[:, 2]]
        pts = np.concatenate([Sx, (a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3])
        cp, dist, tid = trimesh.proximity.closest_point(body, pts)
        sg = np.einsum("ij,ij->i", pts - cp, fn[tid])
        return pts, cp, dist * np.where(sg >= 0, 1.0, -1.0) * 1000.0

    S0 = S.copy(); S = S.copy(); hist = []; backtracks = 0
    for rnd in range(max_rounds):
        pts, cp, clr = dense(S); m = float(clr.min()); hist.append(round(m, 3))
        if m >= target_mm:
            break
        need = np.maximum(0.0, target_mm + margin_mm - clr)
        dirn = (pts - cp) / np.maximum(np.linalg.norm(pts - cp, axis=1, keepdims=True), 1e-12)
        disp = np.zeros((n, 3)); sel = np.where(need > 0)[0]
        vs = sel[sel < n]
        if len(vs):
            np.add.at(disp, vs, dirn[vs] * need[vs, None] * 0.6)
        ds = sel[sel >= n] - n; k = len(st)
        for layer, (i0, i1) in ((0, (0, 1)), (1, (1, 2)), (2, (2, 0))):
            q = ds[(ds >= layer * k) & (ds < (layer + 1) * k)] - layer * k
            if len(q):
                np.add.at(disp, st[q, i0], dirn[n + layer * k + q] * need[n + layer * k + q, None] * 0.5)
                np.add.at(disp, st[q, i1], dirn[n + layer * k + q] * need[n + layer * k + q, None] * 0.5)
        q = ds[ds >= 3 * k] - 3 * k
        if len(q):
            for i0 in range(3):
                np.add.at(disp, st[q, i0], dirn[n + 3 * k + q] * need[n + 3 * k + q, None] / 3.0)
        disp = 0.5 * (disp + disp[perm])
        for _ in range(n_diff):
            disp = (1 - lam) * disp + lam * (A @ disp)
            disp = 0.5 * (disp + disp[perm])
        ln = np.linalg.norm(disp, axis=1); sc = np.minimum(1.0, max_step_mm / np.maximum(ln, 1e-12))
        step = 1.0; accepted = False
        need_sum = float(need.sum())
        for _bt in range(6):
            S_try = S + (disp * (sc * step)[:, None]) / 1000.0
            c_try = dense(S_try)[2]; m_try = float(c_try.min())
            ns_try = float(np.maximum(0.0, target_mm + margin_mm - c_try).sum())
            if m_try > m + 1e-4 or (ns_try < need_sum - 1e-3 and m_try > m - 1.0):
                S = S_try; accepted = True; break
            step *= 0.5; backtracks += 1
        if not accepted:
            break
    return S, {"rounds": len(hist), "dense_min_history_mm": hist, "backtracks": backtracks,
               "max_vertex_push_mm": round(float(np.linalg.norm(S - S0, axis=1).max() * 1000), 3)}


# ---------------------------------------------------------------- main phases
def phase_fullsock(model, out, do_render=True):
    t0 = time.time()
    b = make_body(model)
    v1, tris, rest1, Wb, names, parents, leg_set = b["v"], b["tris"], b["rest"], b["Wb"], b["names"], b["parents"], b["leg_set"]
    body1 = b["body"]; knee1, ankle1 = b["knee1"], b["ankle1"]
    sock = build_full_sock(body1, knee1, ankle1, 26, 12, 36, 56, adaptive=False)
    sock["knee1"] = knee1
    W = e5.transfer_weights(sock["V"], v1, Wb, rest1, names, parents, leg_set, "surface_interp")
    pose1 = e5.chain_pose(rest1, names, parents, ROTS)
    b_dyn = e5.lbs_dense(v1, rest1, pose1, Wb)
    bdyn_mesh = trimesh.Trimesh(b_dyn, tris, process=False)
    print(f"[fullsock] built {sock['info']['triangles']} tris in {sock['info']['build_elapsed_s']}s watertight={sock['info']['watertight']} vol={sock['info']['volume_cm3']}", flush=True)

    res = {"geometry": sock["info"]}
    _sv = sock["V"]
    _m = (v1[:, 2] < _sv[:, 2].min() + 0.02) & (v1[:, 0] > _sv[:, 0].min() - 0.03) & (v1[:, 0] < _sv[:, 0].max() + 0.03)
    _ym = float(v1[_m, 1].min())
    res["geometry"]["toe_cover"] = {"sock_ymin_mm": round(float(_sv[:, 1].min() * 1000), 2), "foot_ymin_mm": round(_ym * 1000, 2),
                                    "beyond_tip_mm": round((_ym - float(_sv[:, 1].min())) * 1000, 2),
                                    "foot_verts_beyond_sock_cap": int((v1[_m, 1] < _sv[:, 1].min() - 1e-9).sum()), "n_foot_verts": int(_m.sum()),
                                    "criteria": "body verts with z<zmin_sock+20mm and x within sock x-range ±30mm"}
    res["static"] = eval_sock_state(sock, sock["V"], v1, v1)
    res["static"].update(cuff_drift(sock, sock["V"], v1, v1))
    aniso_rest = surf_metrics(sock, sock["V"])[0]; res["static"]["surf"] = aniso_rest
    states = {}
    # 1) cheap dense-only sweep over Laplacian smoothing k (LBS and DQS)
    sweep_k = {}
    for k in range(0, 5):
        Wk = d.smooth_weights(W, sock["F"], k, lam=0.5) if k > 0 else W
        for skin, sk in (("LBS", e5.lbs_dense), ("DQS", d.dqs)):
            S = sk(sock["V"], rest1, pose1, Wk)
            bm_tmp = trimesh.Trimesh(b_dyn, tris, process=False)
            st_c = d.clearance_stats(bm_tmp, bm_tmp.face_normals, S, sock["st"])
            an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock, S)
            sweep_k[f"{skin}_k{k}"] = {"dense_min_clearance_mm": st_c["min_clearance_mm"], "penetrating_samples": st_c["penetrating_samples"],
                                       "longitudinal_stretch": [round(float((l1 / l0).min()), 3), round(float((l1 / l0).max()), 3)],
                                       "circumferential_stretch": [round(float((c1 / c0).min()), 3), round(float((c1 / c0).max()), 3)],
                                       "shear_max_deg": round(float(sh.max()), 2)}
            print(f"[sweep_k] {skin} k={k}: dense_min {st_c['min_clearance_mm']} L {sweep_k[f'{skin}_k{k}']['longitudinal_stretch']} C {sweep_k[f'{skin}_k{k}']['circumferential_stretch']}", flush=True)
    res["weight_smoothing_sweep_dense_only"] = sweep_k
    # 2) full exact eval for selected configs (k=0 and k=2 for both skins, k=4 DQS)
    for wname, k, sk in (("C0_LBS_k0", 0, e5.lbs_dense), ("D0_DQS_k0", 0, d.dqs), ("D2_DQS_k2", 2, d.dqs)):
        t = time.time()
        Wk = d.smooth_weights(W, sock["F"], k, lam=0.5) if k > 0 else W
        S = sk(sock["V"], rest1, pose1, Wk)
        st_res = eval_sock_state(sock, S, b_dyn, b_dyn)
        st_res.update(edge_stats(sock, S))
        st_res.update(cuff_drift(sock, S, v1, b_dyn))
        an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock, S)
        st_res["surf"] = an
        st_res["aniso"] = aniso_report(l0, l1, c0, c1, zr, sh, ang, None, knee1, S)
        st_res["weights"] = wname; st_res["elapsed_s"] = round(time.time() - t, 1)
        states[wname] = st_res
        print(f"[fullsock] {wname}: dense_min {st_res['min_clearance_mm']} tri {st_res.get('triangle_intersections_sock_body')} self {st_res.get('sock_self_intersections')} L {st_res['aniso']['longitudinal_stretch_all']} C {st_res['aniso']['circumferential_stretch_all']} shear_max {st_res['aniso']['shear_change_deg_all']['max']} ({st_res['elapsed_s']}s)", flush=True)
        if wname == "D2_DQS_k2":
            S_d4 = S
        del S
    # 3) pose-space corrective on top of D2 (DQS k2)
    t = time.time()
    Wk2 = d.smooth_weights(W, sock["F"], 2, lam=0.5)
    S_d2 = d.dqs(sock["V"], rest1, pose1, Wk2)
    S_c, cinfo = pose_corrective(S_d2, sock, b_dyn, tris, target_mm=4.0)
    st_res = eval_sock_state(sock, S_c, b_dyn, b_dyn)
    st_res.update(edge_stats(sock, S_c))
    st_res.update(cuff_drift(sock, S_c, v1, b_dyn))
    an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock, S_c)
    st_res["surf"] = an
    st_res["aniso"] = aniso_report(l0, l1, c0, c1, zr, sh, ang, None, knee1, S_c)
    st_res["weights"] = "DQS smooth k=2 + pose corrective (push-out diffused, target 4.0 mm)"
    st_res["corrective"] = cinfo
    st_res["max_vertex_displacement_vs_D2_mm"] = round(float(np.linalg.norm(S_c - S_d2, axis=1).max() * 1000), 3)
    st_res["mean_vertex_displacement_vs_D2_mm"] = round(float(np.linalg.norm(S_c - S_d2, axis=1).mean() * 1000), 3)
    st_res["elapsed_s"] = round(time.time() - t, 1)
    states["D2C_DQS_k2_corrective"] = st_res
    S_d4 = S_c
    print(f"[fullsock] D2C: dense_min {st_res['min_clearance_mm']} tri {st_res.get('triangle_intersections_sock_body')} self {st_res.get('sock_self_intersections')} L {st_res['aniso']['longitudinal_stretch_all']} C {st_res['aniso']['circumferential_stretch_all']} corr {cinfo} push_max {st_res['max_vertex_displacement_vs_D2_mm']}mm ({st_res['elapsed_s']}s)", flush=True)
    res["dynamic_D4"] = states
    # --- export npz for Blender native check
    Wk = d.smooth_weights(W, sock["F"], 2, lam=0.5)
    S_lbs = e5.lbs_dense(sock["V"], rest1, pose1, Wk)
    S_dqs = d.dqs(sock["V"], rest1, pose1, Wk)
    # top-4 weights
    idx = np.argsort(-Wk, axis=1)[:, :4]; wtop = np.take_along_axis(Wk, idx, axis=1); wtop /= wtop.sum(1, keepdims=True)
    npz_path = out / "e6_fullsock.npz"
    np.savez_compressed(npz_path, sock_V=sock["V"], sock_F=sock["F"], sock_Fcap=sock["Fcap"], sock_tri_inner=sock["tri_inner"],
                        sock_stations=sock["stations"], sock_station_v=sock["station_v"], NS=sock["NS"],
                        sock_w_idx=idx, sock_w_val=wtop, W_full=Wk.astype(np.float32),
                        rest=rest1, pose=pose1, names=np.array(names), parents=np.array(parents),
                        body_v=v1, body_tris=tris, body_dyn=b_dyn, body_Wb=Wb.astype(np.float32),
                        sock_pose_lbs=S_lbs, sock_pose_dqs=S_dqs, knee1=knee1, ankle1=ankle1)
    print(f"[fullsock] npz -> {npz_path} ({npz_path.stat().st_size/1e6:.1f} MB)", flush=True)
    # --- render (existing z-buffer views)
    if do_render:
        try:
            kb = names.index("lowerleg01.R")
            views = [("static full sock (dense min %.2f mm)" % res["static"]["min_clearance_mm"], v1, tris, sock["V"], sock["st"], sock["tri_inner"], None, tuple(np.asarray(rest1[kb, :3, 3])))]
            d4 = states["D2C_DQS_k2_corrective"]
            # per-tri stretch for render: max edge ratio of its 3 edges
            e = np.concatenate([sock["st"][:, [0, 1]], sock["st"][:, [1, 2]], sock["st"][:, [2, 0]]])
            r0 = np.linalg.norm(sock["V"][e[:, 0]] - sock["V"][e[:, 1]], axis=1); r1 = np.linalg.norm(S_d4[e[:, 0]] - S_d4[e[:, 1]], axis=1)
            tri_st = (r1 / np.maximum(r0, 1e-12)).reshape(3, -1).max(0)
            v_d4 = d4
            views.append((f"dynamic D2 DQS k2 + corrective (dense min {v_d4['min_clearance_mm']} mm, tri {v_d4['triangle_intersections_sock_body']}, self {v_d4['sock_self_intersections']})", b_dyn, tris, S_d4, sock["st"], sock["tri_inner"], tri_st, tuple(np.asarray(pose1[kb, :3, 3]))))
            d.render_views(views, out / "e6_views.png")
            print("[fullsock] rendered", flush=True)
        except Exception as ex:
            print("render failed:", ex, flush=True)
    res["elapsed_s"] = round(time.time() - t0, 1)
    (out / "e6_fullsock_report.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    return res


def phase_density(model, out):
    t0 = time.time()
    b = make_body(model)
    v1, tris, rest1, Wb, names, parents, leg_set = b["v"], b["tris"], b["rest"], b["Wb"], b["names"], b["parents"], b["leg_set"]
    body1 = b["body"]; knee1, ankle1 = b["knee1"], b["ankle1"]
    pose1 = e5.chain_pose(rest1, names, parents, ROTS)
    b_dyn = e5.lbs_dense(v1, rest1, pose1, Wb)
    variants = [("ref_26_12_36_56", 26, 12, 36, 56, False),
                ("uniform_mid_20_6_22_40", 20, 6, 22, 40, False),
                ("uniform_low_16_5_18_32", 16, 5, 18, 32, False),
                ("uniform_min_13_4_15_26", 13, 4, 15, 26, False),
                ("adaptive_mid_20_6_22_40", 20, 6, 22, 40, True),
                ("adaptive_low_16_5_18_32", 16, 5, 18, 32, True),
                ("adaptive_min_13_4_15_26", 13, 4, 15, 26, True)]
    rows = {}
    for name, a, c, f, ns, ad in variants:
        t = time.time()
        sock = build_full_sock(body1, knee1, ankle1, a, c, f, ns, adaptive=ad)
        sock["knee1"] = knee1
        W = e5.transfer_weights(sock["V"], v1, Wb, rest1, names, parents, leg_set, "surface_interp")
        Wk = d.smooth_weights(W, sock["F"], 4, lam=0.5)
        S = d.dqs(sock["V"], rest1, pose1, Wk)
        bm_dyn = trimesh.Trimesh(b_dyn, tris, process=False)
        pre = d.clearance_stats(bm_dyn, bm_dyn.face_normals, S, sock["st"])
        Sc, cinfo = pose_corrective(S, sock, b_dyn, tris, target_mm=4.0, max_rounds=24)
        st_res = eval_sock_state(sock, Sc, b_dyn, b_dyn, do_exact=True)
        st_res.update(edge_stats(sock, Sc))
        an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock, Sc)
        st_res["aniso"] = aniso_report(l0, l1, c0, c1, zr, sh, ang, None, knee1, Sc)
        st_res["pre_corrective"] = {"dense_min_clearance_mm": pre["min_clearance_mm"], "penetrating_samples": pre["penetrating_samples"]}
        st_res["corrective"] = cinfo
        st_res["max_vertex_push_mm"] = round(float(np.linalg.norm(Sc - S, axis=1).max() * 1000), 3)
        stat = d.clearance_stats(body1, body1.face_normals, sock["V"], sock["st"])
        row = {"geometry": sock["info"], "static_dense": stat, "dynamic_D4_DQS_k4": st_res, "elapsed_s": round(time.time() - t, 1)}
        rows[name] = row
        print(f"[density] {name}: tris {sock['info']['triangles']} static_min {stat['min_clearance_mm']} dyn_min {st_res['min_clearance_mm']} tri {st_res['triangle_intersections_sock_body']} self {st_res['sock_self_intersections']} L {st_res['aniso']['longitudinal_stretch_all']} C {st_res['aniso']['circumferential_stretch_all']} ({row['elapsed_s']}s)", flush=True)
    rep = {"variants": rows, "elapsed_s": round(time.time() - t0, 1),
           "note": "all variants rebuilt from the same E4 body with identical base inner target (5.0 mm) + wall 2 mm + local per-ring feedback to dense static target 4.0 mm; DQS k=4 weights"}
    (out / "e6_density_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
    return rep


# ---- sweep workers (module-level globals for fork)
_G = {}
def _sweep_init(body_key, data):
    _G.clear(); _G[body_key] = data

def _sweep_one(args):
    body_key, hip, flex, ankle = args
    g = _G[body_key]
    rest1, names, parents, v1, tris, Wb = g["rest"], g["names"], g["parents"], g["v"], g["tris"], g["Wb"]
    rots = [("upperleg01.R", "x", float(hip)), ("lowerleg01.R", "x", float(flex)), ("foot.R", "x", float(ankle))]
    pose = e5.chain_pose(rest1, names, parents, rots)
    b_dyn = e5.lbs_dense(v1, rest1, pose, Wb)
    S = d.dqs(g["V"], rest1, pose, g["Wk"])
    bm = trimesh.Trimesh(b_dyn, tris, process=False)
    st = d.clearance_stats(bm, bm.face_normals, S, g["st"])
    return (body_key, hip, flex, ankle, st["min_clearance_mm"], st["penetrating_samples"], S.astype(np.float32))

def _exact_one(args):
    body_key, hip, flex, ankle = args
    g = _G[body_key]
    rest1, names, parents, v1, tris, Wb = g["rest"], g["names"], g["parents"], g["v"], g["tris"], g["Wb"]
    rots = [("upperleg01.R", "x", float(hip)), ("lowerleg01.R", "x", float(flex)), ("foot.R", "x", float(ankle))]
    pose = e5.chain_pose(rest1, names, parents, rots)
    b_dyn = e5.lbs_dense(v1, rest1, pose, Wb)
    S = d.dqs(g["V"], rest1, pose, g["Wk"])
    bm = trimesh.Trimesh(b_dyn, tris, process=False)
    out = d.clearance_stats(bm, bm.face_normals, S, g["st"])
    out["triangle_intersections_sock_body"] = int(e5.intersect_pairs(S[g["st"]], b_dyn[tris]))
    out["sock_self_intersections"] = int(e5.self_intersections(S[g["st"]], g["trisets"]))
    sock_stub = {"V": g["V"], "F": g["F"], "st": g["st"], "NS": g["NS"], "stations": g["stations"], "knee1": g["knee1"]}
    an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock_stub, S)
    out["aniso"] = aniso_report(l0, l1, c0, c1, zr, sh, ang, None, g["knee1"], S)
    out["edge"] = edge_stats(sock_stub, S)
    out["volume_cm3"] = round(float(trimesh.Trimesh(S, g["st"], process=False).volume * 1e6), 2)
    return (body_key, hip, flex, ankle, out)


def phase_sweep(model, out, n_jobs=4):
    import multiprocessing as mp
    t0 = time.time()
    bodies = {"neutral": {"weight": 0.5}, "slim": {"weight": 0.25}, "heavy": {"weight": 0.75}}
    data = {}
    for key, phen in bodies.items():
        b = make_body(model, phen)
        sock = build_full_sock(b["body"], b["knee1"], b["ankle1"], 14, 7, 18, 32, adaptive=False)
        sock["knee1"] = b["knee1"]
        W = e5.transfer_weights(sock["V"], b["v"], b["Wb"], b["rest"], b["names"], b["parents"], b["leg_set"], "surface_interp")
        Wk = d.smooth_weights(W, sock["F"], 4, lam=0.5)
        stat = d.clearance_stats(b["body"], b["body"].face_normals, sock["V"], sock["st"])
        print(f"[sweep] body {key}: sock tris {sock['info']['triangles']} static dense min {stat['min_clearance_mm']} vol {sock['info']['volume_cm3']}", flush=True)
        data[key] = {"rest": b["rest"], "names": b["names"], "parents": b["parents"], "v": b["v"], "tris": b["tris"], "Wb": b["Wb"],
                     "V": sock["V"], "F": sock["F"], "st": sock["st"], "Wk": Wk, "NS": sock["NS"], "stations": sock["stations"],
                     "trisets": [set(t) for t in sock["st"]], "knee1": b["knee1"], "static": stat, "geom": sock["info"]}
    hips = [0, 30, 60]; flexes = [0, 20, 40, 60, 90]; ankles = [-30, -15, 0, 15, 30]
    tasks = [(k, h, f, a) for k in bodies for h in hips for f in flexes for a in ankles]
    BLIND = {(0, 90, 30), (60, 60, -30), (30, 90, 0), (60, 90, -30), (0, 60, 30), (30, 60, 15), (60, 90, 30), (0, 0, -30), (30, 0, 30), (60, 20, -30)}
    ctx = mp.get_context("fork")
    coarse = {}
    for key in bodies:
        with ctx.Pool(n_jobs, initializer=_sweep_init, initargs=(key, data[key])) as pool:
            rows = pool.map(_sweep_one, [t for t in tasks if t[0] == key], chunksize=4)
        cl = []
        for (k, h, f, a, mc, pen, S) in rows:
            cl.append({"hip": h, "flex": f, "ankle": a, "dense_min_clearance_mm": mc, "penetrating_samples": pen, "blind": (h, f, a) in BLIND})
        coarse[key] = cl
        vals = np.array([r["dense_min_clearance_mm"] for r in cl])
        print(f"[sweep] {key}: {len(cl)} poses, dense_min min {vals.min():.2f} med {np.median(vals):.2f} max {vals.max():.2f}; <0: {(vals<0).sum()} <2mm: {(vals<2).sum()}  ({time.time()-t0:.0f}s)", flush=True)
    # exact on blind + 6 riskiest non-blind per body
    exact_tasks = []
    chosen = {}
    for key in bodies:
        cl = coarse[key]
        blind = [(key, r["hip"], r["flex"], r["ankle"]) for r in cl if r["blind"]]
        nb = sorted([r for r in cl if not r["blind"]], key=lambda r: r["dense_min_clearance_mm"])[:6]
        sel = blind + [(key, r["hip"], r["flex"], r["ankle"]) for r in nb]
        chosen[key] = {"blind": [(r["hip"], r["flex"], r["ankle"]) for r in cl if r["blind"]],
                       "riskiest_nonblind": [(r["hip"], r["flex"], r["ankle"]) for r in nb]}
        exact_tasks += sel
    exact = []
    for key in bodies:
        tk = [t for t in exact_tasks if t[0] == key]
        with ctx.Pool(n_jobs, initializer=_sweep_init, initargs=(key, data[key])) as pool:
            exact += pool.map(_exact_one, tk, chunksize=1)
    ex_rows = []
    for (k, h, f, a, o) in exact:
        o = dict(o); o.update({"body": k, "hip": h, "flex": f, "ankle": a, "blind": (h, f, a) in BLIND}); ex_rows.append(o)
        print(f"[exact] {k} ({h},{f},{a}) blind={o['blind']}: dense_min {o['min_clearance_mm']} tri {o['triangle_intersections_sock_body']} self {o['sock_self_intersections']} L {o['aniso']['longitudinal_stretch_all']} C {o['aniso']['circumferential_stretch_all']}", flush=True)
    rep = {"grid": {"hip": hips, "flex": flexes, "ankle": ankles, "n_per_body": len(hips) * len(flexes) * len(ankles)},
           "bodies": {k: {"phenotype": v, "sock_triangles": data[k]["geom"]["triangles"], "sock_static_dense_min_mm": data[k]["static"]["min_clearance_mm"]}
                      for k, v in bodies.items()},
           "coarse": coarse, "selected": chosen, "exact": ex_rows,
           "skinning": "body LBS; sock surface_interp weights + Laplacian k=4 + DQS (D4); no corrective yet",
           "blind_definition": "10 poses per body never used in any weight/geometry construction (Laplacian smoothing is pose-agnostic), reported separately from the 6 lowest-clearance non-blind poses",
           "elapsed_s": round(time.time() - t0, 1)}
    (out / "e6_sweep_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
    return rep


def _corrective_one(args):
    body_key, hip, flex, ankle = args
    g = _G[body_key]
    rest1, names, parents, v1, tris, Wb = g["rest"], g["names"], g["parents"], g["v"], g["tris"], g["Wb"]
    rots = [("upperleg01.R", "x", float(hip)), ("lowerleg01.R", "x", float(flex)), ("foot.R", "x", float(ankle))]
    pose = e5.chain_pose(rest1, names, parents, rots)
    b_dyn = e5.lbs_dense(v1, rest1, pose, Wb)
    S = d.dqs(g["V"], rest1, pose, g["Wk"])
    bm = trimesh.Trimesh(b_dyn, tris, process=False)
    pre = d.clearance_stats(bm, bm.face_normals, S, g["st"])
    sock = {"V": g["V"], "F": g["F"], "st": g["st"], "tri_inner": g["tri_inner"], "NS": g["NS"], "stations": g["stations"], "knee1": g["knee1"]}
    Sc, info = pose_corrective(S, sock, b_dyn, tris, target_mm=4.0, max_rounds=24)
    out = d.clearance_stats(bm, bm.face_normals, Sc, g["st"])
    out["triangle_intersections_sock_body"] = int(e5.intersect_pairs(Sc[g["st"]], b_dyn[tris]))
    out["sock_self_intersections"] = int(e5.self_intersections(Sc[g["st"]], g["trisets"]))
    an, l0, l1, c0, c1, zr, sh, ang = surf_metrics(sock, Sc)
    out["aniso"] = aniso_report(l0, l1, c0, c1, zr, sh, ang, None, g["knee1"], Sc)
    out["pre_corrective_dense_min_mm"] = pre["min_clearance_mm"]
    out["corrective"] = info
    out["max_vertex_push_mm"] = round(float(np.linalg.norm(Sc - S, axis=1).max() * 1000), 3)
    return (body_key, hip, flex, ankle, out)


def phase_sweep_corrective(model, out, n_jobs=4, report_name="e6_sweep_report.json"):
    """Re-evaluate the selected sweep poses (blind + riskiest non-blind) with the DQS k=4 low-density sock
    followed by the pose corrective; reads the selection written by phase_sweep."""
    import multiprocessing as mp
    t0 = time.time()
    rep_path = out / report_name
    sel_rep = json.loads(rep_path.read_text())
    bodies = {"neutral": {"weight": 0.5}, "slim": {"weight": 0.25}, "heavy": {"weight": 0.75}}
    data = {}
    for key, phen in bodies.items():
        b = make_body(model, phen)
        sock = build_full_sock(b["body"], b["knee1"], b["ankle1"], 14, 7, 18, 32, adaptive=False)
        W = e5.transfer_weights(sock["V"], b["v"], b["Wb"], b["rest"], b["names"], b["parents"], b["leg_set"], "surface_interp")
        Wk = d.smooth_weights(W, sock["F"], 4, lam=0.5)
        data[key] = {"rest": b["rest"], "names": b["names"], "parents": b["parents"], "v": b["v"], "tris": b["tris"], "Wb": b["Wb"],
                     "V": sock["V"], "F": sock["F"], "st": sock["st"], "tri_inner": sock["tri_inner"], "Wk": Wk, "NS": sock["NS"],
                     "stations": sock["stations"], "trisets": [set(t) for t in sock["st"]], "knee1": b["knee1"]}
    BLIND = {(0, 90, 30), (60, 60, -30), (30, 90, 0), (60, 90, -30), (0, 60, 30), (30, 60, 15), (60, 90, 30), (0, 0, -30), (30, 0, 30), (60, 20, -30)}
    ctx = mp.get_context("fork")
    rows = []
    for key in bodies:
        chosen = [(key, *p) for p in sel_rep["selected"][key]["blind"] + sel_rep["selected"][key]["riskiest_nonblind"]]
        with ctx.Pool(n_jobs, initializer=_sweep_init, initargs=(key, data[key])) as pool:
            res = pool.map(_corrective_one, chosen, chunksize=1)
        for (k, h, f, a, o) in res:
            o = dict(o); o.update({"body": k, "hip": h, "flex": f, "ankle": a, "blind": (h, f, a) in BLIND}); rows.append(o)
            print(f"[corr] {k} ({h},{f},{a}) blind={o['blind']}: pre {o['pre_corrective_dense_min_mm']} -> post {o['min_clearance_mm']} tri {o['triangle_intersections_sock_body']} self {o['sock_self_intersections']} push {o['max_vertex_push_mm']} rounds {o['corrective']['rounds']}", flush=True)
    rep = {"poses": rows, "skinning": "low-density full sock (14/7/18/32, 4864 tris) DQS k=4 + pose corrective target 4.0 mm; body LBS",
           "summary": {"n": len(rows), "post_min_clearance_min_mm": min(r["min_clearance_mm"] for r in rows),
                       "n_tri_intersections_total": sum(r["triangle_intersections_sock_body"] for r in rows),
                       "n_self_intersections_total": sum(r["sock_self_intersections"] for r in rows),
                       "n_poses_with_self_intersections": sum(1 for r in rows if r["sock_self_intersections"] > 0),
                       "n_poses_with_tri_intersections": sum(1 for r in rows if r["triangle_intersections_sock_body"] > 0)},
           "elapsed_s": round(time.time() - t0, 1)}
    (out / "e6_sweep_corrective_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
    return rep


def main():
    global BODY_TRIS
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["fullsock", "density", "sweep", "sweep_corrective", "all"], default="all")
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e6")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    BODY_TRIS = e5.tris_of(model.faces.numpy().astype(np.int64))
    if args.phase in ("fullsock", "all"):
        phase_fullsock(model, out, do_render=not args.no_render)
    if args.phase in ("density", "all"):
        phase_density(model, out)
    if args.phase in ("sweep", "all"):
        phase_sweep(model, out)
    if args.phase == "sweep_corrective":
        phase_sweep_corrective(model, out)


if __name__ == "__main__":
    main()