"""E3 topology transfer: SDF invents the shape, Anny's quad topology adapts to it.

Target shape: the 25-parameter analytic leg SDF, first fitted to the neutral Anny leg
(reproducing docs/BODY-SDF-EXPERIMENT.md route C), then STYLISED by editing its
anatomical parameters (narrow ankle, fuller calf, smaller foot, slimmer knee).
The stylised closed SDF (clipped at the leg cut plane) is outside what Anny's six
global phenotype parameters can express; its zero level set is extracted with
marching cubes (voxel 2.5 mm) as the reference mesh.

Two routes to match that target from the same neutral Anny leg:

  route1_phenotype   six Anny phenotype parameters (global shape space), optimised
                     with the differentiable ICP-Chamfer from workbench/body-gt/
                     e1_metric_grad.py; topology stays Anny's but expressivity is
                     limited to the 6-D phenotype span.
  route2_transfer    keep Anny leg's 1635 vertices / 1617 quads and vertex order
                     fixed; optimise vertex displacements against the analytic
                     clipped SDF (smooth-L1 distance) + ARAP regulariser
                     (local rotations refreshed every outer step).  No target
                     topology is ever used.

Checks on route2: geometric fit (analytic SDF residual, silhouette IoU, Chamfer,
section widths), quad/topology quality (boundary loops, folded/inverted quads,
edge-length and quad-area ratios), plus a rig smoke test: the original 104-bone
Anny LBS weights are applied unchanged (vertex indices are identical) with a
40-degree knee flexion, comparing neutral vs transferred mesh deformation.

Usage:
    python workbench/body-gt/e3_topology_transfer.py [--out workbench/body-gt/out/e3]
"""
import argparse
import json
import math
import sys
import time
from collections import Counter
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
from body_sdf.sdf import LegSDF  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
NEUTRAL_PHENO = {k: 0.5 for k in LABELS}
Z_CUT = le.Z_CUT
HEIGHTS = le.HEIGHTS
RES = 0.0015

# relative style edits applied to the C-fitted SDF leg parameters.  The foot is left
# untouched: the analytic SDF foot is a bare ellipsoid (no toes), and shrinking it on
# top of that only piles extra collapse onto Anny's toe topology.  Foot mismatch is
# measured anyway and localised separately in the report.
STYLE = {
    "ankle_r": 0.70,      # narrow ankle
    "calf_rx": 1.28,      # fuller calf (width)
    "calf_ry": 1.16,      # fuller calf (depth)
    "calf_rz": 1.08,
    "knee_r": 0.90,       # slimmer knee
}


class ClippedLegSDF:
    """LegSDF intersected with the half-space z <= z_cut (closed solid, flat cap)."""

    def __init__(self, base, z_cut=Z_CUT):
        self.base = base
        self.z_cut = z_cut

    def raw(self, p):
        return self.base.sdf(p)

    def sdf(self, p):
        d = self.base.sdf(p)
        return torch.maximum(d, p[:, 2] - self.z_cut)


def fan_tris(quads):
    q = np.asarray(quads, dtype=np.int64)
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]], axis=0)


def edge_struct(quads):
    cnt = Counter()
    for q in quads:
        for a, b in ((q[0], q[1]), (q[1], q[2]), (q[2], q[3]), (q[3], q[0])):
            cnt[tuple(sorted((int(a), int(b))))] += 1
    edges = np.array(sorted(cnt.keys()), dtype=np.int64)
    mult = np.array([cnt[tuple(e)] for e in edges], dtype=np.int64)
    return edges, mult


def topology_summary(quads):
    edges, mult = edge_struct(quads)
    return {
        "vertices_used": int(len(np.unique(quads))),
        "quads": int(len(quads)),
        "edges": int(len(edges)),
        "boundary_edges": int((mult == 1).sum()),
        "nonmanifold_edges": int((mult > 2).sum()),
    }


