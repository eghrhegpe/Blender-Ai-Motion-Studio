"""Voxel/SDF single-leg experiment: reference-relative comparison of two routes.

  B  one-shot analytic SDF leg (parameters written from anatomy, no reference fit)
  C  the same SDF after gradient-based fitting of its 25 parameters to reference probes

Reference mesh: Anny neutral body (anny-quads topology), right leg cut at z = Z_CUT.
Outputs land in --out: leg_gt.obj, leg_B.obj, leg_C.obj, metrics.json, compare.png

Usage:
  python tools/body_sdf/leg_experiment.py --anny <anny_neutral_quads.ply> --out <dir>
  python tools/body_sdf/leg_experiment.py --gt <leg_gt.obj> --out <dir>   # reuse a cut leg
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import torch
import trimesh
from skimage import measure

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from body_sdf import metrics  # noqa: E402
from body_sdf.sdf import LegSDF, PARAM_NAMES, PRIOR, RADIUS_RANGE  # noqa: E402

Z_CUT = -0.05      # metres in Anny coordinates; right leg kept below this plane, x > 0.01
X_KEEP = 0.01
VOXEL = 0.0025     # 2.5 mm marching-cubes grid
HEIGHTS = [-0.10, -0.20, -0.30, -0.40, -0.45, -0.50, -0.60, -0.70, -0.78, -0.83]


def cut_right_leg(anny_ply):
    m = trimesh.load(str(anny_ply), process=False, force="mesh")
    v, f = np.asarray(m.vertices), np.asarray(m.faces)
    keep = np.all((v[f][:, :, 2] < Z_CUT) & (v[f][:, :, 0] > X_KEEP), axis=1)
    lf = f[keep]
    used = np.unique(lf)
    remap = -np.ones(len(v), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return v[used], remap[lf]


def grid_bounds(v, pad=0.03):
    return v.min(0) - pad, v.max(0) + pad


def sdf_to_mesh(model, lo, hi, voxel):
    xs = np.arange(lo[0], hi[0] + voxel, voxel)
    ys = np.arange(lo[1], hi[1] + voxel, voxel)
    zs = np.arange(lo[2], hi[2] + voxel, voxel)
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    pts = torch.from_numpy(np.stack([gx.ravel(), gy.ravel(), gz.ravel()], 1).astype(np.float32))
    vals = np.empty(len(pts), dtype=np.float32)
    with torch.no_grad():
        for s in range(0, len(pts), 200_000):
            vals[s:s + 200_000] = model.sdf(pts[s:s + 200_000]).numpy()
    vol = vals.reshape(len(xs), len(ys), len(zs))
    verts, faces, _, _ = measure.marching_cubes(vol, level=0.0, spacing=(voxel, voxel, voxel))
    verts = verts + lo[None, :]
    return verts.astype(np.float64), faces.astype(np.int64)


def fit_to_reference(gt_v, gt_f, iters=400, lr=0.006, n_probe=4096, eps=0.003, seed=0, log=print):
    """Route C: fit the 25 SDF scalars so SDF(probe) matches surface / inside / outside."""
    np.random.seed(seed)
    m = trimesh.Trimesh(gt_v, gt_f, process=False)
    pts, fidx = trimesh.sample.sample_surface(m, n_probe)
    nrm = m.face_normals[fidx]
    out_pts = torch.from_numpy((pts + eps * nrm).astype(np.float32))
    in_pts = torch.from_numpy((pts - eps * nrm).astype(np.float32))
    surf = torch.from_numpy(pts.astype(np.float32))
    margin = eps * 0.6
    rad_idx = [i for i, k in enumerate(PARAM_NAMES) if k.endswith("_r")]

    vec = torch.tensor([PRIOR[k] for k in PARAM_NAMES], dtype=torch.float32, requires_grad=True)
    opt = torch.optim.Adam([vec], lr=lr)

    def loss_of(v):
        model = LegSDF({k: v[i] for i, k in enumerate(PARAM_NAMES)})
        # softplus-smoothed hinge: hard relu makes Adam chatter across the kink (loss frozen)
        sp = lambda x: torch.nn.functional.softplus(x * 200.0) / 200.0
        return (model.sdf(surf).abs().mean()
                + sp(margin - model.sdf(out_pts)).mean()
                + sp(model.sdf(in_pts) + margin).mean())

    with torch.no_grad():
        log(f"  C step 0   loss={loss_of(vec):.5f}")
    t0 = time.time()
    for it in range(1, iters + 1):
        opt.zero_grad()
        loss = loss_of(vec)
        loss.backward()
        opt.step()
        with torch.no_grad():
            for i in rad_idx:
                vec[i].clamp_(RADIUS_RANGE[0], RADIUS_RANGE[1])
        if it % 100 == 0 or it == iters:
            log(f"  C step {it:<4d} loss={loss.item():.5f}  ({time.time() - t0:.1f}s)")
    fitted = {k: float(vec[i]) for i, k in enumerate(PARAM_NAMES)}
    return LegSDF(fitted), fitted


def panel(v_gt, f_gt, meshes, bounds, res, out_png):
    """GT / generated masks + red-blue overlay per view, one row per route."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    views = ("front", "side")
    lo = v_gt.min(0) - 0.03
    hi = v_gt.max(0) + 0.03
    vb = {"front": (float(lo[0]), float(hi[0]), float(lo[2]), float(hi[2])),
          "side": (float(lo[1]), float(hi[1]), float(lo[2]), float(hi[2]))}
    gt_masks = {vw: metrics.silhouette_mask(v_gt, f_gt, vw, vb[vw], res) for vw in views}
    n = len(meshes)
    fig, axes = plt.subplots(n, len(views) * 2, figsize=(4 * len(views), 4.2 * n), squeeze=False)
    for r, (name, (v, f)) in enumerate(meshes):
        for c, vw in enumerate(views):
            gm = gt_masks[vw]
            pm = metrics.silhouette_mask(v, f, vw, vb[vw], res)
            rgb = np.ones(gm.shape + (3,), dtype=np.float32)
            rgb[gm & ~pm] = (0.15, 0.35, 0.95)   # GT only = blue
            rgb[pm & ~gm] = (0.92, 0.25, 0.2)    # generated only = red
            rgb[gm & pm] = (0.55, 0.55, 0.55)    # overlap = grey
            axes[r][c * 2].imshow(gm, cmap="gray_r", origin="upper")
            axes[r][c * 2].set_title(f"{name} {vw} mask")
            axes[r][c * 2 + 1].imshow(rgb, origin="upper")
            axes[r][c * 2 + 1].set_title(f"{name} {vw}: blue=GT only, red=gen only")
            for ax in (axes[r][c * 2], axes[r][c * 2 + 1]):
                ax.set_xticks([])
                ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out_png, dpi=110)
    plt.close(fig)


