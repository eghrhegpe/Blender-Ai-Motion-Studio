"""R2 geometric generalization benchmark (pure Python, no Blender required).

    python3 scripts/geo_generalization_bench.py --out bench.json \
        [--fill-shots fill-shots.json --cavity-shots cavity-shots.json]

Covers the three requested stress groups:
  A asymmetric   handled cup / tilted handled / teapot / spout vase / big-handle bowls
  B extremes     deep, narrow-neck, constricted and rolled-occluded cavities
  C compounds    oval+tilt, rolled+wavy+tilt, extreme compound, compound+handle
"""
import argparse
import json
import math
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import geometry_math as gm  # noqa: E402
from engine import geometry_structure as gs  # noqa: E402
from engine import vessel_geometry as vg  # noqa: E402
from tests.synthetic_vessels import make_stress_vessel, stress_axis  # noqa: E402

GROUPS = {
    "asymmetric": ("handled_cup", "tilted_handled", "big_handle_bowl",
                   "tilted_big_handle_bowl", "teapot", "spout_vase"),
    "extreme": ("flask", "flask_tilt", "narrow_flask", "narrow_flask_tilt",
                "deep", "deep_tilt", "deep_narrow_tilt", "occluded_rolled_tilt"),
    "compound": ("oval_tilted", "rolled_wavy_tilted", "compound_extreme",
                 "wave_roll_handle"),
}


def _timed(fn):
    t0 = time.perf_counter()
    out = fn()
    return out, round(time.perf_counter() - t0, 4)


def _peak(fn):
    tracemalloc.start()
    t0 = time.perf_counter()
    out = fn()
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return out, round(time.perf_counter() - t0, 4), round(peak / 1e6, 3)


def _ratio(a, b):
    return round(len(a & b) / len(b), 4) if b else 1.0


def ledger(V, F, truth, mode="auto"):
    part, dt = _timed(lambda: vg.classify_vessel(V, F, mouth_dir=(0.0, 0.0, 1.0),
                                                 mode=mode))
    info = vg.boundary_loop_info(V, F, sorted(part["inner"]))
    loops = gs.boundary_loops(len(V), [list(F[i]) for i in sorted(part["inner"])])
    true_axis = stress_axis_current(V, F)
    dot = gm._dot(part["axis"], true_axis) if part.get("axis") else 0.0
    out = {
        "mode": mode, "seconds": dt,
        "inner": len(part["inner"]), "rim": len(part["rim"]),
        "outer": len(part["outer"]),
        "inner_precision": _ratio(part["inner"], truth["inner"]),
        "inner_recall": _ratio(part["inner"], truth["inner"]),
        "rim_precision": _ratio(part["rim"], truth["rim"]),
        "rim_recall": _ratio(part["rim"], truth["rim"]),
        "outer_precision": _ratio(part["outer"], truth["outer"]),
        "outer_contains_truth": truth["outer"] <= part["outer"] if mode != "band" else False,
        "exact_partition": (part["inner"] == truth["inner"] and
                            part["rim"] == truth["rim"] and
                            part["outer"] == truth["outer"]),
        "loops": info["loop_count"], "all_closed": info["all_closed"],
        "loop_edges": [q["edges"] for q in loops],
        "partition_ok": vg._partition_ok(V, F, part),
        "reason": part.get("reason"),
        "fallback_from": part.get("fallback_from"),
        "fallback_method": part.get("fallback_method"),
        "band_partition": part.get("band_partition"),
        "rim_promoted": part.get("rim_promoted", 0),
        "axis": [round(x, 6) for x in (part.get("axis") or ())],
        "axis_dot_true": round(dot, 6),
        "axis_error_deg": round(math.degrees(math.acos(max(-1.0, min(1.0, dot)))), 4),
    }
    return out, part


_ACTIVE_TRUTH = {}


def stress_axis_current(V, F):
    return _ACTIVE_TRUTH.get(id(V), (0.0, 0.0, 1.0))