def quad_quality(v, quads, rest_v=None, rest_quads=None):
    tris = fan_tris(quads)
    p0, p1, p2 = v[tris[:, 0]], v[tris[:, 1]], v[tris[:, 2]]
    n = np.cross(p1 - p0, p2 - p0)
    area = 0.5 * np.linalg.norm(n, axis=1)
    el = np.stack([np.linalg.norm(p1 - p0, axis=1), np.linalg.norm(p2 - p1, axis=1),
                   np.linalg.norm(p0 - p2, axis=1)], axis=1)
    aspect = el.max(1) / np.maximum(el.min(1), 1e-30)
    out = {
        "tris": int(len(tris)),
        "zero_area_tris": int((area <= 1e-12).sum()),
        "tri_aspect_p50": round(float(np.median(aspect)), 3),
        "tri_aspect_p95": round(float(np.percentile(aspect, 95)), 3),
        "quad_area_m2_median": round(float(np.median(area[0::2] + area[1::2])), 8),
    }
    if rest_v is not None:
        rq = quads if rest_quads is None else rest_quads
        rt = fan_tris(rq)
        r0, r1, r2 = rest_v[rt[:, 0]], rest_v[rt[:, 1]], rest_v[rt[:, 2]]
        rarea = 0.5 * np.linalg.norm(np.cross(r1 - r0, r2 - r0), axis=1)
        qarea = area[0::2] + area[1::2]
        rqarea = rarea[0::2] + rarea[1::2]
        ar = qarea / np.maximum(rqarea, 1e-30)
        e, _ = edge_struct(quads)
        er = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        err = np.linalg.norm(rest_v[e[:, 0]] - rest_v[e[:, 1]], axis=1)
        r = er / np.maximum(err, 1e-30)
        out.update({
            "edge_len_ratio_min": round(float(r.min()), 4),
            "edge_len_ratio_p05": round(float(np.percentile(r, 5)), 4),
            "edge_len_ratio_p50": round(float(np.median(r)), 4),
            "edge_len_ratio_p95": round(float(np.percentile(r, 95)), 4),
            "edge_len_ratio_max": round(float(r.max()), 4),
            "quad_area_ratio_min": round(float(ar.min()), 4),
            "quad_area_ratio_p05": round(float(np.percentile(ar, 5)), 4),
            "quad_area_ratio_p50": round(float(np.median(ar)), 4),
            "quad_area_ratio_p95": round(float(np.percentile(ar, 95)), 4),
            "quad_area_ratio_max": round(float(ar.max()), 4),
        })
    return out


def orientation_flips(v_ref, v_new, tris, edges, region_vertex_mask=None):
    """Count triangles whose normal opposes the local ARAP rotation of its rest normal.

    Raw fan-triangulation fold counts are useless on Anny quads: 22-30 % of Anny's own
    rest quads are non-planar saddles whose fan split already has opposite sub-normals.
    Comparing each triangle's normal with R_avg * n0 (R from ARAP local rotations) is 0
    at rest and only flags genuine local inversion / folding.
    """
    src_np = np.concatenate([edges[:, 0], edges[:, 1]])
    dst_np = np.concatenate([edges[:, 1], edges[:, 0]])
    src = torch.tensor(src_np, dtype=torch.long)
    dst = torch.tensor(dst_np, dtype=torch.long)
    R = arap_rotations(torch.tensor(v_new, dtype=torch.float32),
                       torch.tensor(v_ref, dtype=torch.float32), src, dst)
    n0 = np.cross(v_ref[tris[:, 1]] - v_ref[tris[:, 0]], v_ref[tris[:, 2]] - v_ref[tris[:, 0]])
    n1 = np.cross(v_new[tris[:, 1]] - v_new[tris[:, 0]], v_new[tris[:, 2]] - v_new[tris[:, 0]])
    pred = torch.einsum("tij,tj->ti", (R[tris[:, 0]] + R[tris[:, 1]] + R[tris[:, 2]]) / 3.0,
                        torch.tensor(n0, dtype=torch.float32)).numpy()
    dots = (n1 * pred).sum(1) / (np.linalg.norm(n1, axis=1) * np.linalg.norm(pred, axis=1) + 1e-30)
    out = {
        "flipped_tris": int((dots < 0).sum()),
        "severe_flipped_tris": int((dots < -0.2).sum()),
        "normal_rotation_dot_p01": round(float(np.percentile(dots, 1)), 3),
        "normal_rotation_dot_median": round(float(np.median(dots)), 4),
    }
    if region_vertex_mask is not None:
        cent = v_ref[tris].mean(1)
        reg = region_vertex_mask(cent)
        for k, m in reg.items():
            out[f"flipped_tris_{k}"] = int(((dots < 0) & m).sum())
            out[f"tris_{k}"] = int(m.sum())
    return out


