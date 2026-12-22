"""E1 follow-up: does adding silhouette IoU to the Chamfer loss rescue parameter recovery?

Pure Chamfer (Powell) recovered T2 but landed on compensating parameter sets for
T1 (height) and T3 (mixed): shape came within ~3 mm while parameters were off by
L2 0.13-0.14.  Here the metric loss is the deterministic composite

    loss = 100 * (1 - mean silhouette IoU [front/left/top, res 128]) + chamfer_mm

optimised with the same Powell setup (600 evals), evaluated exactly like E1.

Usage:
    python workbench/body-gt/e1_composite.py [--out workbench/body-gt/out/e1]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e1_param_blind as e1  # noqa: E402

MAXFEV = 600


def composite_loss(scorer, verts):
    sil = [e1.bm._iou(e1.bm.silhouette_mask(verts, scorer.tris, v, e1.RES, scorer.bounds[v]),
                      scorer.t_masks[v]) for v in e1.VIEWS]
    iou = float(np.mean(sil))
    ch = scorer.chamfer_mm(verts)
    return 100.0 * (1.0 - iou) + ch, iou, ch


def run(body, scorer):
    cache = {}
    trace = []

    def f(x):
        x = np.clip(np.asarray(x, dtype=float), 0.05, 0.95)
        key = tuple(np.round(x, 5))
        if key not in cache:
            loss, iou, ch = composite_loss(scorer, body.batch(x)[0])
            cache[key] = loss
            trace.append({"theta": [round(float(v), 4) for v in x], "loss": round(loss, 4),
                          "iou": round(iou, 5), "chamfer_mm": round(ch, 3)})
        return cache[key]

    res = minimize(f, np.full(len(e1.LABELS), e1.START), method="Powell",
                   bounds=[(0.05, 0.95)] * len(e1.LABELS),
                   options={"maxfev": MAXFEV, "xtol": 1e-3, "ftol": 1e-4})
    theta = np.clip(np.asarray(res.x, dtype=float), 0.05, 0.95)
    return theta, float(res.fun), len(trace)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e1")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    body = e1.Body()
    report = {"labels": e1.LABELS, "start": e1.START, "loss": "100*(1-iou_mean)+chamfer_mm",
              "powell_maxfev": MAXFEV, "targets": {}}
    t0 = time.time()
    for tname, hidden in e1.TARGETS.items():
        target_theta = np.full(len(e1.LABELS), e1.START)
        for k, v in hidden.items():
            target_theta[e1.LABELS.index(k)] = v
        target_verts = body.batch(target_theta)[0]
        scorer = e1.Scorer(body.faces, target_verts)
        t1 = time.time()
        theta, loss, evals = run(body, scorer)
        final = scorer.metrics(body.batch(theta)[0])
        err = np.abs(theta - target_theta)
        report["targets"][tname] = {
            "hidden": hidden,
            "theta": [round(float(x), 4) for x in theta],
            "param_abs_err": {k: round(float(err[i]), 4) for i, k in enumerate(e1.LABELS)},
            "param_l2_err": round(float(np.linalg.norm(theta - target_theta)), 4),
            "loss": round(loss, 4), "evals": evals, "final_metrics": final,
            "seconds": round(time.time() - t1, 1),
        }
        print(f"{tname:18s} composite evals={evals:4d} {time.time()-t1:5.1f}s loss={loss:.3f} "
              f"iou={final['iou_mean']:.4f} ch={final['chamfer_mm']:.2f}mm vL2={final['v_l2_mm']:.2f}mm "
              f"| theta={np.round(theta, 3).tolist()} | paramL2={np.linalg.norm(theta - target_theta):.4f}",
              flush=True)
    report["wall_s"] = round(time.time() - t0, 1)
    (out / "e1_composite_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wall", report["wall_s"], "s; wrote", out / "e1_composite_report.json")


if __name__ == "__main__":
    main()