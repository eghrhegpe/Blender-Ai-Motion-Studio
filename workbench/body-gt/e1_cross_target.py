"""E1 cross-target experiment: previous session's failed 4-param hidden target,
re-tested with the differentiable ICP-Chamfer optimizer from e1_metric_grad.py,
from neutral AND random initialisations.

Hidden target (verbatim from e1_param_recovery.py):
    height 0.68, weight 0.64, muscle 0.62, proportions 0.66  (gender/age stay 0.5 but free)

Routes per start point:
  vertex_mse_m2_exact  control reproducing e1_param_recovery.py absolute route verbatim
                       (same-topology per-vertex MSE in m^2, Adam on sigmoid logits,
                       lr 0.05, 120 steps, final iterate -- returns the prior compensation)
  rms_mm_adam          same per-vertex MSE but written as RMS in mm (sqrt(mse)*1000,
                       best iterate tracked); isolates loss scaling alone
  icp_chamfer          differentiable one-way Chamfer, 3k fixed barycentric candidate
                       samples -> 40k target cloud, nearest refreshed every 10 Adam steps
                       (identical machinery to e1_metric_grad.py; best iterate tracked)

Starts: neutral 0.5 plus 6 uniform-random points in [0.05, 0.95].

Usage:
    python workbench/body-gt/e1_cross_target.py [--out workbench/body-gt/out/e1] [--random-runs 6]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e1_param_blind as e1  # noqa: E402
import e1_param_recovery as e1r  # noqa: E402

LABELS = e1.LABELS
TARGET_CLOUD = 40000
CAND_POINTS = 3000
OUTER = 40
INNER = 10
ICP_LR = 0.05
MSE_ITERS = 120
MSE_LR = 0.05


def icp_chamfer(body, v0, t_idx, w, target_verts, theta_init, steps_lr=ICP_LR, outer=OUTER):
    """Differentiable one-way Chamfer (ICP): candidate bary samples -> target cloud."""
    tris = e1.tri_array(body.faces)
    cloud = e1.bm.sample_surface(target_verts, tris, TARGET_CLOUD, np.random.default_rng(5))
    tree = cKDTree(cloud)
    t_idx_t = torch.tensor(t_idx)
    w_t = torch.tensor(w, dtype=torch.float32)
    th = torch.tensor(np.asarray(theta_init, dtype=np.float64), requires_grad=True)
    opt = torch.optim.Adam([th], lr=steps_lr)
    trace = []
    for o in range(outer):
        with torch.no_grad():
            v_np = body.batch(th.detach().numpy())[0]
            pts_np = (v_np[t_idx] * w[:, :, None]).sum(axis=1)
            idx = tree.query(pts_np)[1]
        tgt = torch.tensor(cloud[idx], dtype=torch.float32)
        for _ in range(INNER):
            opt.zero_grad()
            v = body.verts_t(th)
            pts = (v[t_idx_t] * w_t[:, :, None]).sum(dim=1)
            loss = ((pts - tgt) ** 2).sum(dim=1).mean().sqrt() * 1000.0
            loss.backward()
            opt.step()
            with torch.no_grad():
                th.clamp_(0.05, 0.95)
        if (o + 1) % 10 == 0:
            trace.append({"step": (o + 1) * INNER,
                          "theta": [round(float(x), 4) for x in th.detach().numpy()]})
    return th.detach().numpy().astype(np.float64), trace


def vertex_mse_m2_exact(body, target_verts, theta_init):
    """Verbatim e1_param_recovery.py absolute route: per-vertex MSE in m^2, logits Adam.

    Returns the FINAL iterate (not the best), as the prior session did.  Initialises the
    logits from theta_init so random starts are honoured (neutral 0.5 -> z=0, identical).
    """
    tgt = torch.tensor(target_verts, dtype=torch.float32)
    p0 = np.clip(np.asarray(theta_init, dtype=np.float64), 0.02, 0.98)
    z = torch.tensor(np.log(p0 / (1.0 - p0)), dtype=torch.float32, requires_grad=True)
    opt = torch.optim.Adam([z], lr=MSE_LR)
    for _ in range(MSE_ITERS):
        opt.zero_grad()
        p = torch.sigmoid(z)
        loss = ((body.verts_t(p) - tgt) ** 2).mean()
        loss.backward()
        opt.step()
    with torch.no_grad():
        p = torch.sigmoid(z)
        final_loss = float(((body.verts_t(p) - tgt) ** 2).mean().sqrt() * 1000.0)
    return p.detach().numpy().astype(np.float64), final_loss


def rms_mm_adam(body, target_verts, theta_init):
    """Per-vertex MSE written as RMS in mm (loss scaling only differs from m2_exact)."""
    tgt = torch.tensor(target_verts, dtype=torch.float32)
    p0 = np.clip(np.asarray(theta_init, dtype=np.float64), 0.02, 0.98)
    z = torch.tensor(np.log(p0 / (1.0 - p0)), dtype=torch.float32, requires_grad=True)
    opt = torch.optim.Adam([z], lr=MSE_LR)
    best = (float("inf"), torch.sigmoid(z).detach().numpy().copy())
    for _ in range(MSE_ITERS):
        opt.zero_grad()
        p = torch.sigmoid(z)
        loss = ((body.verts_t(p) - tgt) ** 2).sum(dim=1).mean().sqrt() * 1000.0
        loss.backward()
        cur = float(loss.detach())
        if cur < best[0]:
            best = (cur, p.detach().numpy().copy())
        opt.step()
    return best[1].astype(np.float64), best[0]


def region_errors(v, target_v):
    t = target_v
    e = np.linalg.norm(v - t, axis=1) * 1000.0
    z, x = t[:, 2], np.abs(t[:, 0])
    regions = {
        "head(z>0.58)": z > 0.58,
        "torso(0.05<z<0.58)": (z > 0.05) & (z <= 0.58),
        "arms(|x|>0.26)": x > 0.26,
        "legs(z<-0.05)": z < -0.05,
        "hands(|x|>0.46)": x > 0.46,
        "feet(z<-0.78)": z < -0.78,
    }
    return {k: round(float(e[m].mean()), 3) for k, m in regions.items() if m.any()}


def summarize(theta, target_theta, scorer, body, target_v):
    err = np.abs(theta - target_theta)
    final = scorer.metrics(body.batch(theta)[0])
    return {
        "theta": [round(float(x), 4) for x in theta],
        "param_abs_err": {k: round(float(err[i]), 4) for i, k in enumerate(LABELS)},
        "param_l2_err": round(float(np.linalg.norm(theta - target_theta)), 4),
        "param_mean_abs_err": round(float(err.mean()), 4),
        "final_metrics": final,
        "region_mean_vertex_err_mm": region_errors(body.batch(theta)[0], target_v),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e1")
    ap.add_argument("--random-runs", type=int, default=6)
    ap.add_argument("--outer", type=int, default=OUTER)
    ap.add_argument("--routes", default="vertex_mse_m2_exact,rms_mm_adam,icp_chamfer")
    args = ap.parse_args()
    routes = [r.strip() for r in args.routes.split(",") if r.strip()]
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    body = e1.Body()
    tris = e1.tri_array(body.faces)

    # neutral geometry for fixed barycentric sample positions
    v0 = body.batch(np.full(len(LABELS), e1.START))[0]
    rng = np.random.default_rng(31)
    a0, b0, c0 = v0[tris[:, 0]], v0[tris[:, 1]], v0[tris[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(b0 - a0, c0 - a0), axis=1)
    pick = rng.choice(len(tris), size=CAND_POINTS, p=areas / areas.sum())
    r1 = np.sqrt(rng.random(CAND_POINTS))
    r2 = rng.random(CAND_POINTS)
    w = np.stack([1.0 - r1, r1 * (1.0 - r2), r1 * r2], axis=1)
    t_idx = tris[pick].astype(np.int64)

    hidden = dict(e1r.HIDDEN)
    target_theta = np.full(len(LABELS), e1.START)
    for k, v in hidden.items():
        target_theta[LABELS.index(k)] = v
    target_v = body.batch(target_theta)[0]
    scorer = e1.Scorer(body.faces, target_v)
    starts = [("neutral", np.full(len(LABELS), e1.START))]
    for i in range(args.random_runs):
        rr = np.random.default_rng(100 + i)
        starts.append((f"random_{i}", rr.uniform(0.05, 0.95, len(LABELS))))

    report = {
        "source_target": "e1_param_recovery.py HIDDEN (verbatim)",
        "hidden": hidden,
        "labels": LABELS,
        "target_theta": target_theta.tolist(),
        "target_height_m": round(float(target_v[:, 2].max() - target_v[:, 2].min()), 4),
        "cand_points": CAND_POINTS, "target_cloud": TARGET_CLOUD,
        "outer": args.outer, "inner": INNER, "icp_lr": ICP_LR,
        "routes": routes,
        "mse_iters": MSE_ITERS, "mse_lr": MSE_LR,
        "starts": {},
    }
    t0 = time.time()
    for sname, s_theta in starts:
        entry = {"init_theta": [round(float(x), 4) for x in s_theta], "routes": {}}
        for route in routes:
            t1 = time.time()
            if route == "vertex_mse_m2_exact":
                theta, final_rms = vertex_mse_m2_exact(body, target_v, s_theta)
                secs = time.time() - t1
                extra = {"final_rms_mm": round(float(final_rms), 4)}
            elif route == "rms_mm_adam":
                theta, loss = rms_mm_adam(body, target_v, s_theta)
                secs = time.time() - t1
                extra = {"best_rms_mm": round(float(loss), 4)}
            else:
                theta, trace = icp_chamfer(body, v0, t_idx, w, target_v, s_theta, outer=args.outer)
                secs = time.time() - t1
                extra = {"trace": trace}
            row = summarize(theta, target_theta, scorer, body, target_v)
            row.update(extra)
            row["seconds"] = round(secs, 1)
            entry["routes"][route] = row
            print(f"{sname:9s} {route:18s} {secs:5.1f}s L2={row['param_l2_err']:.4f} "
                  f"meanAbs={row['param_mean_abs_err']:.4f} iou={row['final_metrics']['iou_mean']:.4f} "
                  f"ch={row['final_metrics']['chamfer_mm']:.2f}mm vL2={row['final_metrics']['v_l2_mm']:.2f}mm "
                  f"theta={np.round(theta, 3).tolist()}", flush=True)
        report["starts"][sname] = entry
    report["wall_s"] = round(time.time() - t0, 1)
    (out / "e1_cross_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                              encoding="utf-8")
    print("wall", report["wall_s"], "s; wrote", out / "e1_cross_report.json")


if __name__ == "__main__":
    main()