def region_breakdown(v_rest, v_new, tris, quads, edges):
    """Shaft (rest z >= -0.78) vs foot (rest z < -0.78): edge stretch and flips."""
    def reg_of(p):
        return {"shaft": p[:, 2] >= -0.78, "foot": p[:, 2] < -0.78}
    mid = (v_rest[edges[:, 0]] + v_rest[edges[:, 1]]) / 2.0
    er = np.linalg.norm(v_new[edges[:, 0]] - v_new[edges[:, 1]], axis=1) / \
        np.maximum(np.linalg.norm(v_rest[edges[:, 0]] - v_rest[edges[:, 1]], axis=1), 1e-30)
    flips = orientation_flips(v_rest, v_new, tris, edges, region_vertex_mask=reg_of)
    out = {"orientation_flips": flips}
    for k, m in reg_of(mid).items():
        out[k] = {
            "edges": int(m.sum()),
            "edge_len_ratio_p05": round(float(np.percentile(er[m], 5)), 4) if m.any() else None,
            "edge_len_ratio_p50": round(float(np.median(er[m])), 4) if m.any() else None,
            "edge_len_ratio_min": round(float(er[m].min()), 4) if m.any() else None,
            "frac_edges_shrunk_below_0.7": round(float((er[m] < 0.7).mean()), 4) if m.any() else None,
        }
    return out


def sdf_residual(styled, v, tris, n=8000, seed=11):
    pts = bm.sample_surface(v, tris, n, np.random.default_rng(seed))
    with torch.no_grad():
        d = styled.sdf(torch.from_numpy(pts.astype(np.float32))).abs().numpy() * 1000.0
    return {
        "mean_mm": round(float(d.mean()), 3),
        "p95_mm": round(float(np.percentile(d, 95)), 3),
        "max_mm": round(float(d.max()), 3),
        "frac_within_2mm": round(float((d <= 2.0).mean()), 4),
        "frac_within_5mm": round(float((d <= 5.0).mean()), 4),
    }


def bounds_for(v, pad=0.015):
    lo, hi = v.min(0) - pad, v.max(0) + pad
    front = (float(lo[0]), float(hi[0]), float(lo[2]), float(hi[2]))
    side = (float(lo[1]), float(hi[1]), float(lo[2]), float(hi[2]))
    return {"front": front, "side": side}


def silhouette_metrics(v, tris, target_v, target_f, bnd):
    out = {}
    for view in ("front", "side"):
        mg = sdfm.silhouette_mask(v, tris, view, bnd[view], RES)
        mt = sdfm.silhouette_mask(target_v, target_f, view, bnd[view], RES)
        out[f"iou_{view}"] = round(sdfm.iou(mg, mt), 4)
        pg = sdfm.section_profile(mg, bnd[view], RES, HEIGHTS)
        pt = sdfm.section_profile(mt, bnd[view], RES, HEIGHTS)
        errs = [abs(pg[z][0] - pt[z][0]) for z in pg]
        out[f"width_mae_mm_{view}"] = round(float(np.mean(errs)) * 1000.0, 2)
        if view == "front":
            out["target_widths_mm"] = {str(z): round(pt[z][0] * 1000, 1) for z in pt}
            out["candidate_widths_mm"] = {str(z): round(pg[z][0] * 1000, 1) for z in pg}
    return out


def model_verts_t(model, theta_t):
    pk = {k: theta_t[i].reshape(1) for i, k in enumerate(LABELS)}
    out = model(phenotype_kwargs=pk)
    v = out["vertices"]
    return v[0] if v.dim() == 3 else v


