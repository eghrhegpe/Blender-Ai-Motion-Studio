"""Drive production-faithful quantised-factor offline search (Round-12 A')."""
import argparse
import json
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

SHAPES = {
    "blind_lower_sharp_waist": "intent_blind_lower_sharp_waist.json",
    "blind_wide_bulge": "intent_blind_wide_bulge.json",
    "drum_vessel": "intent_drum_vessel.json",
}
BUDGET = {"radial_max": 0.008, "radial_p95": 0.006, "radial_rms": 0.0045}


def _sample_zs(surface, width):
    return sorted(set(round(float(z), 4)
                      for z in np.arange(surface.base_z + 0.05, surface.top - 0.02, width)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--out", default="/tmp/expressiveness_quantized_raw.json")
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness/quantized")
    ap.add_argument("--sweeps", type=int, default=3)
    args = ap.parse_args(argv)
    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    blender = blender_command()
    result = {"meta": {"experiment": "round12_quantised_factor_search",
                       "variables": "base radius 0.01 m + per-ring S XY factor 0.001",
                       "budget": BUDGET,
                       "solver": "independent discrete coordinate descent over production-rounded factors"},
              "cases": {}}
    for shape, fname in SHAPES.items():
        if shape not in raw["shapes"]:
            continue
        intent = json.loads((HERE.parent / fname).read_text(encoding="utf-8"))
        surface = li.ShapeSpec(intent)
        dense_zs, dense_tgts = {}, {}
        for step, width in (("0.02", 0.02), ("0.01", 0.01), ("0.005", 0.005)):
            zs = _sample_zs(surface, width)
            dense_zs[step] = zs
            dense_tgts[step] = [round(float(surface.r(z)), 6) for z in zs]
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
        job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cmd = [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
               "--python", str(HERE / "_expressiveness_quantized.py"), "--", str(job_path)]
        print(f"[quant] {shape}: running discrete factor search ...", flush=True)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=280)
        if proc.returncode != 0:
            print(proc.stdout[-3000:])
            print(proc.stderr[-3000:])
            raise SystemExit(f"quantised audit failed for {shape}: rc={proc.returncode}")
        out = json.loads(Path(job["out_path"]).read_text(encoding="utf-8"))
        result["cases"][shape] = out["cases"][shape]
        result["cases"][shape]["blender_seconds"] = out["meta"]["seconds"]
        print(f"[quant] {shape}: done in {out['meta']['seconds']}s; best="
              f"{out['cases'][shape]['best']['label']} phi={out['cases'][shape]['best']['phi']:.4e} "
              f"max@0.01={out['cases'][shape]['sampling']['0.01']['metrics']['radial_max']}", flush=True)
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[quant] wrote {args.out}")


if __name__ == "__main__":
    main()