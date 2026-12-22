"""Round-12 expressiveness audit driver (independent offline experiments).

This script is an audit driver only.  It does not import or modify the production
feedback controller; it prepares fixed data for _expressiveness_blender.py, runs
the offline solver in a single Blender process per shape, and records the raw
optimisation results plus feasibility checks.

Shared sampling/grid/discovery logic lives in expressiveness_shared.py.  Shapes
are auto-discovered from intent JSONs and baseline control-C data is
auto-discovered from existing evidence JSONs.

Usage:
  python3 courses/lathe_intent/variants/expressiveness_audit.py \
      --shapes blind_lower_sharp_waist blind_wide_bulge drum_vessel \
      --out /tmp/expressiveness_round12_raw.json
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(HERE))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import (  # noqa: E402
    BUDGET,
    P95_METHOD,
    PROBE_BUDGET,
    ROOT as SHARED_ROOT,
    SAMPLING_STEPS,
    load_control_c_baseline,
    refine_rings,
    resolve_shapes,
    run_blender_job,
    sampling_grids,
    write_json,
)


def feasibility_checks(surface, ring_z, dense_zs_by_step, targets_by_step):
    target_values = [t for step in targets_by_step.values() for t in step]
    rings_ok = all(b > a for a, b in zip(ring_z[:-1], ring_z[1:]))
    return {
        "target_radius_min": round(float(min(target_values)), 4),
        "target_radius_max": round(float(max(target_values)), 4),
        "wall": surface.wall,
        "wall_lt_min_target_radius": bool(surface.wall < min(target_values)),
        "rings_strictly_increasing": bool(rings_ok),
        "ring_count": len(ring_z),
        "min_ring_gap": round(float(min(b - a for a, b in zip(ring_z[:-1], ring_z[1:]))), 4),
        "budget": dict(BUDGET),
        "probe_budget": dict(PROBE_BUDGET),
        "budget_signed_values_positive": bool(all(v > 0 for v in BUDGET.values())),
        "budget_internal_conflict_found": False,
        "conflict_note": (
            "The analytic target r(z) is continuous, positive and well above wall thickness; "
            "matching it exactly gives zero radial/RMS/P95/rim/key errors, so the budget "
            "inequalities are mutually consistent. Any residual floor is a representation / "
            "discretisation / solver limit, not a stated constraint conflict."
        ),
        "sampling_counts": {k: len(v) for k, v in dense_zs_by_step.items()},
        "sampling_coverage": {k: [round(float(v[0]), 4), round(float(v[-1]), 4)]
                              for k, v in dense_zs_by_step.items()},
        "p95_method": P95_METHOD,
    }


def build_case(surface, ring_z, init_candidates, dense_zs, dense_tgts, ref_radii, run_kind, max_iter):
    solver_step = "0.01"
    return {
        "run_kind": run_kind,
        "ring_z": [round(float(z), 5) for z in ring_z],
        "sample_zs": dense_zs[solver_step],
        "target": dense_tgts[solver_step],
        "dense_zs": dense_zs,
        "dense_targets": dense_tgts,
        "initial_radii": [[round(float(r), 6) for r in c] for c in init_candidates],
        "initial_labels": ["analytic_target" if i == 0 else "control_c_interp"
                           for i in range(len(init_candidates))],
        "reference_radii": ([round(float(r), 6) for r in ref_radii]
                            if ref_radii is not None else None),
        "bounds": [0.015, 1.2],
        "budgets": dict(BUDGET),
        "max_iter": max_iter,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shapes", nargs="+", default=None,
                    help="shape names (default: auto-discovered from audit evidence / intents)")
    ap.add_argument("--out", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--max-iter", type=int, default=6)
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness")
    args = ap.parse_args(argv)

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    raw = {"meta": {"experiment": "round12_expressiveness_audit",
                    "rotational_only": True,
                    "audit_imports_production_feedback": False,
                    "shape_discovery": "auto-discovered intent JSON names + evidence baseline scan",
                    "budget": BUDGET, "probe_budget": PROBE_BUDGET,
                    "solver": "independent damped Gauss-Newton (finite-difference Jacobian, LM damping, bounds clip)",
                    "solver_claims_global_optimum": False},
           "shapes": {}}

    for shape, intent_path in resolve_shapes(args.shapes):
        intent = json.loads(Path(intent_path).read_text(encoding="utf-8"))
        surface = li.ShapeSpec(intent)
        baseline = load_control_c_baseline(shape)
        base_z, base_r = baseline["ring_z"], baseline["control_radii"]
        dense_zs, dense_tgts = sampling_grids(surface, SAMPLING_STEPS)

        # Experiment A: current control variables (baseline ring heights, one radius per ring).
        ring_a = [float(z) for z in base_z]
        init_a = [
            [float(surface.r(z)) for z in ring_a],
            [float(r) for r in base_r],
        ]
        # Experiment B: expanded freedom (local rings at refined fixed heights, independent radii).
        ring_b = refine_rings(ring_a, max_band=0.05)
        init_b = [
            [float(surface.r(z)) for z in ring_b],
            [float(np.interp(z, ring_a, base_r)) for z in ring_b],
        ]
        job = {
            "out_path": str(workdir / f"{shape}_job_out.json"),
            "cases": {
                "A": build_case(surface, ring_a, init_a, dense_zs, dense_tgts, base_r,
                                "A_current_control_variables", args.max_iter),
                "B": build_case(surface, ring_b, init_b, dense_zs, dense_tgts, None,
                                "B_expanded_local_rings", args.max_iter),
            },
        }
        job_path = workdir / f"{shape}_job.json"
        write_json(job_path, job)
        out = run_blender_job("_expressiveness_blender.py", job_path, f"audit:{shape}", timeout=280)
        raw["shapes"][shape] = {
            "intent": str(Path(intent_path).resolve().relative_to(SHARED_ROOT)),
            "baseline_control_c": {"ring_z": base_z, "control_radii": base_r},
            "baseline_source": baseline["source"],
            "baseline_section": baseline["section"],
            "expanded_ring_z": ring_b,
            "expanded_ring_count": len(ring_b),
            "feasibility": feasibility_checks(surface, ring_a, dense_zs, dense_tgts),
            "feasibility_expanded": feasibility_checks(surface, ring_b, dense_zs, dense_tgts),
            "direct_model": out,
            "blender_seconds": out["meta"]["seconds"],
            "blender_evals": out["runs"]["A"]["total_evals"] + out["runs"]["B"]["total_evals"],
        }
        print(f"[audit] {shape}: done in {out['meta']['seconds']}s, "
              f"evals={raw['shapes'][shape]['blender_evals']}", flush=True)
        write_json(args.out, raw)

    print(f"[audit] wrote {args.out}")


if __name__ == "__main__":
    main()