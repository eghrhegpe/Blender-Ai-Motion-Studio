"""Drive production-faithful quantised-factor offline search (Round-12 A')."""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(HERE))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import (  # noqa: E402
    BUDGET,
    SAMPLING_STEPS,
    resolve_shapes,
    run_blender_job,
    sampling_grids,
    write_json,
)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--out", default="/tmp/expressiveness_quantized_raw.json")
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness/quantized")
    ap.add_argument("--sweeps", type=int, default=3)
    ap.add_argument("--shapes", nargs="+", default=None,
                    help="restrict to a subset of shapes present in --raw (default: all present)")
    args = ap.parse_args(argv)
    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    result = {"meta": {"experiment": "round12_quantised_factor_search",
                       "variables": "base radius 0.01 m + per-ring S XY factor 0.001",
                       "shape_discovery": "raw audit shapes resolved through auto-discovered intents",
                       "budget": BUDGET,
                       "solver": "independent discrete coordinate descent over production-rounded factors"},
              "cases": {}}
    requested = args.shapes if args.shapes else list(raw["shapes"])
    for shape, intent_path in resolve_shapes(requested):
        if shape not in raw["shapes"]:
            continue
        intent = json.loads(Path(intent_path).read_text(encoding="utf-8"))
        surface = li.ShapeSpec(intent)
        dense_zs, dense_tgts = sampling_grids(surface, SAMPLING_STEPS)
        info = raw["shapes"][shape]
        ring_z = info["baseline_control_c"]["ring_z"]
        cont_x = info["direct_model"]["runs"]["A"]["best"]["x"]
        base_r = info["baseline_control_c"]["control_radii"]
        job = {
            "out_path": str(work / f"{shape}_out.json"),
            "cases": {
                shape: {
                    "ring_z": ring_z,
                    "sample_zs": dense_zs["0.01"],
                    "target": dense_tgts["0.01"],
                    "dense_zs": dense_zs,
                    "dense_targets": dense_tgts,
                    "budgets": BUDGET,
                    "start_labels": ["from_continuous_A", "from_control_C"],
                    "start_declared": [cont_x, base_r],
                    "sweeps": args.sweeps,
                }
            },
        }
        job_path = work / f"{shape}_job.json"
        write_json(job_path, job)
        out = run_blender_job("_expressiveness_quantized.py", job_path, f"quant:{shape}", timeout=280)
        result["cases"][shape] = out["cases"][shape]
        result["cases"][shape]["blender_seconds"] = out["meta"]["seconds"]
        print(f"[quant] {shape}: done in {out['meta']['seconds']}s; best="
              f"{out['cases'][shape]['best']['label']} phi={out['cases'][shape]['best']['phi']:.4e} "
              f"max@0.01={out['cases'][shape]['sampling']['0.01']['metrics']['radial_max']}", flush=True)
        write_json(args.out, result)
    print(f"[quant] wrote {args.out}")


if __name__ == "__main__":
    main()