"""Validate offline Experiment-A solutions through the real lesson exporter.

Reads the raw expressiveness audit JSON, takes each shape's Experiment-A best
ring radii (current 13/15/13-ring topology, fixed baseline ring heights), exports
a real lesson with the unchanged production planner/exporter, measures the
official evaluated mesh at 0.02/0.01/0.005 m, and runs engine/check.py.

This does not connect the offline solver to production; it independently
checks whether the offline optimum survives the official 3-decimal S-factor
quantisation.

Usage:
  python3 .../expressiveness_official_validate.py \
      --raw /tmp/expressiveness_round12_raw.json --out /tmp/expressiveness_official.json
"""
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


def _sample_zs(surface, width):
    return sorted(set(round(float(z), 4)
                      for z in np.arange(surface.base_z + 0.05, surface.top - 0.02, width)))


def _metrics(radial, axial):
    errs = np.array([abs(r["error"]) for r in radial if r["error"] is not None], float)
    worst = max((r for r in radial if r["error"] is not None), key=lambda r: abs(r["error"]))
    return {
        "radial_max": round(float(errs.max()), 4),
        "radial_rms": round(float(np.sqrt(np.mean(errs ** 2))), 4),
        "radial_p95": round(float(np.percentile(errs, 95)), 4),
        "worst_z": worst["z"],
        "rim_height": round(abs(float(axial["rim_height_error"])), 4),
        "key_height": round(abs(float(axial["key_height_error"])), 4),
        "sample_count": len(errs),
        "coverage": [round(float(radial[0]["z"]), 4), round(float(radial[-1]["z"]), 4)],
        "p95_method": "numpy.percentile(linear)",
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--out", default="/tmp/expressiveness_official.json")
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness/official")
    ap.add_argument("--mode", choices=("ideal", "quantized"), default="ideal")
    args = ap.parse_args(argv)

    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    blender = blender_command()
    out = {}
    for shape, fname in SHAPES.items():
        available = raw["shapes"] if args.mode == "ideal" else raw["cases"]
        if shape not in available:
            continue
        surface = li.ShapeSpec(json.loads((HERE.parent / fname).read_text(encoding="utf-8")))
        if args.mode == "ideal":
            info = raw["shapes"][shape]
            ring_z = info["baseline_control_c"]["ring_z"]
            radii_a = info["direct_model"]["runs"]["A"]["best"]["x"]
        else:
            q = raw["cases"][shape]
            ring_z = q["ring_z"]
            radii_a = q["best"]["declared_radii"]
        intent_title = json.loads((HERE.parent / fname).read_text(encoding="utf-8"))
        title = intent_title.get("title", surface.intent.get("object", shape))
        target = li.build_target(surface, title, intent_title["object"], ring_z, radii_a, shape)
        contracts = li.provisional_contracts(shape, surface)
        lesson_path = work / f"{shape}_{args.mode}.json"
        lesson = li.planner.plan(target, contracts)
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        # Freeze measurement contracts against the actual exported target mesh,
        # mirroring feedback_stability's converged verification path.
        frozen = li.measure_mod.measure(target, lesson_path)
        contracts = {shape: frozen}
        lesson = li.planner.plan(target, contracts)
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        checked = subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=120)
        check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
        sampling = {}
        for step, width in (("0.02", 0.02), ("0.01", 0.01), ("0.005", 0.005)):
            zs = _sample_zs(surface, width)
            radial, _rstats, axial = li.measure_case(surface, lesson_path, intent_title["object"], zs)
            mem = _metrics(radial, axial)
            mem["hard_radial_met"] = bool(
                mem["radial_max"] <= 0.008 and mem["radial_p95"] <= 0.006
                and mem["radial_rms"] <= 0.0045)
            mem["hard_all_met"] = bool(
                mem["hard_radial_met"] and mem["rim_height"] <= 0.008
                and mem["key_height"] <= 0.020)
            sampling[step] = mem
        out[shape] = {
            "lesson": str(lesson_path),
            "geometry_check": "OK" if check_ok else checked.stdout[-500:],
            "check_stdout": checked.stdout.strip().splitlines()[-4:],
            "ring_z": ring_z,
            "declared_radii_A": radii_a,
            "sampling": sampling,
        }
        print(f"[official {args.mode}] {shape}: geometry={'OK' if check_ok else 'FAIL'} "
              f"0.01={sampling['0.01']['radial_max']}/{sampling['0.01']['radial_rms']}/{sampling['0.01']['radial_p95']} "
              f"rim={sampling['0.01']['rim_height']} key={sampling['0.01']['key_height']}", flush=True)
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[official {args.mode}] wrote {args.out}")


if __name__ == "__main__":
    main()