def run(anny=None, gt=None, out=".", voxel=VOXEL, iters=400):
    os.makedirs(out, exist_ok=True)
    log = lambda *a: print(*a, flush=True)
    if gt:
        v_gt, f_gt = metrics.load_mesh(gt)
    else:
        v_gt, f_gt = cut_right_leg(anny)
    log(f"GT leg: {len(v_gt)} verts, {len(f_gt)} tris, bbox {v_gt.min(0).round(3)} .. {v_gt.max(0).round(3)}")
    trimesh.Trimesh(v_gt, f_gt, process=False).export(os.path.join(out, "leg_gt.obj"))

    lo, hi = grid_bounds(v_gt)
    bounds = (float(lo[0]), float(hi[0]), float(lo[2]), float(hi[2]))
    res = 0.0015

    t0 = time.time()
    prior = LegSDF().clamp_()
    v_b, f_b = sdf_to_mesh(prior, lo, hi, voxel)
    t_b = time.time() - t0
    trimesh.Trimesh(v_b, f_b, process=False).export(os.path.join(out, "leg_B.obj"))
    log(f"B: {len(f_b)} tris in {t_b:.1f}s")

    t0 = time.time()
    fitted, fit_vals = fit_to_reference(v_gt, f_gt, iters=iters, log=log)
    fitted.clamp_()
    v_c, f_c = sdf_to_mesh(fitted, lo, hi, voxel)
    t_c = time.time() - t0
    trimesh.Trimesh(v_c, f_c, process=False).export(os.path.join(out, "leg_C.obj"))
    log(f"C: {len(f_c)} tris in {t_c:.1f}s")

    def compare_route(v, f):
        out_d = {}
        for view in ("front", "side"):
            b = bounds if view == "front" else (float(lo[1]), float(hi[1]), float(lo[2]), float(hi[2]))
            mg = metrics.silhouette_mask(v, f, view, b, res)
            mr = metrics.silhouette_mask(v_gt, f_gt, view, b, res)
            out_d[f"iou_{view}"] = round(metrics.iou(mg, mr), 4)
            pg = metrics.section_profile(mg, b, res, HEIGHTS)
            pr = metrics.section_profile(mr, b, res, HEIGHTS)
            out_d[f"width_mae_mm_{view}"] = round(float(np.mean([abs(pg[z][0] - pr[z][0]) for z in pg])) * 1000, 2)
            if view == "front":
                out_d["gt_widths_mm"] = {str(z): round(pr[z][0] * 1000, 1) for z in pr}
                out_d["gen_widths_mm"] = {str(z): round(pg[z][0] * 1000, 1) for z in pg}
        out_d.update({k: round(x, 3) for k, x in metrics.chamfer(v, f, v_gt, f_gt).items()})
        out_d["tris"] = int(len(f))
        return out_d

    result = {
        "voxel_m": voxel, "iters": iters,
        "prior_params": {k: round(PRIOR[k], 4) for k in PARAM_NAMES},
        "fitted_params": {k: round(fit_vals[k], 4) for k in PARAM_NAMES},
        "B": compare_route(v_b, f_b), "C": compare_route(v_c, f_c),
        "seconds": {"B": round(t_b, 2), "C_fit_and_mesh": round(t_c, 2)},
    }
    with open(os.path.join(out, "metrics.json"), "w", encoding="utf-8") as fp:
        json.dump(result, fp, ensure_ascii=False, indent=2)
    panel(v_gt, f_gt, [("B", (v_b, f_b)), ("C", (v_c, f_c))], bounds, res, os.path.join(out, "compare.png"))
    log(json.dumps({k: result[k] for k in ("B", "C", "seconds")}, ensure_ascii=False, indent=1))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--anny")
    ap.add_argument("--gt")
    ap.add_argument("--out", default=".")
    ap.add_argument("--voxel", type=float, default=VOXEL)
    ap.add_argument("--iters", type=int, default=400)
    a = ap.parse_args()
    run(anny=a.anny, gt=a.gt, out=a.out, voxel=a.voxel, iters=a.iters)