def icp_phenotype(model, full_tris, t_idx, w, target_cloud, starts, outer=40, inner=10, lr=0.05):
    tree = cKDTree(target_cloud)
    t_idx_t = torch.tensor(t_idx)
    w_t = torch.tensor(w, dtype=torch.float32)
    results = []
    for name, init in starts:
        th = torch.tensor(np.asarray(init, dtype=np.float64), requires_grad=True)
        opt = torch.optim.Adam([th], lr=lr)
        last = float("nan")
        t0 = time.time()
        for o in range(outer):
            with torch.no_grad():
                v_np = model_verts_t(model, th).detach().numpy()
                pts = (v_np[t_idx] * w[:, :, None]).sum(axis=1)
                idx = tree.query(pts)[1]
            tgt = torch.tensor(target_cloud[idx], dtype=torch.float32)
            for _ in range(inner):
                opt.zero_grad()
                v = model_verts_t(model, th)
                pts = (v[t_idx_t] * w_t[:, :, None]).sum(dim=1)
                loss = ((pts - tgt) ** 2).sum(dim=1).mean().sqrt() * 1000.0
                loss.backward()
                opt.step()
                with torch.no_grad():
                    th.clamp_(0.05, 0.95)
                    last = float(loss.detach())
        theta = th.detach().numpy().astype(np.float64)
        results.append({"start": name, "init_theta": [round(float(x), 4) for x in init],
                        "theta": [round(float(x), 4) for x in theta],
                        "final_icp_mm": round(last, 3),
                        "seconds": round(time.time() - t0, 1)})
        print(f"  phenotype[{name}] {results[-1]['seconds']}s theta={np.round(theta, 3).tolist()} icp={last:.2f}mm", flush=True)
    return results


def arap_rotations(v, v0, src, dst):
    """Per-vertex local rotations from rest/current directed edge pairs (torch SVD)."""
    n = v.shape[0]
    e0 = v0[src] - v0[dst]
    e = v[src] - v[dst]
    M = torch.zeros(n, 3, 3, dtype=v.dtype)
    M.index_add_(0, src, e0[:, :, None] * e[:, None, :])
    U, S, Vh = torch.linalg.svd(M)
    d = torch.sign(torch.det(U @ Vh))
    D = torch.eye(3, dtype=v.dtype).unsqueeze(0).repeat(n, 1, 1)
    D[:, 2, 2] = d
    return Vh.transpose(-1, -2) @ D @ U.transpose(-1, -2)


def transfer_anneal(styled, z_cut, v_rest, quads, outer=50, inner=20, lr=0.002, lam_arap=0.5,
                    eps_m=0.0005, log_every=10):
    v0 = torch.tensor(v_rest, dtype=torch.float32)
    edges, mult = edge_struct(quads)
    boundary = np.zeros(len(v_rest), dtype=bool)
    bmask_e = mult == 1
    boundary[edges[bmask_e].ravel()] = True
    bmask = torch.tensor(boundary)
    src_np = np.concatenate([edges[:, 0], edges[:, 1]])
    dst_np = np.concatenate([edges[:, 1], edges[:, 0]])
    src = torch.tensor(src_np, dtype=torch.long)
    dst = torch.tensor(dst_np, dtype=torch.long)
    e0_dir = v0[src] - v0[dst]

    def smooth_abs(d):
        return torch.sqrt(d * d + eps_m * eps_m) * 1000.0

    def data_energy(v):
        d = smooth_abs(styled.sdf(v))
        if boundary.any():
            vb = v[bmask]
            db = smooth_abs(styled.raw(vb)) + (vb[:, 2] - z_cut).abs() * 1000.0
            d = d.clone()
            d[bmask] = db
        return d.mean()

    disp = torch.zeros_like(v0, requires_grad=True)
    opt = torch.optim.Adam([disp], lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=outer * inner, eta_min=lr * 0.1)
    R = torch.eye(3).unsqueeze(0).repeat(len(v_rest), 1, 1)
    trace = []
    t0 = time.time()
    for o in range(outer):
        with torch.no_grad():
            R = arap_rotations(v0 + disp, v0, src, dst)
        for i in range(inner):
            opt.zero_grad()
            v = v0 + disp
            e = v[src] - v[dst]
            r = e - (R[src] @ e0_dir.unsqueeze(-1)).squeeze(-1)
            arap = torch.sqrt((r * r).sum(dim=1).mean() + 1e-16) * 1000.0
            de = data_energy(v)
            loss = de + lam_arap * arap
            loss.backward()
            opt.step()
            sched.step()
        if (o + 1) % log_every == 0 or o == 0 or o == outer - 1:
            trace.append({"outer": o + 1, "step": (o + 1) * inner,
                          "data_mm": round(float(de.detach()), 4),
                          "arap_rms_mm": round(float(arap.detach()), 4),
                          "loss": round(float(loss.detach()), 4),
                          "lr": round(float(sched.get_last_lr()[0]), 6),
                          "seconds": round(time.time() - t0, 1)})
    return (v0 + disp).detach().numpy().astype(np.float64), trace, round(time.time() - t0, 1)


