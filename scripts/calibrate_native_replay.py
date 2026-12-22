#!/usr/bin/env python3
"""Calibrate native-replay float tolerance from repeated real Blender runs.

Runs the same lesson through fresh standalone native-replay processes and compares
raw geometry coordinates.  Discrete topology invariants, modifier stacks and
selection multiplicities must match exactly; only coordinate/continuous floats
are allowed to jitter within the calibrated tolerance in tests/test_native_replay.py.

Usage:
  python3 scripts/calibrate_native_replay.py --runs 3 \
      --json build/topology-report/native-calibration.json
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tests"))
from toolchain import BLENDER_ENV, find_blender  # noqa: E402
import test_native_replay as nr  # noqa: E402


def invoke(blender, script, *args, cwd):
    return subprocess.run([blender, "-b", "-t", "2", "--factory-startup", "--python-exit-code", "1",
                           "--python", str(script), "--", *map(str, args)],
                          cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace", timeout=180)


def generate(course, script):
    subprocess.run([sys.executable, str(ROOT / "engine/native_replay.py"),
                    str(course), "--out", str(script)], check=True, timeout=30)


def match_point_sets(pa, pb, cell=1e-4):
    """Greedy one-to-one nearest matching inside 3x3x3 neighbouring cells."""
    grid = defaultdict(list)
    for j, p in enumerate(pb):
        grid[tuple(np.floor(p / cell).astype(int))].append(j)
    used = set()
    deltas = []
    unmatched = 0
    for p in pa:
        key = np.floor(p / cell).astype(int)
        best = None
        best_j = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                        if j in used:
                            continue
                        d = float(np.linalg.norm(pb[j] - p))
                        if best is None or d < best:
                            best, best_j = d, j
        if best_j is None:
            unmatched += 1
        else:
            used.add(best_j)
            deltas.append(best)
    return deltas, unmatched


def summarize(deltas):
    if not deltas:
        return {"count": 0, "max": 0.0, "p50": 0.0, "p90": 0.0, "p99": 0.0, "p999": 0.0}
    arr = np.asarray(deltas, dtype=float)
    return {
        "count": int(len(arr)),
        "max": float(arr.max()),
        "p50": float(np.percentile(arr, 50)),
        "p90": float(np.percentile(arr, 90)),
        "p99": float(np.percentile(arr, 99)),
        "p999": float(np.percentile(arr, 99.9)),
        "above_1e-8": int(np.count_nonzero(arr > 1e-8)),
        "above_5e-7": int(np.count_nonzero(arr > 5e-7)),
        "above_5e-6": int(np.count_nonzero(arr > 5e-6)),
    }


def max_transform_delta(mesh_a, mesh_b):
    worst = 0.0
    snaps_a = mesh_a[1]
    snaps_b = mesh_b[1]
    if len(snaps_a) != len(snaps_b):
        return None
    for frame_a, frame_b in zip(snaps_a, snaps_b):
        if len(frame_a) != len(frame_b):
            return None
        for a, b in zip(frame_a, frame_b):
            if a[0] != b[0] or a[4] != b[4]:
                return None
            for k in (1, 2, 3):
                worst = max(worst, float(np.abs(np.asarray(a[k]) - np.asarray(b[k])).max()))
    return worst


def compare_replays(out_a, out_b):
    top_a = json.loads((out_a / "topology.json").read_text(encoding="utf-8"))
    top_b = json.loads((out_b / "topology.json").read_text(encoding="utf-8"))
    discrete_mismatches = 0
    deltas = []
    unmatched = 0
    target_deltas = []
    for rec_a, rec_b in zip(top_a, top_b):
        if rec_a is None or rec_b is None:
            if rec_a is not rec_b:
                discrete_mismatches += 1
            continue
        da = nr.topology_record(rec_a)["discrete"]
        db = nr.topology_record(rec_b)["discrete"]
        if da != db:
            discrete_mismatches += 1
        d, u = match_point_sets(np.asarray(rec_a["v"], float), np.asarray(rec_b["v"], float))
        deltas.extend(d)
        unmatched += u
        if rec_a.get("target") is not None and rec_b.get("target") is not None:
            target_deltas.append(float(np.linalg.norm(np.asarray(rec_a["target"]) - np.asarray(rec_b["target"]))))
    mesh_a = json.loads((out_a / "mesh.json").read_text(encoding="utf-8"))
    mesh_b = json.loads((out_b / "mesh.json").read_text(encoding="utf-8"))
    transform_delta = max_transform_delta(mesh_a, mesh_b)
    stacks_equal = (out_a / "stacks.json").read_bytes() == (out_b / "stacks.json").read_bytes()
    signature_same = nr.same(nr.signature(out_a), nr.signature(out_b))
    return {
        "discrete_mismatches": discrete_mismatches,
        "unmatched_points": unmatched,
        "point_deltas": summarize(deltas),
        "target_max": max(target_deltas) if target_deltas else 0.0,
        "transform_max": transform_delta,
        "stacks_equal": stacks_equal,
        "signature_same": signature_same,
    }


def run_course(blender, course_name, runs, workdir):
    source = ROOT / "courses" / course_name / (course_name + ".json")
    case = workdir / course_name
    case.mkdir(parents=True)
    outputs = []
    for i in range(runs):
        d = case / f"run{i + 1}"
        d.mkdir()
        script = d / (course_name + ".py")
        generate(source, script)
        result = invoke(blender, script, "--output", d / "out", cwd=d)
        if result.returncode != 0:
            raise RuntimeError(f"{course_name} replay {i + 1} failed:\n{result.stdout}")
        outputs.append(d / "out")
    comparisons = []
    for i in range(1, len(outputs)):
        c = compare_replays(outputs[0], outputs[i])
        c["pair"] = [1, i + 1]
        comparisons.append(c)
    total_points = sum(c["point_deltas"]["count"] for c in comparisons)
    max_delta = max((c["point_deltas"]["max"] for c in comparisons), default=0.0)
    return {
        "course": course_name,
        "runs": runs,
        "comparisons": comparisons,
        "matched_points": total_points,
        "max_point_delta": max_delta,
        "max_target_delta": max((c["target_max"] for c in comparisons), default=0.0),
        "max_transform_delta": max((c["transform_max"] or 0.0 for c in comparisons), default=0.0),
        "discrete_mismatches": sum(c["discrete_mismatches"] for c in comparisons),
        "unmatched_points": sum(c["unmatched_points"] for c in comparisons),
        "all_stacks_exact": all(c["stacks_equal"] for c in comparisons),
        "all_signature_same": all(c["signature_same"] for c in comparisons),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=find_blender() or "",
                    help=f"Blender executable (defaults to {BLENDER_ENV} or standard lookup)")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--courses", nargs="+", default=["cup", "skirt"])
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    if not args.blender:
        ap.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    if args.runs < 2:
        ap.error("--runs must be >= 2")
    with tempfile.TemporaryDirectory(prefix="native-calibration-") as tmp:
        work = Path(tmp)
        rounds = [run_course(args.blender, name, args.runs, work) for name in args.courses]
    observed_max = max((r["max_point_delta"] for r in rounds), default=0.0)
    report = {
        "schema": 1,
        "tolerance_m": nr.TOLERANCE,
        "observed_max_point_delta_m": observed_max,
        "safety_factor": (nr.TOLERANCE / observed_max) if observed_max else None,
        "courses": rounds,
    }
    for r in rounds:
        print(f"{r['course']}: runs={r['runs']} matched={r['matched_points']} "
              f"max_delta={r['max_point_delta']:.3e} target={r['max_target_delta']:.3e} "
              f"transform={r['max_transform_delta']:.3e} discrete_mismatch={r['discrete_mismatches']} "
              f"unmatched={r['unmatched_points']} stacks_exact={r['all_stacks_exact']} "
              f"signature_same={r['all_signature_same']}")
    print(f"observed max {observed_max:.3e} m; TOLERANCE {nr.TOLERANCE:.3e} m "
          f"(x{report['safety_factor']:.1f} headroom)")
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("wrote", out)
    ok = observed_max <= nr.TOLERANCE and all(
        r["discrete_mismatches"] == 0 and r["unmatched_points"] == 0 and r["all_stacks_exact"]
        and r["all_signature_same"] for r in rounds)
    print("CALIBRATION", "OK" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
