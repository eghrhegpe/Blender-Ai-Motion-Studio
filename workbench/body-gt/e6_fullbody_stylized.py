"""E6：完整人体局部风格化 + 语义预形变对照 + 极端面标记 + E5 袜筒适配 + Blender 原生验证。

问题来源：E3 的单腿实验在 z=-0.05 人为切断拓扑，产生阶梯截断环。E6 不切网格：
  A 基线      完整 Anny 网格上，对右腿（z<=-0.13 全权重，-0.13..-0.03 平滑衰减到 0）
              做模板 SDF + 全局 ARAP 局部拟合；骨盆/躯干/手臂顶点完全不动。
  B 足部低权重 同 A，但足部边 ARAP 权重降到 0.2，验证直接放松足部约束的代价。
  C 语义预形变 按目标腿截面（大腿/膝/小腿/踝的宽、深与中心偏移）预调整 Anny，
              ARAP 参考改为预形变网格，再做同款 SDF 精拟合。

输出：out/e6/fullbody_report.json + 图；并调用 e6_blender_native.py 做原生 LBS/细分渲染。
用法：python workbench/body-gt/e6_fullbody_stylized.py --out workbench/body-gt/out/e6
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT / "tools"), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from body_sdf import leg_experiment as le  # noqa: E402
from body_sdf.sdf import LegSDF  # noqa: E402
import e3_topology_transfer as e3  # noqa: E402
import e3_foot_quality as q  # noqa: E402
import e5_independent_sock as e5  # noqa: E402
from probe_anny_reference import anchors, descendants  # noqa: E402

Z_CUT = e3.Z_CUT
GROUND_Z = -0.866
Z_TOP_FADE = -0.03
Z_FULL_FIT = -0.13
FOOT_Z_BAND = -0.78


def build_dense_weights(model):
    labels = list(model.bone_labels)
    W = model.dense_vertex_bone_weights
    W = W.detach().cpu().numpy().astype(np.float64) if hasattr(W, "detach") else np.asarray(W, dtype=np.float64)
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-12)
    return labels, W


def lbs_dense(v, T_rel, W):
    vh = np.concatenate([v, np.ones((len(v), 1))], axis=1)
    out = np.zeros((len(v), 3), dtype=np.float64)
    for b in range(W.shape[1]):
        w = W[:, b]
        if not np.any(w > 1e-8):
            continue
        out += w[:, None] * (vh @ T_rel[b].T)[:, :3]
    return out


def fit_fullbody(v_ref, tgt, Wb, L_idx, lam_arap=1.1, foot_alpha=1.0,
                 outer=50, inner=20, lr=0.002, eps_m=0.0005, log_every=10):
    v0 = np.asarray(v_ref, dtype=np.float64)
    n = len(v0)
    wl = np.clip(Wb[:, L_idx].sum(1), 0.0, 1.0)
    z = v0[:, 2]
    t = np.clip((z - Z_TOP_FADE) / (Z_FULL_FIT - Z_TOP_FADE), 0.0, 1.0)
    zf = t * t * (3.0 - 2.0 * t)
    zf[z <= Z_FULL_FIT] = 1.0
    zf[z >= Z_TOP_FADE] = 0.0
    wdata = wl * zf
    act = (wl > 0.002) & (z < 0.0)
    active_idx = np.where((wdata > 1e-6) & (z < 0.0))[0]
    wt = torch.tensor(wdata[active_idx], dtype=torch.float32)
    wt = wt / wt.sum()

    quads_all = QUADS
    ed = e3.edge_struct(quads_all)[0]
    src, dst = ed[:, 0], ed[:, 1]
    ea = act[src] | act[dst]
    esrc, edst = src[ea], dst[ea]
    src_np = np.concatenate([esrc, edst])
    dst_np = np.concatenate([edst, esrc])
    src_t = torch.tensor(src_np, dtype=torch.long)
    dst_t = torch.tensor(dst_np, dtype=torch.long)

    v0t = torch.tensor(v0, dtype=torch.float32)
    e0 = v0t[src_t] - v0t[dst_t]
    # foot region edge mask for variant B
    zmid = 0.5 * (v_ref[esrc, 2] + v_ref[edst, 2])
    fm = np.clip((-0.79 - zmid) / 0.03, 0.0, 1.0)
    fa = 1.0 - (1.0 - foot_alpha) * fm
    fa_dir = torch.tensor(np.concatenate([fa, fa]), dtype=torch.float32)

    disp = torch.zeros_like(v0t, requires_grad=True)
    opt = torch.optim.Adam([disp], lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=outer * inner, eta_min=lr * 0.1)
    R = torch.eye(3).unsqueeze(0).repeat(n, 1, 1)
    act_t = torch.tensor(act.astype(np.float32))[:, None]
    trace = []
    t0 = time.time()
    de = arap = None
    for oi in range(outer):
        with torch.no_grad():
            R = e3.arap_rotations(v0t + disp * act_t, v0t, src_t, dst_t)
        for ii in range(inner):
            opt.zero_grad()
            vv = v0t + disp * act_t
            e = vv[src_t] - vv[dst_t]
            r = e - (R[src_t] @ e0.unsqueeze(-1)).squeeze(-1)
            arap = torch.sqrt((fa_dir * (r * r).sum(1)).sum() / fa_dir.sum() + 1e-16) * 1000.0
            d = tgt.raw(vv[active_idx])
            de = (wt * torch.sqrt(d * d + eps_m * eps_m)).sum() * 1000.0
            loss = de + lam_arap * arap
            loss.backward()
            opt.step()
            sched.step()
        if (oi + 1) % log_every == 0 or oi == 0 or oi == outer - 1:
            trace.append({"outer": oi + 1, "step": (oi + 1) * inner,
                          "data_mm": round(float(de.detach()), 4),
                          "arap_rms_mm": round(float(arap.detach()), 4),
                          "seconds": round(time.time() - t0, 1)})
    vf = (v0t + disp * act_t).detach().numpy().astype(np.float64)
    return vf, {"trace": trace, "active_vertices": int(act.sum()), "data_vertices": int(len(active_idx)),
                "active_edges_undirected": int(len(esrc)), "seconds": round(time.time() - t0, 1),
                "lambda_arap": lam_arap, "foot_alpha": foot_alpha, "outer": outer, "inner": inner, "lr": lr}


def section_bbox(mesh, z, side):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    ps = [np.asarray(p) for p in sec.discrete]
    if side == "pos":
        ps = [p for p in ps if p[:, 0].mean() > 0.02]
    else:
        ps = [max(ps, key=len)]
    if not ps:
        raise RuntimeError(f"no section loop at z={z}")
    p = ps[0]
    return (float(p[:, 0].min()), float(p[:, 0].max()), float(p[:, 1].min()), float(p[:, 1].max()),
            float((p[:, 0].min() + p[:, 0].max()) / 2), float((p[:, 1].min() + p[:, 1].max()) / 2))


def predeform_semantic(v0, tv, tf, Wb, L_idx):
    """C: scale neutral leg cross-sections about their centres to target section bbox (semantic widths/depths)."""
    labels = None
    wl = np.clip(Wb[:, L_idx].sum(1), 0.0, 1.0)
    nm = trimesh.Trimesh(v0, e3.fan_tris(QUADS), process=False)
    tm = trimesh.Trimesh(tv, tf, process=False)
    zs = [-0.22, -0.30, -0.40, -0.50, -0.57, -0.64, -0.70, -0.755]
    prof = []
    for z in zs:
        a = section_bbox(nm, z, "pos")
        b = section_bbox(tm, z, "max")
        prof.append({"z": z, "sx": float(np.clip((b[1] - b[0]) / (a[1] - a[0]), 0.7, 1.3)),
                     "sy": float(np.clip((b[3] - b[2]) / (a[3] - a[2]), 0.6, 1.3)),
                     "dx": float(b[4] - a[4]), "dy": float(b[5] - a[5]),
                     "cx": a[4], "cy": a[5]})
    pz = np.array([p["z"] for p in prof]); psx = np.array([p["sx"] for p in prof]); psy = np.array([p["sy"] for p in prof])
    pdx = np.array([p["dx"] for p in prof]); pdy = np.array([p["dy"] for p in prof])
    pcx = np.array([p["cx"] for p in prof]); pcy = np.array([p["cy"] for p in prof])
    z = v0[:, 2]
    sx_z = np.interp(z, pz, psx); sy_z = np.interp(z, pz, psy); dx_z = np.interp(z, pz, pdx)
    dy_z = np.interp(z, pz, pdy); cx_z = np.interp(z, pz, pcx); cy_z = np.interp(z, pz, pcy)
    ztop, ztop1, zbot1, zbot = -0.07, -0.22, -0.755, -0.795
    t = np.clip((ztop - z) / (ztop - ztop1), 0, 1); topfac = t * t * (3 - 2 * t)
    t2 = np.clip((zbot1 - z) / (zbot1 - zbot), 0, 1); botfac = 1 - t2 * t2 * (3 - 2 * t2)
    alpha = wl * topfac * botfac
    alpha[wl <= 0.002] = 0.0
    sx = 1 + (sx_z - 1) * alpha; sy = 1 + (sy_z - 1) * alpha
    xp = cx_z + (v0[:, 0] - cx_z) * sx + dx_z * alpha
    yp = cy_z + (v0[:, 1] - cy_z) * sy + dy_z * alpha
    vpre = v0.copy(); m = alpha > 1e-8
    vpre[m, 0] = xp[m]; vpre[m, 1] = yp[m]
    return vpre, prof


def extreme_quad_table(v_new, quads, rest_v, label):
    """Per-quad fold/quality flags, including same-quad diagonal fold (shared-vertex pairs excluded from SAT)."""
    qn = v_new[quads]; qr = rest_v[quads]
    e_new = np.stack([np.linalg.norm(qn[:, (i + 1) % 4] - qn[:, i], axis=1) for i in range(4)], 1)
    e_old = np.stack([np.linalg.norm(qr[:, (i + 1) % 4] - qr[:, i], axis=1) for i in range(4)], 1)
    aspect = e_new.max(1) / np.maximum(e_new.min(1), 1e-30)
    def warp(vv):
        p = vv[quads]
        n1 = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        n2 = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])
        c = (n1 * n2).sum(1) / (np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1) + 1e-30)
        return np.degrees(np.arccos(np.clip(c, -1, 1)))
    wdeg = warp(v_new)
    def areas(vv):
        p = vv[quads]
        a1 = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
        a2 = 0.5 * np.linalg.norm(np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0]), axis=1)
        return a1 + a2
    ar = areas(v_new) / np.maximum(areas(rest_v), 1e-30)
    # per-triangle s2 from deformation gradient (same convention as e3_foot_quality.jacobian_metrics)
    tris = e3.fan_tris(quads)
    r0, r1, r2 = rest_v[tris[:, 0]], rest_v[tris[:, 1]], rest_v[tris[:, 2]]
    n0, n1, n2 = v_new[tris[:, 0]], v_new[tris[:, 1]], v_new[tris[:, 2]]
    Er = np.stack([r1 - r0, r2 - r0], 1); En = np.stack([n1 - n0, n2 - n0], 1)
    G = Er @ Er.transpose(0, 2, 1) + 1e-18 * np.eye(2)
    F = En.transpose(0, 2, 1) @ np.linalg.inv(G) @ Er
    S = np.linalg.svd(F, compute_uv=False)[:, :2]
    s2_tri = np.clip(S[:, 1], 0, None)
    s2_q = np.minimum(s2_tri[0::2], s2_tri[1::2])
    crit = (wdeg > 90) | (aspect > 10) | (ar < 0.25) | (s2_q < 0.1)
    cen = rest_v[quads].mean(1)
    legq = (cen[:, 0] > 0.02) & (cen[:, 2] < 0.0)
    qn0 = rest_v[QUADS]; qr0 = rest_v[quads]
    e0q = np.stack([np.linalg.norm(qn0[:, (i + 1) % 4] - qn0[:, i], axis=1) for i in range(4)], 1)
    aspect0 = e0q.max(1) / np.maximum(e0q.min(1), 1e-30)
    def warp0(vv):
        p = vv[quads]
        n1 = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); n2 = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])
        c = (n1 * n2).sum(1) / (np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1) + 1e-30)
        return np.degrees(np.arccos(np.clip(c, -1, 1)))
    wdeg0 = warp0(rest_v)
    crit0 = (wdeg0 > 90) | (aspect0 > 10)
    crit_leg = crit & legq
    idx = np.where(crit_leg)[0]
    baseline_leg = int((crit0 & legq).sum())
    new_vs_neutral = int((crit_leg & ~(crit0)).sum())
    def reg(c):
        if c[:, 2] < FOOT_Z_BAND:
            if c[:, 1] < -0.148: return "toes"
            if c[:, 1] < -0.06: return "forefoot"
            if c[:, 1] < -0.005: return "midfoot"
            return "heel"
        if c[:, 2] < -0.20: return "shin"
        return "thigh_or_other"
    regions = {}
    # vectorized region labels
    c = cen[idx]
    rlabels = np.where(c[:, 2] < FOOT_Z_BAND,
                       np.where(c[:, 1] < -0.148, "toes",
                                np.where(c[:, 1] < -0.06, "forefoot",
                                         np.where(c[:, 1] < -0.005, "midfoot", "heel"))),
                       np.where(c[:, 2] < -0.20, "shin", "thigh_or_other"))
    for r in np.unique(rlabels):
        regions[str(r)] = int((rlabels == r).sum())
    return {
        "label": label,
        "quads_total": int(len(quads)),
        "leg_extreme_quads": int(len(idx)),
        "neutral_leg_extreme_quads": baseline_leg,
        "new_vs_neutral_leg_extreme": new_vs_neutral,
        "by_region": regions,
        "criteria": {"warp_gt90": int((wdeg > 90).sum()), "aspect_gt10": int((aspect > 10).sum()),
                     "area_ratio_lt0.25": int((ar < 0.25).sum()), "s2_lt0.1": int((s2_q < 0.1).sum())},
        "max_warp_deg": round(float(wdeg.max()), 2),
        "max_aspect": round(float(aspect.max()), 2),
        "min_area_ratio": round(float(ar.min()), 3),
        "min_s2": round(float(s2_q.min()), 4),
        "indices": [int(x) for x in idx],
        "centroids_rest_mm": [[round(float(y) * 1000, 1) for y in cen[i]] for i in idx],
    }


def fullbody_metrics(v, name, neutral_v, used, lv0, lquads, ltr, ledges, tv, tf, bnd, tgt):
    vl = v[used]
    fl = q.flip_regions(lv0, vl, ltr, ledges)
    fiou = q.foot_silhouette_iou(vl, ltr, tv, tf, bnd)
    sil = q.fast_silhouette_metrics(vl, ltr, tv, tf, bnd)
    geo = {
        "flip_regions": fl,
        "sdf_surface_residual": e3.sdf_residual(tgt, vl, ltr, n=8000),
        "foot": q.foot_metrics(tgt, tv, tf, vl, ltr),
        "foot_silhouette": fiou,
        "silhouette": sil,
        "quad_quality": e3.quad_quality(vl, lquads, rest_v=lv0),
        "extra_quad_quality": q.extra_quad_metrics(vl, lquads, lv0),
        "jacobian": q.jacobian_metrics(vl, lquads, lv0),
        "self_intersection_leg": q.self_intersections(vl, ltr),
        "cut_ring": q.ring_metrics(lv0, vl, lquads),
        "topology_leg": e3.topology_summary(lquads),
    }
    # full-body unchanged checks
    d = v - neutral_v
    disp = np.linalg.norm(d, axis=1) * 1000.0
    z = neutral_v[:, 2]
    wl = np.clip(Wb[:, L_IDX].sum(1), 0, 1)
    act = (wl > 0.002) & (z < 0.0)
    ed = e3.edge_struct(QUADS)[0]
    l0 = np.linalg.norm(neutral_v[ed[:, 0]] - neutral_v[ed[:, 1]], axis=1)
    l1 = np.linalg.norm(v[ed[:, 0]] - v[ed[:, 1]], axis=1)
    ratio = l1 / np.maximum(l0, 1e-30)
    midz = 0.5 * (z[ed[:, 0]] + z[ed[:, 1]])
    band = (midz < Z_TOP_FADE) & (midz > -0.16)
    tri = e3.fan_tris(QUADS)
    tc = neutral_v[tri].mean(1)
    tband = (tc[:, 2] < Z_TOP_FADE) & (tc[:, 2] > Z_TOP_FADE - 0.02)
    # orientation flips inside transition band: use dot normals
    n0 = np.cross(neutral_v[tri[:, 1]] - neutral_v[tri[:, 0]], neutral_v[tri[:, 2]] - neutral_v[tri[:, 0]])
    n1 = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
    dot = (n0 * n1).sum(1) / np.maximum(np.linalg.norm(n0, axis=1) * np.linalg.norm(n1, axis=1), 1e-30)
    topo_full = e3.topology_summary(QUADS)
    # labels used by A/B/C: unique indices of changed faces
    full_info = {
        "topology_full": topo_full,
        "moved_vertices": int((disp > 0.001).sum()),
        "moved_fraction": round(float((disp > 0.001).mean()), 4),
        "outside_leg_max_disp_mm": round(float(disp[~act].max()), 4),
        "thigh_above_0_max_disp_mm": round(float(disp[z > 0.0].max()), 4),
        "transition_band": {"z": [round(float(-0.16), 2), round(float(Z_TOP_FADE), 2)],
                            "edges": int(band.sum()), "edge_ratio_p05": round(float(np.percentile(ratio[band], 5)), 3),
                            "edge_ratio_max": round(float(ratio[band].max()), 3),
                            "max_disp_mm": round(float(disp[(z < Z_TOP_FADE) & (z > -0.16)].max()), 2),
                            "top_face_flips": int((dot[tband] < 0).sum())},
        "boundary_edges_after": int(topo_full["boundary_edges"]),
    }
    return geo, full_info


# ---------------- sock (adapted from e5 to the +X / .L leg) ----------------
def section_loop_plus(v, tris, z):
    mesh = trimesh.Trimesh(v, tris, process=False)
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        raise RuntimeError(f"no section at z={z}")
    best = None
    for poly in sec.discrete:
        p2 = np.asarray(poly)[:, :2]
        c = p2.mean(0)
        if c[0] > 0.02 and abs(c[0] - 0.17) < 0.12:
            if best is None or abs(c[0] - 0.17) < abs(best.mean(0)[0] - 0.17):
                best = p2
    if best is None:
        best = max((np.asarray(p)[:, :2] for p in sec.discrete), key=lambda p: p[:, 0].mean())
    return best


def build_sock_tube_plus(v, tris, z_bottom, z_top):
    zs = z_bottom + (z_top - z_bottom) * (np.linspace(0.0, 1.0, e5.NRINGS) ** 1.6)
    outer, inner = [], []
    for z in zs:
        zz = float(z) + 1e-5
        loop = section_loop_plus(v, tris, zz)
        ro = e5.offset_ring(loop, e5.OUT_MM / 1000.0)
        ri = e5.offset_ring(loop, e5.IN_MM / 1000.0)
        outer.append(np.concatenate([ro, np.full((e5.NSEG, 1), zz)], axis=1))
        inner.append(np.concatenate([ri, np.full((e5.NSEG, 1), zz)], axis=1))
    outer = np.stack(outer); inner = np.stack(inner)
    V = np.concatenate([outer.reshape(-1, 3), inner.reshape(-1, 3)], axis=0)
    R, S = e5.NRINGS, e5.NSEG
    def O(r, s): return r * S + (s % S)
    def I(r, s): return R * S + r * S + (s % S)
    F = []
    for r in range(R - 1):
        for s in range(S):
            F.append([O(r, s), O(r, s + 1), O(r + 1, s + 1), O(r + 1, s)])
            F.append([I(r, s), I(r + 1, s), I(r + 1, s + 1), I(r, s + 1)])
    for s in range(S):
        F.append([O(0, s), I(0, s), I(0, s + 1), O(0, s + 1)])
        F.append([O(R - 1, s), O(R - 1, s + 1), I(R - 1, s + 1), I(R - 1, s)])
    VV = V.copy()
    body_mesh = trimesh.Trimesh(v, tris, process=False)
    for _ in range(3):
        qq, d, _ = trimesh.proximity.closest_point(body_mesh, VV)
        sd_mm = trimesh.proximity.signed_distance(body_mesh, VV) * 1000.0
        for half, target in ((slice(0, R * S), e5.OUT_MM), (slice(R * S, 2 * R * S), e5.IN_MM)):
            need = sd_mm[half] > -target + 0.05
            idxs = np.arange(len(VV))[half][need]
            for i in idxs:
                dirv = VV[i] - qq[i]; ln = np.linalg.norm(dirv)
                if ln < 1e-9:
                    dirv = VV[i] - np.array([VV[i, 0] + 0.15, VV[i, 1], 0.0]); ln = np.linalg.norm(dirv)
                step = (-sd_mm[i] - target + 0.1) / 1000.0
                if step > 0:
                    VV[i] = VV[i] + dirv / ln * step
    F = np.asarray(F, dtype=np.int64)
    ts = e5.tris_of(F)
    mesh = trimesh.Trimesh(VV, ts, process=False)
    if mesh.volume < 0:
        F = F[:, ::-1].copy(); mesh = trimesh.Trimesh(VV, e5.tris_of(F), process=False)
    return VV, F, mesh


def sock_suite(v_body, out, Q, parent, names, Wb, L_idx, chain, sign_y, pose_only=None):
    tris_b = e3.fan_tris(QUADS)
    knee_z = float(Q[chain[1], 2, 3]); ankle_z = float(Q[chain[2], 2, 3])
    z_bottom = ankle_z + 0.02; z_top = knee_z + e5.OVER_KNEE_M
    t0 = time.time()
    sock_v, sock_f, sock_mesh = build_sock_tube_plus(v_body, tris_b, z_bottom, z_top)
    sock_tris = e5.tris_of(sock_f)
    sock_tr = e3.fan_tris(sock_f)
    leg_set = set([int(x) for x in L_idx] + descendants(int(chain[0]), parent))
    Wsock = e5.transfer_weights(sock_v, v_body, Wb, Q, names, parent, leg_set, "surface_interp")
    print(f"sock built {len(sock_v)}v/{len(sock_f)}q in {time.time()-t0:.1f}s", flush=True)
    sock_sets = [set(t) for t in sock_tr]

    # only triangles of the +X lower body can touch the sock; crop for intersection prefilter
    ctri = v_body[tris_b].mean(1)
    near_body = (ctri[:, 0] > -0.02) & (ctri[:, 2] < z_top + 0.10) & (ctri[:, 2] > z_bottom - 0.15)
    body_tris_near = tris_b[near_body]
    print(f"sock intersection body tris {len(body_tris_near)}/{len(tris_b)}", flush=True)

    def fast_signed(body_v, s_v):
        # Closest-point signed distance; equivalent to trimesh.signed_distance (validated on static:
        # both give worst -1.129 mm / 0 samples inside) but avoids ray-based contains() blow-up on folded poses.
        m = trimesh.Trimesh(body_v, tris_b, process=False)
        pts = e5.dense_samples(s_v, sock_tr)
        cp, dist, tid = trimesh.proximity.closest_point(m, pts)
        fv = m.vertices[m.faces[tid]]
        n = np.cross(fv[:, 1] - fv[:, 0], fv[:, 2] - fv[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        vol_sign = 1.0 if m.volume > 0 else -1.0
        inside = np.einsum("ij,ij->i", pts - cp, n) * vol_sign < 0
        sd = np.where(inside, 1.0, -1.0) * dist * 1000.0
        return {"worst_signed_clearance_mm": round(float(sd.max()), 3),
                "max_penetration_mm": round(float(max(sd.max(), 0.0)), 3),
                "samples_inside": int((sd > 0.0).sum()), "samples_total": int(len(sd)),
                "min_signed_mm": round(float(sd.min()), 3)}

    def pair_eval(body_v, s_v):
        t0 = time.time(); r_pen = fast_signed(body_v, s_v); tpen = time.time() - t0
        t0 = time.time(); bad = e5.intersect_pairs(s_v[sock_tr], body_v[body_tris_near]); tcross = time.time() - t0
        t0 = time.time(); selfbad = e5.self_intersections(s_v[sock_tr], sock_sets); tself = time.time() - t0
        return {"triangle_intersections_sock_body": int(bad), "sock_self_intersections": int(selfbad), **r_pen,
                "timing": {"pen": round(tpen, 1), "cross": round(tcross, 1), "self": round(tself, 1)}}

    poses = {
        "static": [],
        "knee_60": [(chain[1], "x", sign_y * 60.0)],
        "knee_90": [(chain[1], "x", sign_y * 90.0)],
        "combo_hip30_knee60_ankle20": [(chain[0], "x", sign_y * 30.0), (chain[1], "x", sign_y * 60.0), (chain[2], "x", sign_y * 20.0)],
    }
    res = {}
    for pname, moves in poses.items():
        if pose_only and pname not in pose_only:
            continue
        Wpose = q.build_pose(Q, chain, parent, moves)
        T = Wpose @ np.linalg.inv(Q)
        if moves:
            bd = lbs_dense(v_body, T, Wb)
            sd_ = lbs_dense(sock_v, T, Wsock)
        else:
            bd, sd_ = v_body, sock_v
        t1 = time.time()
        pe = pair_eval(bd, sd_)
        # cuff distance
        body_mesh = trimesh.Trimesh(bd, tris_b, process=False)
        cuff = sd_[(e5.NRINGS - 1) * e5.NSEG: e5.NRINGS * e5.NSEG]
        cuff_d = trimesh.proximity.signed_distance(body_mesh, cuff) * 1000.0
        pe["cuff_signed_dist_mean_mm"] = round(float(cuff_d.mean()), 2)
        pe["cuff_signed_dist_max_mm"] = round(float(cuff_d.max()), 2)
        pe["seconds"] = round(time.time() - t1, 1)
        res[pname] = pe
        print(f"sock {pname}: cross={pe['triangle_intersections_sock_body']} self={pe['sock_self_intersections']} "
              f"worst={pe['worst_signed_clearance_mm']}mm ({pe['seconds']}s)", flush=True)
        import gc; gc.collect()
    return {"sock_vertices": int(len(sock_v)), "sock_quads": int(len(sock_f)), "sock_watertight": bool(sock_mesh.is_watertight),
            "sock_volume_cm3": round(float(sock_mesh.volume * 1e6), 2), "z_range": [round(float(z_bottom), 4), round(float(z_top), 4)],
            "weight_method": "surface_interp", "poses": res}


def export_blender_data(out, v_best, Wb, Q, parent, names, extreme_idx, moves_knee, moves_combo):
    tri = e3.fan_tris(QUADS)
    Wpose = q.build_pose(Q, [CHAIN[0], CHAIN[1], CHAIN[2]], parent, moves_knee)
    T = Wpose @ np.linalg.inv(Q)
    py_knee = lbs_dense(v_best, T, Wb)
    Wpose2 = q.build_pose(Q, [CHAIN[0], CHAIN[1], CHAIN[2]], parent, moves_combo)
    T2 = Wpose2 @ np.linalg.inv(Q)
    py_combo = lbs_dense(v_best, T2, Wb)
    meta = {
        "names": names, "parents": [int(x) for x in parent],
        "moves_knee": [[names[i], ax, float(dg)] for i, ax, dg in moves_knee],
        "moves_combo": [[names[i], ax, float(dg)] for i, ax, dg in moves_combo],
        "extreme_indices": [int(x) for x in extreme_idx],
        "neutral_height_m": float(v_best[:, 2].max() - v_best[:, 2].min()),
    }
    (out / "e6_blender_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    np.savez_compressed(out / "e6_blender_data.npz",
                        v0=V0.astype(np.float32), v_best=v_best.astype(np.float32),
                        quads=QUADS.astype(np.int32), W=Wb.astype(np.float32),
                        Q=Q.astype(np.float32), py_knee=py_knee.astype(np.float32),
                        py_combo=py_combo.astype(np.float32))
    return py_knee, py_combo


def main():
    global QUADS, V0, Wb, L_IDX, CHAIN, SIGN_Y
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e6")
    ap.add_argument("--voxel", type=float, default=0.0025)
    ap.add_argument("--skip-blender", action="store_true")
    ap.add_argument("--skip-sock", action="store_true")
    args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    t_all = time.time()

    model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads", rig="anny", skinning_method="lbs")
    o0 = model()
    V0 = o0["vertices"][0].detach().cpu().numpy().astype(np.float64)
    QUADS = model.faces.detach().cpu().numpy().astype(np.int64)
    Q = o0["bone_poses"][0].detach().cpu().numpy().astype(np.float64)
    rest = o0["rest_bone_poses"][0].detach().cpu().numpy().astype(np.float64)
    heads = o0["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float64)
    labels, Wb = build_dense_weights(model)
    parent = np.asarray([int(x) for x in model.bone_parents])
    L_IDX = [i for i, n in enumerate(labels) if n.endswith(".L") and any(k in n.lower() for k in ("leg", "foot", "toe"))]
    wl = np.clip(Wb[:, L_IDX].sum(1), 0.0, 1.0)
    canon, chains = anchors(labels, parent, heads)
    SIGN_Y = float(canon[1, 1])
    side = float(np.sign(V0[wl > 0.5, 0].mean()))
    CHAIN = [ch for ch in chains if Q[ch[0], 0, 3] * side > 0.01][0]
    print("full body", V0.shape, QUADS.shape, "chain", [labels[i] for i in CHAIN], "sign_y", SIGN_Y, flush=True)

    # E3 leg subset mapping for apples-to-apples metrics
    keep = np.all((V0[QUADS][:, :, 2] < Z_CUT) & (V0[QUADS][:, :, 0] > le.X_KEEP), axis=1)
    lf = QUADS[keep]; used = np.unique(lf)
    remap = -np.ones(len(V0), dtype=np.int64); remap[used] = np.arange(len(used))
    lquads = remap[lf]; lv0 = V0[used]
    ltr = e3.fan_tris(lquads); ledges = e3.edge_struct(lquads)[0]
    print("leg subset", len(used), "verts", len(lquads), "quads", flush=True)

    ref = json.loads((ROOT / "docs" / "media" / "evidence" / "body-gt" / "e3_report.json").read_text())
    styled_base = LegSDF(ref["target_sdf"]["styled_params"]).clamp_()
    tgt = q.TargetSDF(styled_base, "template", Z_CUT)
    lo, hi = lv0.min(0) - 0.03, lv0.max(0) + 0.03
    tv, tf = le.sdf_to_mesh(tgt, lo, hi, args.voxel)
    bnd = e3.bounds_for(np.vstack([lv0, tv]))
    print("target mesh", len(tv), len(tf), flush=True)

    # A baseline
    vA, metaA = fit_fullbody(V0, tgt, Wb, L_IDX, lam_arap=1.1, foot_alpha=1.0)
    # B foot-low ARAP
    vB, metaB = fit_fullbody(V0, tgt, Wb, L_IDX, lam_arap=1.1, foot_alpha=0.2)
    # C semantic predeform
    vpre, prof = predeform_semantic(V0, tv, tf, Wb, L_IDX)
    vC, metaC = fit_fullbody(vpre, tgt, Wb, L_IDX, lam_arap=1.1, foot_alpha=1.0)
    vpre_leg = vpre[used]
    pre_info = {"profile": prof, "pre_flips": q.flip_regions(lv0, vpre_leg, ltr, ledges)["flipped_tris"],
                "pre_sdf_residual": e3.sdf_residual(tgt, vpre_leg, ltr, n=8000),
                "pre_max_disp_mm": round(float(np.linalg.norm(vpre - V0, axis=1).max() * 1000), 2)}
    print("predeform", pre_info["pre_flips"], pre_info["pre_sdf_residual"]["mean_mm"], flush=True)

    variants = {"A_arap11": (vA, metaA), "B_foot02": (vB, metaB), "C_predeform": (vC, metaC)}
    results = {}
    for name, (v, meta) in variants.items():
        geo, fi = fullbody_metrics(v, name, V0, used, lv0, lquads, ltr, ledges, tv, tf, bnd, tgt)
        # full self intersection (expensive ~11 s each)
        t1 = time.time()
        full_si = q.self_intersections(v, e3.fan_tris(QUADS))
        fi["self_intersection_full"] = full_si
        ext = extreme_quad_table(v, QUADS, V0, name)
        fi["extreme_quads"] = {k: ext[k] for k in ("leg_extreme_quads", "neutral_leg_extreme_quads", "new_vs_neutral_leg_extreme", "by_region", "criteria", "max_warp_deg", "max_aspect", "min_area_ratio", "min_s2")}
        ng = geo["flip_regions"]["flipped_tris"]
        print(f"{name}: flips={ng} sdf={geo['sdf_surface_residual']['mean_mm']}mm "
              f"asp95={geo['extra_quad_quality']['quad_edge_aspect_p95']} warp95={geo['extra_quad_quality']['warp_deg_p95']} "
              f"ext={ext['leg_extreme_quads']} fullSI={full_si['self_intersections']} ({time.time()-t1:.1f}s)", flush=True)
        results[name] = {"fit": meta, "geometry": geo, "fullbody": fi, "extreme_quads_full": ext}

    best = "A_arap11"
    v_best = vA
    report = {
        "scope": "E6 full-body local stylization (right/+X leg only, z<=-0.13 full weight, fade to -0.03 to neutral torso); research only",
        "model": {"vertices": int(len(V0)), "quads": int(len(QUADS)), "bones": int(len(labels))},
        "target": {"name": "template", "mesh_vertices": int(len(tv)), "mesh_tris": int(len(tf))},
        "predeform": pre_info,
        "variants": results,
        "best": best,
    }

    # Blender native
    if not args.skip_blender:
        extreme_idx = results[best]["extreme_quads_full"]["indices"]
        moves_knee = [(CHAIN[1], "x", SIGN_Y * 90.0)]
        moves_combo = [(CHAIN[0], "x", SIGN_Y * 30.0), (CHAIN[1], "x", SIGN_Y * 60.0), (CHAIN[2], "x", SIGN_Y * 20.0)]
        py_knee, py_combo = export_blender_data(out, v_best, Wb, Q, parent, labels, extreme_idx, moves_knee, moves_combo)
        blender = os.environ.get("MOTION_STUDIO_BLENDER") or shutil.which("blender") or "/home/user/blender-5.2.5-linux-x64/blender"
        log = out / "e6_blender.log"
        t1 = time.time()
        with open(log, "w", encoding="utf-8") as fh:
            proc = subprocess.run([blender, "-b", "--python", str(HERE / "e6_blender_native.py"), "--", str(out)],
                                  stdout=fh, stderr=subprocess.STDOUT, timeout=300)
        bj = json.loads((out / "e6_blender_report.json").read_text()) if (out / "e6_blender_report.json").exists() else {"error": f"blender exit {proc.returncode}"}
        bj["exit_code"] = proc.returncode
        bj["seconds"] = round(time.time() - t1, 1)
        if "eval_knee" in bj:
            bj["py_vs_blender_knee_max_mm"] = round(float(np.linalg.norm(np.array(bj["eval_knee"]) - py_knee, axis=1).max() * 1000), 4) if len(bj.get("eval_knee", [])) else None
        # don't keep raw vertex lists in report
        bj.pop("eval_knee", None); bj.pop("eval_combo", None)
        report["blender_native"] = bj
        print("blender", bj.get("exit_code"), "maxdiff", bj.get("py_vs_blender_knee_max_mm"), flush=True)

    np.save(out / "e6_best_body_v.npy", v_best)
    # sock
    if not args.skip_sock:
        t1 = time.time()
        report["sock"] = sock_suite(v_best, out, Q, parent, labels, Wb, L_IDX, CHAIN, SIGN_Y)
        report["sock"]["seconds"] = round(time.time() - t1, 1)
        print("sock done", report["sock"]["seconds"], flush=True)

    report["wall_s"] = round(time.time() - t_all, 1)
    (out / "fullbody_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # save best mesh for figures/OBJ
    trimesh.Trimesh(v_best, QUADS, process=False).export(str(out / "e6_best_body.obj"))
    print("wrote", out / "fullbody_report.json", "wall", report["wall_s"], flush=True)


if __name__ == "__main__":
    main()