def lbs(v, T, weights, ids):
    """Linear blend skinning: v (N,3), T (B,4,4), weights/ids (N,K)."""
    vh = np.concatenate([v, np.ones((len(v), 1))], axis=1).astype(np.float64)
    Tk = T[ids]  # (N,K,4,4)
    p = np.einsum("nkij,nj->nki", Tk, vh)
    return (weights[..., None] * p[..., :3]).sum(1)


def rig_smoke(model, used, v_rest_leg, v_fit, quads, v_rest_full, angle_deg=40.0):
    """Apply the unchanged Anny LBS weights with a 40-degree knee flexion.

    The exported/optimised meshes live in Anny's default reference pose Q (LBS(Q P^-1)
    applied to rest vertices reproduces them exactly); the extra pose transform is
    T_rel = W' Q^-1 with W' rotating the right lower-leg chain about the knee head.
    """
    from probe_anny_reference import anchors, descendants

    out = model()
    rest = out["rest_bone_poses"][0].numpy().astype(np.float64)
    Q = out["bone_poses"][0].numpy().astype(np.float64)
    names = list(model.bone_labels)
    parent = np.asarray(model.bone_parents)
    heads = out["rest_bone_heads"][0].numpy()
    canon, chains = anchors(names, parent, heads)
    sign = float(canon[1, 1])
    # the cut leg is the one on the +X side of Anny's default coordinates
    # (in Anny's own bone labels that chain happens to be named "*.L").
    side = float(np.sign(v_rest_leg[:, 0].mean()))
    chain = None
    for ch in chains:
        if Q[ch[0], 0, 3] * side > 0.01:
            chain = ch
    if chain is None:
        raise RuntimeError("cut leg bone chain not found")
    shin = chain[1]
    h = Q[shin, :3, 3]
    t = math.radians(sign * angle_deg)
    Rm = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(t), -math.sin(t)],
                   [0.0, math.sin(t), math.cos(t)]])
    C = np.eye(4)
    C[:3, :3] = Rm
    C[:3, 3] = h - Rm @ h
    W = Q.copy()
    idx = descendants(shin, parent)
    W[idx] = C @ Q[idx]
    T_rel = W @ np.linalg.inv(Q)

    w_all = model.vertex_bone_weights.numpy().astype(np.float64)
    ids_all = model.vertex_bone_indices.numpy().astype(np.int64)
    w_leg, ids_leg = w_all[used], ids_all[used]

    leg_tris = fan_tris(quads)
    edges = edge_struct(quads)[0]

    def measure(mesh, label):
        posed = lbs(mesh, T_rel, w_leg, ids_leg)
        q = quad_quality(posed, quads, rest_v=mesh)
        q["label"] = label
        q["orientation"] = orientation_flips(mesh, posed, leg_tris, edges)
        q["moved_vertex_mean_mm"] = round(float(np.linalg.norm(posed - mesh, axis=1).mean() * 1000), 3)
        q["moved_vertex_max_mm"] = round(float(np.linalg.norm(posed - mesh, axis=1).max() * 1000), 3)
        return posed, q

    _, q_neutral = measure(v_rest_leg, "neutral_leg")
    posed_fit, q_fit = measure(v_fit, "transferred_leg")

    # sanity: the same T_rel applied to the full neutral rest mesh reproduces the
    # default reference pose when angle=0 (identity transform check only)
    ident = np.eye(4)
    v_check = lbs(v_rest_full[:50], np.repeat(ident[None], len(rest), 0), w_all[:50], ids_all[:50])
    q_fit["identity_transform_max_err_mm"] = round(float(np.abs(v_check - v_rest_full[:50]).max() * 1000), 6)
    return {"angle_deg": angle_deg, "meshed_chain": [names[i] for i in chain],
            "mesh_side": "+X" if side > 0 else "-X",
            "neutral_leg": q_neutral, "transferred_leg": q_fit}


