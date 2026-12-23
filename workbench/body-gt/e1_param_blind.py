"""E1 parameter blind test: hide Anny phenotype parameters, recover them from geometry only.

Same pose, raw Anny coordinates, no bbox alignment. Two losses on the same 6
phenotype parameters (gender, age, muscle, weight, height, proportions):

    metric  symmetric Chamfer (mm) between dense surface samples (60k/side, 3k
            queried per direction, cKDTree).  Self-comparison floor ~2.5 mm,
            reported as ``chamfer_floor_mm``.  Each candidate uses a fresh fixed
            sampling stream so the objective is deterministic.  Optimised by
            Powell (derivative-free).
    oracle  mean per-vertex L2 distance (mm); only possible because the target
            is an Anny body with the same topology.  Optimised by Adam through
            autograd.  NOTE (review P1-05): oracle failure does NOT prove the
            mapping is non-identifiable.  Vertex correspondence gives richer
            observations, not a guarantee that a non-convex optimiser finds the
            global optimum; a failed oracle only means this optimiser setup
            failed to recover the parameters.

Silhouette IoU (front/left/top, res 128) and per-vertex L2 are reported at the
final point for every method, but only the stated loss drives the optimizer.

Usage:
    python workbench/body-gt/e1_param_blind.py [--out workbench/body-gt/out/e1]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import anny
from scipy.optimize import minimize
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import body_metrics as bm  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]

TARGETS = {
    "T1_height": {"height": 0.62},
    "T2_weight_muscle": {"weight": 0.68, "muscle": 0.66},
    "T3_mixed": {"height": 0.60, "weight": 0.62, "muscle": 0.64, "proportions": 0.56},
}
VIEWS = ("front", "left", "top")
RES = 128
SAMPLES = 60000        # dense samples for cKDTree chamfer (floor ~2.5 mm)
QUERIES = 3000         # points queried per direction
START = 0.5
POWELL_MAXFEV = 800
ADAM_STEPS = 600
ADAM_LR = 0.08


class Body:
    def __init__(self):
        self.model = anny.Anny(local_changes="default", facial_actions="all",
                               topology="anny-quads", rig="anny").to(dtype=torch.float32)
        self.faces = self.model.faces.detach().cpu().numpy().astype(np.int64)

    def verts_t(self, theta_t):
        pk = {k: theta_t[i].reshape(1) for i, k in enumerate(LABELS)}
        return self.model(phenotype_kwargs=pk)["vertices"][0]

    def batch(self, thetas):
        thetas = np.atleast_2d(np.asarray(thetas, dtype=np.float32))
        pk = {k: torch.from_numpy(thetas[:, i]).to(dtype=torch.float32)
              for i, k in enumerate(LABELS)}
        with torch.no_grad():
            out = self.model(phenotype_kwargs=pk)
        return out["vertices"].detach().cpu().numpy().astype(np.float64)


def tri_array(faces):
    """anny-quads faces are quads -> fan triangulate."""
    if faces.shape[1] == 3:
        return faces
    tris = []
    for f in faces:
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1]))
    return np.asarray(tris, dtype=np.int64)


class Scorer:
    def __init__(self, faces, target_verts):
        self.tris = tri_array(faces)
        self.t = target_verts
        self.bounds = bm._bounds_for_views(target_verts)
        self.t_masks = {v: bm.silhouette_mask(target_verts, self.tris, v, RES, self.bounds[v])
                        for v in VIEWS}
        trng = np.random.default_rng(123)
        self.t_pts = bm.sample_surface(target_verts, self.tris, SAMPLES, trng)
        self.t_tree = cKDTree(self.t_pts)
        self.q = np.random.default_rng(7).choice(SAMPLES, QUERIES, replace=False)

    def chamfer_mm(self, verts):
        # fresh fixed seed per call: every candidate is sampled with the same stream -> deterministic loss
        crng = np.random.default_rng(2024)
        pts = bm.sample_surface(verts, self.tris, SAMPLES, crng)
        d = np.concatenate([cKDTree(pts).query(self.t_pts[self.q])[0],
                            self.t_tree.query(pts[self.q])[0]])
        return float(d.mean() * 1000.0)

    def metrics(self, verts):
        sil = [bm._iou(bm.silhouette_mask(verts, self.tris, v, RES, self.bounds[v]), self.t_masks[v])
               for v in VIEWS]
        iou = float(np.mean(sil))
        ch = self.chamfer_mm(verts)
        v_l2 = float(np.sqrt(((verts - self.t) ** 2).sum(axis=1)).mean() * 1000.0)
        return {"iou_mean": round(iou, 5), "chamfer_mm": round(ch, 3), "v_l2_mm": round(v_l2, 3)}


def metric_powell(body, scorer, maxfev=POWELL_MAXFEV):
    cache = {}
    trace = []

    def f(x):
        x = np.clip(np.asarray(x, dtype=float), 0.05, 0.95)
        key = tuple(np.round(x, 5))
        if key not in cache:
            ch = scorer.chamfer_mm(body.batch(x)[0])
            cache[key] = ch
            trace.append({"theta": [round(float(v), 4) for v in x], "loss": round(ch, 3)})
        return cache[key]

    res = minimize(f, np.full(len(LABELS), START), method="Powell",
                   bounds=[(0.05, 0.95)] * len(LABELS),
                   options={"maxfev": maxfev, "xtol": 1e-3, "ftol": 1e-4})
    theta = np.clip(np.asarray(res.x, dtype=float), 0.05, 0.95)
    best = min(trace, key=lambda r: r["loss"])
    return theta, float(res.fun), len(trace), best


def oracle_adam(body, target_verts, steps=ADAM_STEPS, lr=ADAM_LR):
    t = torch.tensor(np.full(len(LABELS), START), requires_grad=True)
    tgt = torch.tensor(target_verts, dtype=torch.float32)
    opt = torch.optim.Adam([t], lr=lr)
    best = (float("inf"), t.detach().numpy().copy())
    evals = 0
    for _ in range(steps):
        opt.zero_grad()
        v = body.verts_t(t)
        loss = ((v - tgt) ** 2).sum(dim=1).mean().sqrt() * 1000.0
        loss.backward()
        evals += 1
        # record the (theta, loss) pair BEFORE the step: they describe the same point
        cur = float(loss.detach())
        if cur < best[0]:
            best = (cur, t.detach().numpy().copy())
        if cur < 0.02:
            break
        opt.step()
        with torch.no_grad():
            t.clamp_(0.05, 0.95)
    return best[1], best[0], evals, {"theta": [round(float(v), 4) for v in best[1]],
                                     "loss": round(best[0], 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out" / "e1")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    body = Body()
    tris = tri_array(body.faces)
    v0 = body.batch(np.full(len(LABELS), START))[0]
    rng = np.random.default_rng(1)
    a = bm.sample_surface(v0, tris, SAMPLES, rng)
    b = bm.sample_surface(v0, tris, SAMPLES, rng)
    floor = float(np.concatenate([cKDTree(a).query(b[:QUERIES])[0],
                                  cKDTree(b).query(a[:QUERIES])[0]]).mean() * 1000.0)

    report = {"labels": LABELS, "start": START, "views": list(VIEWS), "res": RES,
              "samples": SAMPLES, "queries": QUERIES, "powell_maxfev": POWELL_MAXFEV,
              "adam_steps": ADAM_STEPS, "adam_lr": ADAM_LR,
              "chamfer_floor_mm": round(floor, 2), "targets": {}}
    t0 = time.time()
    for tname, hidden in TARGETS.items():
        target_theta = np.full(len(LABELS), START)
        for k, v in hidden.items():
            target_theta[LABELS.index(k)] = v
        target_verts = body.batch(target_theta)[0]
        scorer = Scorer(body.faces, target_verts)
        entry = {"hidden": hidden, "hidden_theta": target_theta.tolist(), "methods": {}}
        for which in ("metric", "oracle"):
            t1 = time.time()
            if which == "metric":
                theta, loss, evals, best = metric_powell(body, scorer)
            else:
                theta, loss, evals, best = oracle_adam(body, target_verts)
            final = scorer.metrics(body.batch(theta)[0])
            err = np.abs(theta - target_theta)
            entry["methods"][which] = {
                "theta": [round(float(x), 4) for x in theta],
                "param_abs_err": {k: round(float(err[i]), 4) for i, k in enumerate(LABELS)},
                "param_l2_err": round(float(np.linalg.norm(theta - target_theta)), 4),
                "loss": round(float(loss), 4),
                "evals": evals,
                "final_metrics": final,
                "seconds": round(time.time() - t1, 1),
            }
            print(f"{tname:18s} {which:6s} evals={evals:4d} {time.time()-t1:5.1f}s loss={loss:.3f} "
                  f"iou={final['iou_mean']:.4f} ch={final['chamfer_mm']:.2f}mm vL2={final['v_l2_mm']:.2f}mm "
                  f"| theta={np.round(theta, 3).tolist()} | paramL2={np.linalg.norm(theta - target_theta):.4f}",
                  flush=True)
        report["targets"][tname] = entry

    report["wall_s"] = round(time.time() - t0, 1)
    (out / "e1_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    print("chamfer floor", round(floor, 2), "mm; wall", report["wall_s"], "s; wrote", out / "e1_report.json")


if __name__ == "__main__":
    main()