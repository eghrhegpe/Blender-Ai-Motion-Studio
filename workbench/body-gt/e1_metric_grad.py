"""E1 follow-up: differentiable one-way ICP-style RMS surface distance to separate optimizer weakness from non-identifiability.

NOTE on loss (review P1-02): the loss is the RMS of distances between fixed
corresponding sample points, L = sqrt(mean_i ||p_i - q_i||^2) (mm), NOT the mean
Euclidean distance.  Nearest correspondences are refreshed every 10 Adam steps
(ICP), so it is an ICP-style one-way candidate->target RMS surface distance.
Earlier text called it "mean distance": that wording was wrong.

Powell on sampled Chamfer left T1/T3 on compensating parameter sets.  Is that the
optimizer or the loss?  Here the same metric (surface-to-surface Chamfer) is made
differentiable: 3,000 fixed area-weighted barycentric samples on the candidate
mesh are matched to the nearest point of a 40k-point target cloud; the nearest
indices are refreshed every 10 Adam steps (classic ICP).

Preconditioning (review P1-01):
  --precond none     Adam directly on theta (original behaviour; no column scaling).
  --precond colnorm  reparameterise theta = 0.5 + u / c, where c_j is the vertex-RMS
                     displacement (mm/unit) of column j at the start point, then Adam
                     on u.  A step of size LR in u moves every parameter's surface by
                     the same RMS, i.e. explicit Jacobian column normalisation.  Everything else (targets,
start, evaluation metrics) is identical to e1_param_blind.py.

Usage:
    python workbench/body-gt/e1_metric_grad.py [--out workbench/body-gt/out/e1]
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

TARGET_CLOUD = 40000
CAND_POINTS = 3000
OUTER = 40
INNER = 10
LR = 0.05


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e1")
    ap.add_argument("--precond", choices=("none", "colnorm"), default="none")
    ap.add_argument("--tag", default="")
    ap.add_argument("--lr", type=float, default=LR)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    body = e1.Body()
    tris = e1.tri_array(body.faces)
    rng = np.random.default_rng(31)

    # fixed area-weighted barycentric samples on the candidate faces (differentiable w.r.t. vertices)
    v0 = body.batch(np.full(len(e1.LABELS), e1.START))[0]
    a0, b0, c0 = v0[tris[:, 0]], v0[tris[:, 1]], v0[tris[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(b0 - a0, c0 - a0), axis=1)
    pick = rng.choice(len(tris), size=CAND_POINTS, p=areas / areas.sum())
    r1 = np.sqrt(rng.random(CAND_POINTS))
    r2 = rng.random(CAND_POINTS)
    w = np.stack([1.0 - r1, r1 * (1.0 - r2), r1 * r2], axis=1)          # (P,3)
    t_idx = tris[pick].astype(np.int64)                                  # (P,3)
    t_idx_t = torch.tensor(t_idx)
    w_t = torch.tensor(w, dtype=torch.float32)

    report = {"labels": e1.LABELS, "start": e1.START, "cand_points": CAND_POINTS,
              "target_cloud": TARGET_CLOUD, "outer": OUTER, "inner": INNER, "lr": args.lr,
              "loss": "ICP-style one-way candidate->target RMS distance (mm): sqrt(mean_i ||p_i-q_i||^2); nearest refreshed every 10 steps",
              "precond": args.precond, "targets": {}}
    t0 = time.time()
    for tname, hidden in e1.TARGETS.items():
        target_theta = np.full(len(e1.LABELS), e1.START)
        for k, v in hidden.items():
            target_theta[e1.LABELS.index(k)] = v
        target_verts = body.batch(target_theta)[0]
        scorer = e1.Scorer(body.faces, target_verts)
        cloud = e1.bm.sample_surface(target_verts, tris, TARGET_CLOUD, np.random.default_rng(5))
        cloud_tree = cKDTree(cloud)

        if args.precond == "colnorm":
            # finite-difference column norms (mm RMS per unit param) at the start point
            c = np.zeros(len(e1.LABELS))
            for j in range(len(e1.LABELS)):
                hi = np.full(len(e1.LABELS), e1.START); lo = hi.copy()
                hi[j] += 0.01; lo[j] -= 0.01
                dv = (body.batch(hi)[0] - body.batch(lo)[0]) / 0.02
                c[j] = np.sqrt((dv ** 2).sum(axis=1).mean()) * 1000.0
            c_ref = float(np.exp(np.mean(np.log(c))))          # geometric mean -> u is in ~param units
            scale = c_ref / c                                    # dtheta_j = u_j * scale_j
            c_t = torch.tensor(c, dtype=torch.float32)
            scale_t = torch.tensor(scale, dtype=torch.float32)
            report["precond_column_rms_mm_per_unit"] = {k: round(float(v), 3) for k, v in zip(e1.LABELS, c)}
            report["precond_ref_mm_per_unit"] = round(c_ref, 3)
            u = torch.zeros(len(e1.LABELS), requires_grad=True)
            opt = torch.optim.Adam([u], lr=args.lr)
            def get_theta():
                return (e1.START + u * scale_t).clamp(0.05, 0.95)
        else:
            th = torch.tensor(np.full(len(e1.LABELS), e1.START), requires_grad=True)
            opt = torch.optim.Adam([th], lr=args.lr)
            def get_theta():
                return th
        t1 = time.time()
        steps = 0
        for outer in range(OUTER):
            with torch.no_grad():
                v_np = body.batch(get_theta().detach().numpy())[0]
                pts_np = (v_np[t_idx] * w[:, :, None]).sum(axis=1)
                idx = cloud_tree.query(pts_np)[1]
            tgt = torch.tensor(cloud[idx], dtype=torch.float32)
            for _ in range(INNER):
                opt.zero_grad()
                v = body.verts_t(get_theta())
                pts = (v[t_idx_t] * w_t[:, :, None]).sum(dim=1)
                loss = ((pts - tgt) ** 2).sum(dim=1).mean().sqrt() * 1000.0
                loss.backward()
                opt.step()
                steps += 1
                with torch.no_grad():
                    if args.precond == "none":
                        th.clamp_(0.05, 0.95)
                    else:
                        u.clamp_(-(0.45 / scale_t), 0.45 / scale_t)
        theta = get_theta().detach().numpy().astype(np.float64)
        final = scorer.metrics(body.batch(theta)[0])
        err = np.abs(theta - target_theta)
        report["targets"][tname] = {
            "hidden": hidden,
            "theta": [round(float(x), 4) for x in theta],
            "param_abs_err": {k: round(float(err[i]), 4) for i, k in enumerate(e1.LABELS)},
            "param_l2_err": round(float(np.linalg.norm(theta - target_theta)), 4),
            "evals": steps, "final_metrics": final,
            "seconds": round(time.time() - t1, 1),
        }
        print(f"{tname:18s} metric_grad steps={steps:4d} {time.time()-t1:5.1f}s "
              f"iou={final['iou_mean']:.4f} ch={final['chamfer_mm']:.2f}mm vL2={final['v_l2_mm']:.2f}mm "
              f"| theta={np.round(theta, 3).tolist()} | paramL2={np.linalg.norm(theta - target_theta):.4f}",
              flush=True)
    report["wall_s"] = round(time.time() - t0, 1)
    fname = "e1_metric_grad_report.json" if not args.tag else f"e1_metric_grad_{args.tag}_report.json"
    (out / fname).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wall", report["wall_s"], "s; wrote", out / fname)


if __name__ == "__main__":
    main()