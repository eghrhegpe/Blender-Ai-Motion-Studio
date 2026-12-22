"""Validate offline Experiment-A solutions through the real lesson exporter.

Reads the raw expressiveness audit JSON, takes each shape's Experiment-A best
ring radii (current 13/15/13-ring topology, fixed baseline ring heights), exports
a real lesson with the unchanged production planner/exporter, measures the
official evaluated mesh at 0.02/0.01/0.005 m, and runs engine/check.py.

This does not connect the offline solver to production; it independently
checks whether the offline optimum survives the official 3-decimal S-factor
quantisation.  Shapes and intent paths are auto-discovered; no per-shape table
is duplicated here.

Usage:
  python3 .../expressiveness_official_validate.py \
      --raw /tmp/expressiveness_round12_raw.json --out /tmp/expressiveness_official.json
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(HERE))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import (  # noqa: E402
    SAMPLING_STEPS,
    blender_command,
    budget_checks,
    discover_intents,
    metrics_from_radial,
    read_json,
    resolve_shapes,
    sample_zs,
    write_json,
)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/tmp/expressiveness_round12_raw.json")
    ap.add_argument("--out", default="/tmp/expressiveness_official.json")
    ap.add_argument("--workdir", default="/tmp/lathe_expressiveness/official")
    ap.add_argument("--mode", choices=("ideal", "quantized"), default="ideal")
    ap.add_argument("--shapes", nargs="+", default=None,
                    help="restrict to a subset of shapes present in --raw (default: all discovered)")
    args = ap.parse_args(argv)

    raw = read_json(args.raw)
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    blender = blender_command()
    out = {}
    available = raw["shapes"] if args.mode == "ideal" else raw["cases"]
    intents = discover_intents()
    requested = args.shapes if args.shapes else [n for n in available if n in intents]
    for shape, intent_path in resolve_shapes(requested):
        if shape not in available:
            continue
        intent_doc = read_json(intent_path)
        surface = li.ShapeSpec(intent_doc)
        if args.mode == "ideal":
            info = raw["shapes"][shape]
            ring_z = info["baseline_control_c"]["ring_z"]
            radii_a = info["direct_model"]["runs"]["A"]["best"]["x"]
        else:
            q = raw["cases"][shape]
            ring_z = q["ring_z"]
            radii_a = q["best"]["declared_radii"]
        title = intent_doc.get("title", surface.intent.get("object", shape))
        target = li.build_target(surface, title, intent_doc["object"], ring_z, radii_a, shape)
        contracts = li.provisional_contracts(shape, surface)
        lesson_path = work / f"{shape}_{args.mode}.json"
        lesson = li.planner.plan(target, contracts)
        write_json(lesson_path, lesson)
        li.export_lesson(blender, lesson_path)
        # Freeze measurement contracts against the actual exported target mesh,
        # mirroring feedback_stability's converged verification path.
        frozen = li.measure_mod.measure(target, lesson_path)
        contracts = {shape: frozen}
        lesson = li.planner.plan(target, contracts)
        write_json(lesson_path, lesson)
        li.export_lesson(blender, lesson_path)
        checked = subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=120)
        check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
        sampling = {}
        for step, width in SAMPLING_STEPS:
            zs = sample_zs(surface, width)
            radial, _rstats, axial = li.measure_case(surface, lesson_path, intent_doc["object"], zs)
            mem = metrics_from_radial(radial, axial)
            mem.update(budget_checks(mem))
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
        write_json(args.out, out)
    print(f"[official {args.mode}] wrote {args.out}")


if __name__ == "__main__":
    main()