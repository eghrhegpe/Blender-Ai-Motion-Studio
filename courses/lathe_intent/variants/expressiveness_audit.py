"""Round-12 expressiveness audit driver (independent offline experiments).

This script is an audit driver only.  It does not import or modify the production
feedback controller; it prepares fixed data for _expressiveness_blender.py, runs
the offline solver in a single Blender process per shape, and records the raw
optimisation results plus feasibility checks.

Usage:
  python3 courses/lathe_intent/variants/expressiveness_audit.py \
      --shapes blind_lower_sharp_waist blind_wide_bulge drum_vessel \
      --out /tmp/expressiveness_round12_raw.json
"""
import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(HERE))

from toolchain import blender_command  # noqa: E402
import lathe_intent as li  # noqa: E402

BUDGET = {"radial_max": 0.008, "radial_p95": 0.006, "radial_rms": 0.0045}
PROBE_BUDGET = {"radial_max": 0.001, "radial_p95": 0.006, "radial_rms": 0.0045}
SHAPES = {
    "blind_lower_sharp_waist": "intent_blind_lower_sharp_waist.json",
    "blind_wide_bulge": "intent_blind_wide_bulge.json",
    "drum_vessel": "intent_drum_vessel.json",
}


def _load_baseline(shape):
    if shape == "blind_lower_sharp_waist":
        d = json.loads((HERE / "blind_round7_evidence.json").read_text(encoding="utf-8"))
        c = d["cases"]["C:blind_lower_sharp_waist"]
    elif shape == "blind_wide_bulge":
        d = json.loads((HERE / "blind_round7_evidence.json").read_text(encoding="utf-8"))
        c = d["cases"]["C:blind_wide_bulge"]
    else:
        d = json.loads((HERE / "feedback_evidence.json").read_text(encoding="utf-8"))
        c = d["cases"]["C:drum_vessel"]
    return list(c["ring_z_final"]), list(c["control_radii_final"])


def sample_zs(surface, step):
    zs = list(np.arange(surface.base_z + 0.05, surface.top - 0.02, step))
    return sorted(set(round(float(z), 4) for z in zs))


def refine_rings(ring_z, max_band=0.05):
    """Experiment B freedom: independently controlled local rings.

    Every existing ring height is retained; each gap is divided into equal
    bands no wider than max_band (and any gap >= 0.04 m is split at least once).
    Radii of all resulting rings are free optimisation variables.  Ring heights
    stay fixed so the experiment isolates radial degrees of freedom.
    """
    out = [round(float(ring_z[0]), 4)]
    for a, b in zip(ring_z[:-1], ring_z[1:]):
        gap = b - a
        n = max(1, int(math.ceil(gap / max_band - 1e-9)))
        if gap >= 0.04 - 1e-9:
            n = max(n, 2)
        for k in range(1, n + 1):
            out.append(round(a + gap * k / n, 4))
    return sorted(set(out))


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
        "p95_method": "numpy.percentile(linear)",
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
    ap.add_argument("--shapes", nargs="+", default=list(SHAPES))
    ap.add_argument("--out", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--max-iter", type=int, default=6)
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness")
    args = ap.parse_args(argv)

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    blender = blender_command()
    raw = {"meta": {"experiment": "round12_expressiveness_audit",
                    "rotational_only": True,
                    "audit_imports_production_feedback": False,
                    "budget": BUDGET, "probe_budget": PROBE_BUDGET,
                    "solver": "independent damped Gauss-Newton (finite-difference Jacobian, LM damping, bounds clip)",
                    "solver_claims_global_optimum": False},
           "shapes": {}}

    for shape in args.shapes:
        intent_path = HERE.parent / SHAPES[shape]
        surface = li.ShapeSpec(json.loads(intent_path.read_text(encoding="utf-8")))
        base_z, base_r = _load_baseline(shape)
        dense_zs, dense_tgts = {}, {}
        for step, width in (("0.02", 0.02), ("0.01", 0.01), ("0.005", 0.005)):
            zs = sample_zs(surface, width)
            dense_zs[step] = zs
            dense_tgts[step] = [round(float(surface.r(z)), 6) for z in zs]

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
        job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cmd = [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
               "--python", str(HERE / "_expressiveness_blender.py"), "--", str(job_path)]
        print(f"[audit] {shape}: running Blender offline solver ...", flush=True)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=280)
        if proc.returncode != 0:
            print(proc.stdout[-3000:])
            print(proc.stderr[-3000:])
            raise SystemExit(f"Blender audit failed for {shape}: rc={proc.returncode}")
        out = json.loads(Path(job["out_path"]).read_text(encoding="utf-8"))
        raw["shapes"][shape] = {
            "intent": str(intent_path.relative_to(ROOT)),
            "baseline_control_c": {"ring_z": base_z, "control_radii": base_r},
            "baseline_source": ("blind_round7_evidence.json" if shape != "drum_vessel"
                                else "feedback_evidence.json"),
            "expanded_ring_z": ring_b,
            "expanded_ring_count": len(ring_b),
            "feasibility": feasibility_checks(surface, ring_a, dense_zs, dense_tgts),
            "feasibility_expanded": feasibility_checks(surface, ring_b, dense_zs, dense_tgts),
            "direct_model": out,
            "blender_seconds": out["meta"]["seconds"],
            "blender_evals": out["runs"]["A"]["total_evals"] + out["runs"]["B"]["total_evals"],
        }
        print(f"[audit] {shape}: done in {out['meta']['seconds']}s, evals={raw['shapes'][shape]['blender_evals']}", flush=True)
        Path(args.out).write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[audit] wrote {args.out}")


if __name__ == "__main__":
    main()