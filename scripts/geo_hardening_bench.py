"""C-path benchmark: rim classification generalisation, exact wall and volume sampling.

Pure Python (no Blender).  Synthetic vessels live in tests/synthetic_vessels.py;
optional --shots-* read mesh dumps produced by courses/goblet_cavity/vessel_shots_dump.py
inside Blender, so FILL/cavity are measured with the same shared ruler.

    python3 scripts/geo_hardening_bench.py --out bench.json \
        [--shots-fill fill-shots.json --shots-cavity cavity-shots.json] \
        [--real-wall]
"""
import argparse
import json
import platform
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import geometry_structure as gs  # noqa: E402
from engine import vessel_geometry as vg  # noqa: E402
from tests.synthetic_vessels import cup_axis, make_cup  # noqa: E402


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


def mesh_from_shots(path):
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
    inner = [i for i, p in enumerate(parts) if p == "inner"]
    outer = [i for i, p in enumerate(parts) if p == "outer"]
    rim = [i for i, p in enumerate(parts) if p == "rim"]
    return {"data": data, "coords": coords, "faces": poly,
            "inner": inner, "outer": outer, "rim": rim}


def partition_ledger(V, F, mode, axis=(0.0, 0.0, 1.0)):
    p, dt = _timed(lambda: vg.classify_vessel(V, F, mouth_dir=axis, mode=mode))
    info = vg.boundary_loop_info(V, F, sorted(p["inner"]))
    return {
        "mode": mode, "inner": len(p["inner"]), "rim": len(p["rim"]),
        "outer": len(p["outer"]), "loops": info["loop_count"],
        "all_closed": info["all_closed"], "reason": p.get("reason"),
        "fallback_from": p.get("fallback_from"),
        "band_partition": p.get("band_partition"),
        "axis": [round(x, 5) for x in p["axis"]],
        "seconds": dt,
    }


def synthetic_bench():
    rows = []
    for kind in ("straight", "tilted", "rolled", "wavy"):
        V, F = make_cup(kind)
        entry = {
            "kind": kind, "vertices": len(V), "faces": len(F),
            "true_axis": [round(x, 5) for x in cup_axis(kind)],
            "partitions": {m: partition_ledger(V, F, m)
                           for m in ("band", "auto", "visibility")},
        }
        part, _dt = _timed(lambda: vg.classify_vessel(V, F, mode="auto"))
        inner, outer = sorted(part["inner"]), sorted(part["outer"])
        wall, wdt, wpeak = _peak(lambda: vg.wall_metrics(V, F, inner, outer))
        entry["wall"] = {
            "true_min_m": wall["true_min"]["distance"],
            "candidates": wall["true_min"]["candidates"],
            "kind": wall["true_min"]["kind"],
            "face_center_m": wall["face_center_nearest"]["distance"],
            "normal_min_m": wall["normal_ray"]["min_m"],
            "seconds": wdt, "peak_mb": wpeak,
        }
        cav, cdt, cpeak = _peak(lambda: vg.cavity_metrics(
            V, F, inner, grid_sizes=(32, 64, 96, 192), primary_grid=96))
        entry["cavity"] = {
            "volume_m3": cav["volume_m3"], "post_closed": cav["post_cap"]["closed"],
            "multi_resolution": cav["multi_resolution"],
            "seconds": cdt, "peak_mb": cpeak,
        }
        sub = [list(F[i]) for i in inner]
        cap = gs.cap_and_measure(V, sub, expected_loops=1, min_loop_edges=32,
                                 force_positive=True)
        vol = cap["volume_m3"]
        adaptive = {}
        for name, cfg in (
                ("default", dict(base=16, max_depth=3, tol=0.02, max_samples=20000)),
                ("quick", dict(base=8, max_depth=3, tol=0.02, max_samples=20000)),
                ("accurate", dict(base=16, max_depth=4, tol=0.02, max_samples=50000))):
            ad, adt = _timed(lambda c=cfg: vg.adaptive_volume(V, cap["faces"], **c))
            adaptive[name] = {
                "params": cfg, "volume_m3": round(ad["volume_m3"], 6),
                "rel_diff": round(abs(ad["volume_m3"] - vol) / vol, 6),
                "samples": ad["samples"], "leaves": ad["leaves"],
                "refined": ad["refined_cells"], "budget_hit": ad["budget_hit"],
                "seconds": adt,
            }
        entry["adaptive"] = adaptive
        rows.append(entry)
    return rows


