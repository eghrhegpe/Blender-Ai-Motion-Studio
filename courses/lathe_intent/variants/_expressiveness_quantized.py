"""Production-faithful offline solver: optimise the quantised S-factor chain.

Run inside Blender:
  blender -b --factory-startup -t 2 --python _expressiveness_quantized.py -- job.json

Production lessons do not draw arbitrary radii: the planner rounds the base
ring radius to 0.01 m and every subsequent ring scale factor to 0.001, then
accumulates those quantised factors.  This script performs an independent
coordinate descent over those discrete production variables (base cm + factor
milli-units) using the direct Blender silhouette evaluator.  It is an audit
tool only and never touches the production planner or controller.
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _expressiveness_blender import Evaluator, eval_sampling, _new_mesh_object, _remove_object  # noqa: E402


from expressiveness_quantized_model import (  # noqa: E402
    realized_radii,
    declared_from_vars,
    planner_realized_from_declared,
    start_factors,
)


def eval_phi(ev, ring_z, base_cm, fac, sample_zs, target):
    rr = np.asarray(realized_radii(base_cm, fac), float)
    if np.any(rr < 0.015) or np.any(rr > 1.2):
        return float("inf"), None
    m = ev.silhouette(ring_z, rr, sample_zs)
    e = m - target
    return float(np.mean(e ** 2)), e


def coordinate_descent(ev, ring_z, base_cm, fac, sample_zs, target, sweeps=3, label="start"):
    best_phi, e = eval_phi(ev, ring_z, base_cm, fac, sample_zs, target)
    best = (base_cm, list(fac))
    history = [{"sweep": 0, "phi": round(best_phi, 12), "changed": False, "evals": ev.count}]
    for sw in range(1, sweeps + 1):
        changed = False
        # Search base cm in a small window (global multiplicative effect).
        for cb in range(base_cm - 2, base_cm + 3):
            if cb == base_cm:
                continue
            phi, _ = eval_phi(ev, ring_z, cb, fac, sample_zs, target)
            if phi < best_phi - 1e-12:
                best_phi, best = phi, (cb, list(fac))
                changed = True
        base_cm, fac = best[0], list(best[1])
        # Coordinate descent over integer scale factors.
        for i in range(len(fac)):
            cur = fac[i]
            for delta in (-4, -3, -2, -1, 1, 2, 3, 4):
                cand = list(fac)
                cand[i] = cur + delta
                phi, _ = eval_phi(ev, ring_z, base_cm, cand, sample_zs, target)
                if phi < best_phi - 1e-12:
                    best_phi, best = phi, (base_cm, cand)
                    changed = True
            fac = list(best[1])
            base_cm = best[0]
        history.append({"sweep": sw, "phi": round(best_phi, 12), "changed": changed,
                        "evals": ev.count})
        if not changed:
            break
    base_cm, fac = best
    rr = np.asarray(realized_radii(base_cm, fac), float)
    decl = declared_from_vars(base_cm, fac)
    real_check = planner_realized_from_declared(decl)
    return {
        "label": label,
        "base_cm": base_cm,
        "factors_milli": fac,
        "realized_radii": [round(float(v), 6) for v in rr],
        "declared_radii": [round(float(v), 6) for v in decl],
        "planner_realized_radii": [round(float(v), 6) for v in real_check],
        "planner_roundtrip_max_diff": round(float(np.max(np.abs(rr - np.array(real_check)))), 6),
        "phi": best_phi,
        "history": history,
    }


def main():
    job_path = Path(sys.argv[sys.argv.index("--") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ev = Evaluator()
    t0 = time.time()
    result = {"meta": {"blender": bpy.app.version_string, "seconds": None, "evals": 0}, "cases": {}}
    for name, case in job["cases"].items():
        ring_z = np.asarray(case["ring_z"], float)
        sample_zs = np.asarray(case["sample_zs"], float)
        target = np.asarray(case["target"], float)
        runs = []
        for label, decl in zip(case["start_labels"], case["start_declared"]):
            base_cm, fac = start_factors(decl)
            runs.append(coordinate_descent(ev, ring_z, base_cm, fac, sample_zs, target,
                                           sweeps=int(case.get("sweeps", 3)), label=label))
        best = min(runs, key=lambda r: r["phi"])
        sampling = eval_sampling(ev, ring_z, np.array(best["realized_radii"]),
                                 {k: np.asarray(v) for k, v in case["dense_zs"].items()},
                                 {k: np.asarray(v) for k, v in case["dense_targets"].items()},
                                 case["budgets"])
        result["cases"][name] = {
            "ring_z": ring_z.tolist(),
            "starts": runs,
            "best": best,
            "sampling": sampling,
            "total_evals": ev.count,
        }
    result["meta"]["seconds"] = round(time.time() - t0, 2)
    result["meta"]["evals"] = ev.count
    Path(job["out_path"]).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8")
    print("QUANT_RESULT " + json.dumps({"out_path": job["out_path"],
                                        "seconds": result["meta"]["seconds"], "evals": ev.count}))


if __name__ == "__main__":
    main()