def make_panel(target_v, target_f, cands, bnd, out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = len(cands) + 1
    fig, axes = plt.subplots(rows, 3, figsize=(13, 3.9 * rows), squeeze=False,
                             gridspec_kw={"width_ratios": [1, 1, 1.6]})
    views = ("front", "side")
    tmasks = {vw: sdfm.silhouette_mask(target_v, target_f, vw, bnd[vw], RES) for vw in views}
    axes[0][0].imshow(tmasks["front"], cmap="gray_r", origin="upper")
    axes[0][0].set_title("SDF target: front", fontsize=9)
    axes[0][1].imshow(tmasks["side"], cmap="gray_r", origin="upper")
    axes[0][1].set_title("SDF target: side", fontsize=9)
    axes[0][2].axis("off")
    axes[0][2].text(0.0, 0.5,
                    "target = stylised SDF zero level set\n"
                    "(clipped at z = -0.05 m, marching cubes 2.5 mm)\n\n"
                    "overlays below:\n"
                    "  blue   = target only\n"
                    "  red    = candidate only\n"
                    "  grey   = overlap",
                    fontsize=9, va="center")
    for r, (name, v, tris, note) in enumerate(cands, start=1):
        for c, vw in enumerate(views):
            gm = tmasks[vw]
            pm = sdfm.silhouette_mask(v, tris, vw, bnd[vw], RES)
            rgb = np.ones(gm.shape + (3,), dtype=np.float32)
            rgb[gm & ~pm] = (0.15, 0.35, 0.95)
            rgb[pm & ~gm] = (0.92, 0.25, 0.2)
            rgb[gm & pm] = (0.55, 0.55, 0.55)
            axes[r][c].imshow(rgb, origin="upper")
            axes[r][c].set_title(f"{name}: {vw}", fontsize=9)
        axes[r][2].text(0.0, 0.5, note, fontsize=9, va="center")
        axes[r][2].axis("off")
        for c in range(2):
            axes[r][c].set_xticks([])
            axes[r][c].set_yticks([])
    for c in range(2):
        axes[0][c].set_xticks([])
        axes[0][c].set_yticks([])
    fig.tight_layout()
    fig.savefig(out_png, dpi=110)
    plt.close(fig)


def make_wireframe(rest_v, fit_v, quads, bnd, out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    edges, _ = edge_struct(quads)
    fig, axes = plt.subplots(1, 2, figsize=(10, 6.5))
    for ax, (a, b, title) in zip(axes, [(0, 2, "front (x,z)"), (1, 2, "side (y,z)")]):
        for i, j in edges:
            ax.plot([rest_v[i, a], rest_v[j, a]], [rest_v[i, b], rest_v[j, b]],
                    color=(0.80, 0.80, 0.80), lw=0.5, zorder=1)
        for i, j in edges:
            ax.plot([fit_v[i, a], fit_v[j, a]], [fit_v[i, b], fit_v[j, b]],
                    color=(0.10, 0.35, 0.85), lw=0.5, zorder=2)
        ax.set_aspect("equal")
        ax.set_title(title, fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle("Anny quad wireframe: grey = rest, blue = transferred (same 1617 quads)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(out_png, dpi=130)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e3")
    ap.add_argument("--voxel", type=float, default=0.0025)
    ap.add_argument("--fit-iters", type=int, default=400)
    ap.add_argument("--outer", type=int, default=50)
    ap.add_argument("--inner", type=int, default=20)
    ap.add_argument("--lr", type=float, default=0.002)
    ap.add_argument("--lam-arap", type=float, default=1.0)
    ap.add_argument("--pheno-starts", type=int, default=3)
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
    leg_tris_global = fan_tris(lf_global)
    v_rest = v_full[used]
    leg_tris = fan_tris(leg_quads)
    topo_before = topology_summary(leg_quads)
    print("Anny leg:", topo_before, flush=True)

    # ---- target SDF: C-fit to neutral leg, then stylise ----
    t0 = time.time()
    _, fit_vals = le.fit_to_reference(v_rest, leg_tris, iters=args.fit_iters, log=lambda *a: None)
    fitted = LegSDF(fit_vals).clamp_()
    fit_params = {k: round(float(fitted.v[k]), 5) for k in fitted.v}
    styled_vals = dict(fit_params)
    for k, mul in STYLE.items():
        styled_vals[k] *= mul
    styled_base = LegSDF(styled_vals).clamp_()
    styled_params = {k: round(float(styled_base.v[k]), 5) for k in styled_base.v}
    styled = ClippedLegSDF(styled_base, Z_CUT)
    lo, hi = v_rest.min(0) - 0.03, v_rest.max(0) + 0.03
    target_v, target_f = le.sdf_to_mesh(styled, lo, hi, args.voxel)
    t_target = time.time() - t0
    print(f"SDF target: fit+style+mesh in {t_target:.1f}s; target mesh {len(target_v)} verts / {len(target_f)} tris", flush=True)

    bnd = bounds_for(np.vstack([v_rest, target_v]))
    tmasks_res = {"bounds": bnd, "res": RES}

    def eval_leg(v_leg, tris_local, label):
        geo = {
            "silhouette": silhouette_metrics(v_leg, tris_local, target_v, target_f, bnd),
            "chamfer": {k: round(float(x), 3) for k, x in
                        sdfm.chamfer(v_leg, tris_local, target_v, target_f, n=30000, seed=0).items()},
            "sdf_surface_residual": sdf_residual(styled, v_leg, tris_local, n=8000),
            "quad_quality": quad_quality(v_leg, leg_quads, rest_v=v_rest),
            "regional": region_breakdown(v_rest, v_leg, tris_local, leg_quads,
                                         edge_struct(leg_quads)[0]),
            "topology": topology_summary(leg_quads),
        }
        return geo

    # ---- route 1: 6 phenotype parameters, ICP-Chamfer ----
    rng = np.random.default_rng(31)
    a0, b0, c0 = v_full[leg_tris_global[:, 0]], v_full[leg_tris_global[:, 1]], v_full[leg_tris_global[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(b0 - a0, c0 - a0), axis=1)
    n_s = 3000
    pick = rng.choice(len(leg_tris_global), size=n_s, p=areas / areas.sum())
    r1 = np.sqrt(rng.random(n_s))
    r2 = rng.random(n_s)
    w_bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], axis=1)
    t_idx = leg_tris_global[pick]
    cloud = bm.sample_surface(target_v, target_f, 40000, np.random.default_rng(5))
    starts = [("neutral", np.full(len(LABELS), 0.5))]
    for i in range(max(0, args.pheno_starts - 1)):
        starts.append((f"random_{i}", np.random.default_rng(300 + i).uniform(0.1, 0.9, len(LABELS))))
    print("route1: phenotype-space ICP fit ...", flush=True)
    pheno_runs = icp_phenotype(model, leg_tris_global, t_idx, w_bary, cloud, starts)
    for run in pheno_runs:
        th_t = torch.tensor(run["theta"], dtype=torch.float32)
        with torch.no_grad():
            vf = model_verts_t(model, th_t).detach().numpy().astype(np.float64)
        run["geometry"] = eval_leg(vf[used], leg_tris, "phenotype")
    best_pheno = min(pheno_runs, key=lambda r: r["final_icp_mm"])
    print(f"route1 best: {best_pheno['start']} theta={best_pheno['theta']} "
          f"IoU front/side={best_pheno['geometry']['silhouette']['iou_front']}/"
          f"{best_pheno['geometry']['silhouette']['iou_side']} "
          f"sdf_res={best_pheno['geometry']['sdf_surface_residual']['mean_mm']}mm", flush=True)

    # ---- route 2: topology transfer onto the clipped SDF ----
    print(f"route2: topology transfer outer={args.outer} inner={args.inner} lr={args.lr} lam={args.lam_arap}", flush=True)
    v_fit, trace, t_transfer = transfer_anneal(
        styled, Z_CUT, v_rest, leg_quads, outer=args.outer, inner=args.inner,
        lr=args.lr, lam_arap=args.lam_arap)
    geo_fit = eval_leg(v_fit, leg_tris, "transfer")
    print(f"route2 done {t_transfer}s: sdf_res={geo_fit['sdf_surface_residual']['mean_mm']}mm "
          f"IoU {geo_fit['silhouette']['iou_front']}/{geo_fit['silhouette']['iou_side']} "
          f"chamfer={geo_fit['chamfer']['chamfer_mean_mm']}mm "
          f"flips={geo_fit['regional']['orientation_flips']['flipped_tris']} "
          f"edge_ratio p50/p95={geo_fit['quad_quality']['edge_len_ratio_p50']}/{geo_fit['quad_quality']['edge_len_ratio_p95']}",
          flush=True)

    # ---- rig smoke ----
    rig_model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads",
                          rig="anny", skinning_method="lbs")
    with torch.no_grad():
        v_rig = rig_model()["vertices"][0].detach().cpu().numpy()
    assert float(np.abs(v_rig - v_full).max()) < 1e-5, "rig model vertices differ from geometry model"
    rig = rig_smoke(rig_model, used, v_rest, v_fit, leg_quads, v_full, angle_deg=40.0)
    print("rig smoke:", json.dumps(rig, ensure_ascii=False), flush=True)

    report = {
        "scope": "research experiment on Anny right leg (z<-0.05, x>0.01); no engine/course integration",
        "source_leg": topo_before,
        "source_vertices": int(len(v_rest)),
        "target_sdf": {
            "sdf_fit_iters": args.fit_iters,
            "fitted_params": fit_params,
            "style_multipliers": STYLE,
            "styled_params": styled_params,
            "clip_z_m": Z_CUT,
            "voxel_m": args.voxel,
            "mesh_vertices": int(len(target_v)),
            "mesh_tris": int(len(target_f)),
            "seconds": round(t_target, 1),
        },
        "bounds": tmasks_res,
        "route1_phenotype": {"starts": pheno_runs, "best": best_pheno["start"]},
        "route2_transfer": {
            "outer": args.outer, "inner": args.inner, "lr": args.lr,
            "lambda_arap": args.lam_arap, "seconds": t_transfer,
            "trace": trace, "geometry": geo_fit,
        },
        "rig_smoke": rig,
        "wall_s": round(time.time() - t_all, 1),
    }
    (out / "e3_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    # save meshes and figures
    import trimesh
    trimesh.Trimesh(target_v, target_f, process=False).export(str(out / "e3_target_sdf.obj"))
    trimesh.Trimesh(v_fit, leg_tris, process=False).export(str(out / "e3_transfer_leg.obj"))
    bestv = model_verts_t(model, torch.tensor(best_pheno["theta"], dtype=torch.float32))[used].detach().numpy()
    trimesh.Trimesh(bestv.astype(np.float64), leg_tris, process=False).export(str(out / "e3_phenotype_leg.obj"))
    make_panel(target_v, target_f,
               [("phenotype (6 params)", bestv.astype(np.float64), leg_tris,
                 f"IoU f/s={best_pheno['geometry']['silhouette']['iou_front']}/{best_pheno['geometry']['silhouette']['iou_side']}\nSDF res={best_pheno['geometry']['sdf_surface_residual']['mean_mm']} mm"),
                ("topology transfer", v_fit, leg_tris,
                 f"IoU f/s={geo_fit['silhouette']['iou_front']}/{geo_fit['silhouette']['iou_side']}\nSDF res={geo_fit['sdf_surface_residual']['mean_mm']} mm")],
               bnd, out / "e3_compare.png")
    make_wireframe(v_rest, v_fit, leg_quads, bnd, out / "e3_wireframe.png")
    print("wrote", out / "e3_report.json")


if __name__ == "__main__":
    main()