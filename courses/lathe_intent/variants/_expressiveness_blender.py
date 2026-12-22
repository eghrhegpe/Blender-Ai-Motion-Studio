"""Single-process Blender geometry evaluator + independent offline solver.

Run with:
  blender -b --factory-startup -t 2 --python _expressiveness_blender.py -- job.json

The direct mesh uses the same 32-vertex ring stack, SUBSURF level 1 and
SOLIDIFY wall as the lesson exporter, but is evaluated in one persistent
Blender process so hundreds of candidate profiles can be tested quickly.
This file is an audit tool only; it is never imported by production code.
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

N_SEG = 32
WALL = 0.02


def _new_mesh_object(rings):
    n = N_SEG
    verts = []
    for z, r in rings:
        r = max(float(r), 1e-4)
        for k in range(n):
            ang = 2.0 * math.pi * k / n
            verts.append((r * math.cos(ang), r * math.sin(ang), float(z)))
    faces = []
    for zi in range(len(rings) - 1):
        for k in range(n):
            faces.append((zi * n + k, zi * n + (k + 1) % n,
                          (zi + 1) * n + (k + 1) % n, (zi + 1) * n + k))
    faces.append(tuple(reversed(range(0, n))))
    me = bpy.data.meshes.new("audit_vessel")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("audit_vessel", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("sub", "SUBSURF")
    mod.levels = 1
    mod.render_levels = 1
    sol = ob.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = WALL
    sol.offset = 1  # outward silhouette equivalent to official lesson SOLID 0.02 -1
    sol.use_even_offset = False
    sol.use_rim = True
    for p in me.polygons:
        p.use_smooth = True
    return ob


def _remove_object(ob):
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if me.users == 0:
        bpy.data.meshes.remove(me)


class Evaluator:
    def __init__(self):
        self.count = 0

    def silhouette(self, ring_z, ring_radii, sample_zs):
        ob = _new_mesh_object(list(zip(ring_z, ring_radii)))
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        m = ev.to_mesh()
        m.calc_loop_triangles()
        vs = [tuple(v.co) for v in m.vertices]
        tris = [[t.vertices[0], t.vertices[1], t.vertices[2]] for t in m.loop_triangles]
        bvh = BVHTree.FromPolygons(vs, tris)
        out = []
        for z in sample_zs:
            hit = bvh.ray_cast((0.0, 0.0, float(z)), (1.0, 0.0, 0.0))
            out.append(None if hit[0] is None else float(hit[0].x))
        ev.to_mesh_clear()
        _remove_object(ob)
        self.count += 1
        return np.array([np.nan if v is None else v for v in out], float)


def metrics_from_errors(errors):
    e = np.abs(np.asarray(errors, float))
    e = e[np.isfinite(e)]
    if not len(e):
        return {"radial_max": None, "radial_rms": None, "radial_p95": None, "worst_z": None}
    return {
        "radial_max": round(float(np.max(e)), 6),
        "radial_rms": round(float(np.sqrt(np.mean(e ** 2))), 6),
        "radial_p95": round(float(np.percentile(e, 95)), 6),
        "worst_z": None,
    }


def optimize(ev, ring_z, x0, sample_zs, target, bounds=(0.015, 1.2),
             max_iter=6, label="start"):
    """Independent damped Gauss-Newton with finite-difference Jacobian and clipping."""
    ring_z = np.asarray(ring_z, float)
    sample_zs = np.asarray(sample_zs, float)
    target = np.asarray(target, float)
    low, high = bounds
    x = np.clip(np.asarray(x0, float), low, high)

    def fun(xx):
        return ev.silhouette(ring_z, xx, sample_zs) - target

    e = fun(x)
    phi = float(np.mean(e ** 2))
    lam = 1e-2
    hist = [{"iter": 0, "phi": round(phi, 10), "accepted": True, "step_linf": 0.0,
             "evals": ev.count}]
    for it in range(1, max_iter + 1):
        n = len(x)
        h = 1e-3
        J = np.zeros((len(e), n), float)
        for i in range(n):
            xp = x.copy()
            step = h if xp[i] + h <= high else -h
            xp[i] += step
            J[:, i] = (fun(xp) - e) / step
        g = J.T @ e
        accepted = False
        best = None
        for ls in range(5):
            A = J.T @ J + lam * np.eye(n)
            try:
                d = -np.linalg.solve(A, g)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            alpha = 0.5 ** ls
            xn = np.clip(x + alpha * d, low, high)
            en = fun(xn)
            phin = float(np.mean(en ** 2))
            if phin < phi - 1e-12:
                best = (xn, en, phin, float(np.max(np.abs(xn - x))))
                accepted = True
                lam = max(1e-5, lam * 0.5)
                break
            lam *= 4.0
        if not accepted:
            hist.append({"iter": it, "phi": round(phi, 10), "accepted": False,
                         "step_linf": 0.0, "evals": ev.count})
            break
        x, e, phi, step_linf = best
        hist.append({"iter": it, "phi": round(phi, 10), "accepted": True,
                     "step_linf": round(step_linf, 5), "evals": ev.count})
        if step_linf < 1e-5:
            break
    return {"label": label, "x": x.tolist(), "phi": phi, "history": hist,
            "evals": ev.count}


def eval_sampling(ev, ring_z, radii, dense_zs_by_step, target_by_step, budgets):
    out = {}
    for step, zs in dense_zs_by_step.items():
        zs = np.asarray(zs, float)
        tgt = np.asarray(target_by_step[step], float)
        m = ev.silhouette(np.asarray(ring_z, float), np.asarray(radii, float), zs)
        err = m - tgt
        aerr = np.abs(err)
        worst_idx = int(np.argmax(aerr)) if len(aerr) else 0
        met = metrics_from_errors(err)
        met["worst_z"] = round(float(zs[worst_idx]), 4) if len(zs) else None
        checks = {k: bool(met[k] <= budgets[k]) for k in budgets}
        out[step] = {
            "sample_count": len(zs),
            "coverage": [round(float(zs[0]), 4), round(float(zs[-1]), 4)] if len(zs) else None,
            "p95_method": "numpy.percentile(linear)",
            "metrics": {k: met[k] for k in ("radial_max", "radial_rms", "radial_p95", "worst_z")},
            "checks": checks,
            "hard_met": bool(all(checks.values())),
            "error_curve": [{"z": round(float(z), 4), "target": round(float(t), 5),
                             "measured": round(float(mm), 5), "error": round(float(er), 6)}
                            for z, t, mm, er in zip(zs, tgt, m, err)],
        }
    return out


def main():
    job_path = Path(sys.argv[sys.argv.index("--") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ev = Evaluator()
    t0 = time.time()
    result = {"meta": {"blender": bpy.app.version_string, "wall": WALL,
                       "solid_offset": "mesh normals reversed vs lesson -> offset +1 matches official outer silhouette",
                       "n_seg": N_SEG}, "runs": {}}
    for name, case in job["cases"].items():
        ring_z = np.asarray(case["ring_z"], float)
        sample_zs = np.asarray(case["sample_zs"], float)
        target = np.asarray(case["target"], float)
        runs = []
        for idx, x0 in enumerate(case["initial_radii"]):
            runs.append(optimize(ev, ring_z, x0, sample_zs, target,
                                 bounds=tuple(case.get("bounds", [0.015, 1.2])),
                                 max_iter=int(case.get("max_iter", 6)),
                                 label=case.get("initial_labels", ["start"])[idx]))
        best = min(runs, key=lambda r: r["phi"])
        evaluator = eval_sampling(ev, ring_z, best["x"],
                                  {k: np.asarray(v) for k, v in case["dense_zs"].items()},
                                  {k: np.asarray(v) for k, v in case["dense_targets"].items()},
                                  case["budgets"])
        # Evaluate original control-C rings in the same direct model for discrepancy context.
        orig = None
        if case.get("reference_radii"):
            orig = eval_sampling(ev, ring_z, case["reference_radii"],
                                 {k: np.asarray(v) for k, v in case["dense_zs"].items()},
                                 {k: np.asarray(v) for k, v in case["dense_targets"].items()},
                                 case["budgets"])
        result["runs"][name] = {
            "ring_z": ring_z.tolist(),
            "run_kind": case.get("run_kind"),
            "starts": runs,
            "best": best,
            "sampling": evaluator,
            "reference_direct_model": orig,
            "total_evals": ev.count,
        }
    result["meta"]["seconds"] = round(time.time() - t0, 2)
    Path(job["out_path"]).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("AUDIT_RESULT " + json.dumps({"out_path": job["out_path"], "seconds": result["meta"]["seconds"],
                                         "evals": ev.count}))


if __name__ == "__main__":
    main()