def stress_case(kind, segments=48, include_wall=False):
    V, F, truth = make_stress_vessel(kind, segments=segments)
    _ACTIVE_TRUTH[id(V)] = stress_axis(kind)
    entry = {"kind": kind, "segments": segments, "vertices": len(V), "faces": len(F),
             "true_axis": [round(x, 6) for x in stress_axis(kind)]}
    band, _bp = ledger(V, F, truth, "band")
    auto, part = ledger(V, F, truth, "auto")
    entry["band"] = band
    entry["auto"] = auto
    if include_wall:
        wall, wdt, wpeak = _peak(lambda: vg.wall_metrics(
            V, F, sorted(part["inner"]), sorted(part["outer"])))
        entry["wall"] = {
            "true_min_m": wall["true_min"]["distance"],
            "true_min_kind": wall["true_min"]["kind"],
            "candidates": wall["true_min"]["candidates"],
            "face_center_m": wall["face_center_nearest"]["distance"],
            "normal_min_m": wall["normal_ray"]["min_m"],
            "seconds": wdt, "peak_mb": wpeak,
        }
    if kind in ("flask_tilt", "narrow_flask_tilt", "deep_narrow_tilt",
                "occluded_rolled_tilt"):
        vis, vdt = _timed(lambda: vg.classify_vessel(
            V, F, mouth_dir=stress_axis(kind), mode="visibility"))
        entry["visibility_direct"] = {
            "seconds": vdt,
            "inner": len(vis["inner"]), "rim": len(vis["rim"]),
            "outer": len(vis["outer"]),
            "exact_partition": (vis["inner"] == truth["inner"] and
                                vis["rim"] == truth["rim"] and
                                vis["outer"] == truth["outer"]),
            "reason": vis.get("reason"),
        }
    if kind in ("narrow_flask_tilt", "occluded_rolled_tilt"):
        cap = gs.cap_and_measure(V, [list(F[i]) for i in sorted(part["inner"])],
                                 expected_loops=1, min_loop_edges=32,
                                 force_positive=True)
        entry["cavity_volume_m3"] = round(cap["volume_m3"], 6)

    # Truth sets for downstream figures/tests; strip before JSON dump.
    entry["_truth_sizes"] = {k: len(v) for k, v in truth.items()}
    return entry


def real_case(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    coords, poly, parts, vmap = [], [], [], {}
    for f in data["faces"]:
        ids = []
        for p in f["v"]:
            key = tuple(p)
            if key not in vmap:
                vmap[key] = len(coords)
                coords.append(key)
            ids.append(vmap[key])
        poly.append(ids)
        parts.append(f["part"])
    inner_stored = {i for i, p in enumerate(parts) if p == "inner"}
    t0 = time.perf_counter()
    part = vg.classify_vessel(coords, poly, mouth_dir=(0.0, 0.0, 1.0))
    dt = round(time.perf_counter() - t0, 4)
    info = vg.boundary_loop_info(coords, poly, sorted(part["inner"]))
    return {
        "faces": len(poly), "vertices": len(coords), "seconds": dt,
        "inner": len(part["inner"]), "rim": len(part["rim"]),
        "outer": len(part["outer"]), "loops": info["loop_count"],
        "all_closed": info["all_closed"], "reason": part.get("reason"),
        "fast_band": bool(part.get("band_valid")),
        "matched_stored_partition": part["inner"] == inner_stored,
        "axis": [round(x, 6) for x in part["axis"]],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--fill-shots", default="")
    ap.add_argument("--cavity-shots", default="")
    args = ap.parse_args()
    out = {"groups": {}, "real": {}, "scaling": []}
    for group, kinds in GROUPS.items():
        rows = []
        for kind in kinds:
            rows.append(stress_case(
                kind, include_wall=kind in ("handled_cup", "teapot")))
        out["groups"][group] = rows
    if args.fill_shots:
        out["real"]["fill"] = real_case(args.fill_shots)
    if args.cavity_shots:
        out["real"]["cavity"] = real_case(args.cavity_shots)
    # Segment scaling on the hardest asymmetric fallback case (teapot).
    for seg in (48, 96):
        V, F, truth = make_stress_vessel("teapot", segments=seg)
        _ACTIVE_TRUTH[id(V)] = stress_axis("teapot")
        auto, _ = ledger(V, F, truth, "auto")
        out["scaling"].append({
            "kind": "teapot", "segments": seg, "faces": len(F),
            "seconds": auto["seconds"], "partition_ok": auto["partition_ok"],
            "inner": auto["inner"], "rim": auto["rim"], "outer": auto["outer"],
            "exact_partition": auto["exact_partition"],
        })
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print("BENCH", args.out)


if __name__ == "__main__":
    main()