def real_bench(shots_path, include_wall=False):
    m = mesh_from_shots(shots_path)
    V, F = m["coords"], m["faces"]
    inner, outer = sorted(m["inner"]), sorted(m["outer"])
    out = {
        "faces": len(F), "vertices": len(V),
        "inner": len(inner), "rim": len(m["rim"]), "outer": len(outer),
    }
    info = vg.boundary_loop_info(V, F, inner)
    out["boundary"] = {"loops": info["loop_count"], "all_closed": info["all_closed"],
                       "edges": info["boundary_edges"]}
    if include_wall:
        wall, wdt = _timed(lambda: vg.wall_metrics(V, F, inner, outer))
        out["wall"] = {"true_min_m": wall["true_min"]["distance"],
                       "candidates": wall["true_min"]["candidates"],
                       "kind": wall["true_min"]["kind"], "seconds": wdt,
                       "note": "from 4-decimal shots dump; probe JSON is canonical"}
    cav, cdt, cpeak = _peak(lambda: vg.cavity_metrics(
        V, F, inner, grid_sizes=(32, 64, 96, 192), primary_grid=96))
    out["cavity"] = {
        "volume_m3": cav["volume_m3"], "post_closed": cav["post_cap"]["closed"],
        "multi_resolution": cav["multi_resolution"],
        "seconds": cdt, "peak_mb": cpeak,
        "note": "from 4-decimal shots dump; probe JSON is canonical",
    }
    cap = gs.cap_and_measure(V, [list(F[i]) for i in inner], expected_loops=1,
                             min_loop_edges=32, force_positive=True)
    vol = cap["volume_m3"]
    adaptive = {}
    for name, cfg in (
            ("default", dict(base=16, max_depth=3, tol=0.02, max_samples=20000)),
            ("quick", dict(base=8, max_depth=3, tol=0.02, max_samples=20000)),
            ("accurate", dict(base=8, max_depth=4, tol=0.02, max_samples=100000))):
        ad, adt = _timed(lambda c=cfg: vg.adaptive_volume(V, cap["faces"], **c))
        adaptive[name] = {
            "params": cfg, "volume_m3": round(ad["volume_m3"], 6),
            "rel_diff": round(abs(ad["volume_m3"] - vol) / vol, 6),
            "samples": ad["samples"], "leaves": ad["leaves"],
            "refined": ad["refined_cells"], "budget_hit": ad["budget_hit"],
            "seconds": adt,
        }
    out["adaptive"] = adaptive
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots-fill", default="")
    ap.add_argument("--shots-cavity", default="")
    ap.add_argument("--real-wall", action="store_true")
    args = ap.parse_args()
    result = {
        "environment": {"python": platform.python_version(),
                        "platform": platform.platform()},
        "synthetic": synthetic_bench(),
    }
    if args.shots_fill:
        result["real_fill"] = real_bench(args.shots_fill, args.real_wall)
    if args.shots_cavity:
        result["real_cavity"] = real_bench(args.shots_cavity, args.real_wall)
    Path(args.out).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("BENCH", args.out)
    for r in result["synthetic"]:
        print(r["kind"],
              "auto", r["partitions"]["auto"]["inner"], r["partitions"]["auto"]["rim"],
              r["partitions"]["auto"]["outer"], "true_min",
              r["wall"]["true_min_m"], "cand", r["wall"]["candidates"],
              "vol", r["cavity"]["volume_m3"],
              "adaptive", r["adaptive"]["default"]["rel_diff"],
              r["adaptive"]["default"]["samples"])
    for key in ("real_fill", "real_cavity"):
        if key in result:
            r = result[key]
            print(key, "vol", r["cavity"]["volume_m3"],
                  "adaptive", r["adaptive"]["default"]["rel_diff"],
                  r["adaptive"]["default"]["samples"],
                  "budget", r["adaptive"]["default"]["budget_hit"])


if __name__ == "__main__":
    main()
