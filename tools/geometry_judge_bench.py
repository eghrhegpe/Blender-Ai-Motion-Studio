#!/usr/bin/env python3
"""Route A/B bench: judge the self-built pure-Python geometry kernel with mature libraries.

Independent oracles:
* point-triangle closest point: ``trimesh.triangles.closest_point``
* triangle-triangle distance: Trimesh closest-point queries minimized over the
  6 triangle edges with SciPy bounded Brent optimization (independent of
  ``engine.geometry_math``); degenerate triangles reduce to segments.
* transverse triangle-triangle intersection: MeshLab's self-intersection face
  filter (batched, spatially separated pairs).

MeshLab limitation (asserted in crafted cases): it does not report coplanar
overlap or pure vertex touching.  Those cases are judged by the Trimesh/SciPy
distance oracle instead.

Run::

    python3 tools/geometry_judge_bench.py --pairs 50 --json-out /tmp/geometry-judge.json
    python3 tools/geometry_judge_bench.py --pairs 20 --skip-meshlab
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
import trimesh

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import geometry_math as gm  # noqa: E402


def _arr(tri):
    return np.asarray(tri, dtype=np.float64)


def point_to_tri_oracle(p, tri):
    cp = trimesh.triangles.closest_point(_arr(tri)[None, ...], _arr(p)[None, :])[0]
    return cp, float(np.sum((_arr(p) - cp) ** 2))


def _seg_seg_dist2(p0, p1, q0, q1):
    """Independent numpy sampling-free segment-segment distance squared."""
    d1, d2, r = p1 - p0, q1 - q0, p0 - q0
    a, e, f = float(d1 @ d1), float(d2 @ d2), float(d2 @ r)
    if a <= 1e-30 and e <= 1e-30:
        return float(r @ r)
    if a <= 1e-30:
        s, t = 0.0, min(1.0, max(0.0, f / e))
    else:
        c = float(d1 @ r)
        if e <= 1e-30:
            t, s = 0.0, min(1.0, max(0.0, -c / a))
        else:
            b = float(d1 @ d2)
            denom = a * e - b * b
            s = min(1.0, max(0.0, (b * f - c * e) / denom)) if denom > 1e-30 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t, s = 0.0, min(1.0, max(0.0, -c / a))
            elif t > 1.0:
                t, s = 1.0, min(1.0, max(0.0, (b - c) / a))
    diff = (p0 + d1 * s) - (q0 + d2 * t)
    return float(diff @ diff)


def _is_degenerate_oracle(tri):
    a, b, c = _arr(tri)
    return float(np.linalg.norm(np.cross(b - a, c - a))) < 1e-9


def _longest_seg_two(tri):
    pts = list(_arr(tri))
    best, pair = -1.0, None
    for i in range(3):
        for j in range(i + 1, 3):
            d2 = float(np.sum((pts[i] - pts[j]) ** 2))
            if d2 > best:
                best, pair = d2, (pts[i], pts[j])
    return pair


def _seg_tri_min_dist2(p0, p1, tri):
    """Min squared distance between segment [p0,p1] and triangle (Trimesh oracle)."""
    tri_np = _arr(tri)
    def f(t):
        q = p0 + (p1 - p0) * t
        cp = trimesh.triangles.closest_point(tri_np[None, ...], q[None, :])[0]
        return float(np.sum((q - cp) ** 2))
    r = minimize_scalar(f, bounds=(0.0, 1.0), method="bounded", options={"xatol": 1e-10})
    return min(float(r.fun), f(0.0), f(1.0))


def triangle_triangle_distance_oracle(t1, t2):
    """Independent numeric oracle for exact triangle-triangle minimum distance."""
    A, B = _arr(t1), _arr(t2)
    deg_a, deg_b = _is_degenerate_oracle(t1), _is_degenerate_oracle(t2)
    if deg_a and deg_b:
        a0, a1 = _longest_seg_two(t1)
        b0, b1 = _longest_seg_two(t2)
        return math.sqrt(max(0.0, _seg_seg_dist2(a0, a1, b0, b1)))
    if deg_a:
        a0, a1 = _longest_seg_two(t1)
        return math.sqrt(max(0.0, _seg_tri_min_dist2(a0, a1, t2)))
    if deg_b:
        b0, b1 = _longest_seg_two(t2)
        return math.sqrt(max(0.0, _seg_tri_min_dist2(b0, b1, t1)))
    best2 = float("inf")
    # Edge of A against triangle B; covers vertex-face and edge-edge minima.
    for i in range(3):
        p0, p1 = A[i], A[(i + 1) % 3]
        def f(t):
            q = p0 + (p1 - p0) * t
            cp = trimesh.triangles.closest_point(B[None, ...], q[None, :])[0]
            return float(np.sum((q - cp) ** 2))
        r = minimize_scalar(f, bounds=(0.0, 1.0), method="bounded", options={"xatol": 1e-10})
        best2 = min(best2, float(r.fun), f(0.0), f(1.0))
    # Symmetric direction guards against a missed endpoint-only minimum.
    for i in range(3):
        p0, p1 = B[i], B[(i + 1) % 3]
        def g(t):
            q = p0 + (p1 - p0) * t
            cp = trimesh.triangles.closest_point(A[None, ...], q[None, :])[0]
            return float(np.sum((q - cp) ** 2))
        r = minimize_scalar(g, bounds=(0.0, 1.0), method="bounded", options={"xatol": 1e-10})
        best2 = min(best2, float(r.fun), g(0.0), g(1.0))
    return math.sqrt(max(0.0, best2))


def crafted_cases():
    tri = lambda *pts: [list(map(float, p)) for p in pts]
    return [
        {"name": "cross_edge_face", "a": tri((0,0,0),(2,0,0),(0,2,0)),
         "b": tri((-1,1,-1),(1,2,1),(1,1,2)), "clean_transverse": True},
        {"name": "coplanar_overlap", "a": tri((0,0,0),(2,0,0),(0,2,0)),
         "b": tri((.5,.5,0),(1.5,.5,0),(.5,1.5,0)), "clean_transverse": False},
        {"name": "coplanar_disjoint", "a": tri((0,0,0),(1,0,0),(0,1,0)),
         "b": tri((2,2,0),(3,2,0),(2,3,0)), "clean_transverse": False},
        {"name": "vertex_touch_nonplanar", "a": tri((0,0,0),(1,0,0),(0,1,0)),
         "b": tri((0,0,0),(-1,0,1),(0,-1,1)), "clean_transverse": False},
        {"name": "parallel_gap", "a": tri((0,0,0),(1,0,0),(0,1,0)),
         "b": tri((0,0,.5),(1,0,.5),(0,1,.5)), "clean_transverse": False},
        {"name": "disjoint_corner", "a": tri((0,0,0),(1,0,0),(0,1,0)),
         "b": tri((2,0,0),(3,0,0),(2,1,0)), "clean_transverse": False},
        {"name": "near_miss_1e-5", "a": tri((0,0,0),(1,0,0),(0,1,0)),
         "b": tri((0,0,1e-5),(1,0,1e-5),(0,1,1e-5)), "clean_transverse": False},
        {"name": "degenerate_point_on_face", "a": tri((0,0,0),(0,0,0),(0,0,0)),
         "b": tri((0,0,0),(1,0,0),(0,1,0)), "clean_transverse": False},
        {"name": "degenerate_segment_cross_face", "a": tri((-1,.5,0),(1,.5,0),(1,.5,0)),
         "b": tri((0,0,0),(2,0,0),(0,2,0)), "clean_transverse": False},
    ]


def make_pairs(seed, count):
    rng = np.random.default_rng(seed)
    pairs = []
    while len(pairs) < count:
        i = len(pairs)
        if i % 3 == 0:  # general overlapping box
            a = rng.uniform(-1, 1, (3, 3))
            b = rng.uniform(-1, 1, (3, 3))
            kind = "general"
        else:  # separated offsets with varying gaps
            a = rng.uniform(-.5, .5, (3, 3))
            direction = rng.normal(size=3); direction /= np.linalg.norm(direction)
            offset = direction * rng.uniform(.2, 2.5)
            b = a.mean(axis=0) + offset + rng.uniform(-.4, .4, (3, 3))
            kind = "separated"
        if _is_degenerate_oracle(a) or _is_degenerate_oracle(b):
            continue
        pairs.append({"kind": kind, "a": a.tolist(), "b": b.tolist()})
    return pairs


def meshlab_self_intersections(pairs):
    try:
        import pymeshlab
    except Exception as exc:  # optional audit dependency
        return None, f"pymeshlab unavailable: {exc}"
    verts, faces = [], []
    for idx, pair in enumerate(pairs):
        offset = np.array([idx * 10.0, 0.0, 0.0])
        base = len(verts)
        verts.extend((np.asarray(pair["a"], float) + offset).tolist())
        verts.extend((np.asarray(pair["b"], float) + offset).tolist())
        faces.append([base, base + 1, base + 2])
        faces.append([base + 3, base + 4, base + 5])
    ms = pymeshlab.MeshSet()
    ms.add_mesh(pymeshlab.Mesh(np.asarray(verts, float), np.asarray(faces)))
    ms.compute_selection_by_self_intersections_per_face()
    sel = ms.current_mesh().face_selection_array().tolist()
    return [bool(sel[2 * i] or sel[2 * i + 1]) for i in range(len(pairs))], None


def run(n_pairs=50, seed=20261223, skip_meshlab=False):
    result = {"schema": 1, "seed": seed, "pairs": n_pairs, "oracles": {
        "point_triangle": "trimesh.triangles.closest_point",
        "triangle_distance": "trimesh closest_point + scipy bounded Brent over 6 edges; segments for degenerates",
        "transverse_intersection": "pymeshlab compute_selection_by_self_intersections_per_face",
    }}
    # 1) Point-triangle oracle (random + crafted)
    rng = np.random.default_rng(seed + 1)
    point_checks = []
    max_point_err = 0.0
    for i in range(200):
        tri = rng.uniform(-1, 1, (3, 3))
        p = rng.uniform(-2, 2, 3)
        cp, d2 = gm.closest_point_triangle(p.tolist(), *tri.tolist())
        ocp, od2 = point_to_tri_oracle(p, tri)
        err = abs(math.sqrt(max(0.0, d2)) - math.sqrt(max(0.0, od2)))
        max_point_err = max(max_point_err, err)
        if err > 1e-9:
            point_checks.append({"index": i, "gm": d2, "oracle": od2, "err": err})
    result["point_triangle"] = {"random_queries": 200, "max_distance_error": max_point_err,
                                 "mismatches_over_1e-9": point_checks}

    # 2) Crafted negative controls (distance oracle + MeshLab limitation)
    crafted = crafted_cases()
    crafted_out = []
    for case in crafted:
        d = gm.triangle_triangle_distance(case["a"], case["b"])
        od = triangle_triangle_distance_oracle(case["a"], case["b"])
        crafted_out.append({
            "name": case["name"],
            "gm_distance": d["distance"], "gm_kind": d["kind"],
            "gm_intersects": gm.triangles_intersect(case["a"], case["b"]),
            "oracle_distance": od,
            "oracle_intersects": od <= 1e-8,
            "distance_error": abs(d["distance"] - od),
            "clean_transverse": case["clean_transverse"],
        })
    if not skip_meshlab:
        ml, ml_err = meshlab_self_intersections(crafted)
        if ml is not None:
            for item, hit in zip(crafted_out, ml):
                item["meshlab_self_intersection"] = hit
        else:
            result["meshlab_error"] = ml_err
    result["crafted"] = crafted_out

    # 3) Random pairs: distance, boolean intersection, MeshLab agreement, timing
    pairs = make_pairs(seed, n_pairs)
    random_out = []
    gm_time = oracle_time = 0.0
    max_dist_err = 0.0
    dist_mismatch = []
    bool_mismatch = []
    for i, pair in enumerate(pairs):
        t0 = time.perf_counter()
        d = gm.triangle_triangle_distance(pair["a"], pair["b"])
        hit = gm.triangles_intersect(pair["a"], pair["b"])
        gm_time += time.perf_counter() - t0
        t1 = time.perf_counter()
        od = triangle_triangle_distance_oracle(pair["a"], pair["b"])
        oracle_time += time.perf_counter() - t1
        err = abs(d["distance"] - od)
        max_dist_err = max(max_dist_err, err)
        if err > 1e-6 * max(1.0, od):
            dist_mismatch.append({"index": i, "kind": pair["kind"], "gm": d["distance"],
                                  "oracle": od, "err": err, "gm_kind": d["kind"]})
        oracle_hit = od <= 1e-8
        if bool(hit) != bool(oracle_hit):
            bool_mismatch.append({"index": i, "kind": pair["kind"], "gm_intersects": bool(hit),
                                  "oracle_distance": od, "gm_kind": d["kind"]})
        random_out.append({"index": i, "kind": pair["kind"], "gm_distance": d["distance"],
                           "gm_intersects": bool(hit), "oracle_distance": od,
                           "oracle_intersects": bool(oracle_hit), "distance_error": err,
                           "gm_kind": d["kind"]})
    result["random_pairs"] = {
        "count": len(pairs),
        "max_distance_error": max_dist_err,
        "distance_mismatches": dist_mismatch,
        "boolean_mismatches": bool_mismatch,
        "gm_seconds": gm_time, "oracle_seconds": oracle_time,
        "gm_us_per_pair": gm_time / len(pairs) * 1e6,
        "oracle_ms_per_pair": oracle_time / len(pairs) * 1e3,
        "speedup_gm_vs_oracle": oracle_time / gm_time if gm_time else None,
        "intersect_count": sum(1 for r in random_out if r["oracle_intersects"]),
    }
    if not skip_meshlab:
        ml, ml_err = meshlab_self_intersections(pairs)
        if ml is not None:
            agree = disagree = missed = extra = 0
            blind_examples = []
            for item, hit in zip(random_out, ml):
                if hit:
                    agree += 1 if item["gm_intersects"] else 0
                    if not item["gm_intersects"]:
                        extra += 1
                elif item["gm_intersects"]:
                    missed += 1
                    if len(blind_examples) < 5:
                        blind_examples.append({"index": item["index"], "oracle_distance": item["oracle_distance"],
                                               "gm_kind": item["gm_kind"]})
                else:
                    agree += 1
            result["random_pairs"]["meshlab"] = {
                "judge_positive": sum(1 for x in ml if x),
                "agreement": agree, "meshlab_positive_gm_negative": extra,
                "meshlab_negative_gm_positive": missed,
                "gm_positive_meshlab_negative_examples": blind_examples,
            }
        else:
            result["meshlab_error"] = ml_err

    # 4) BVH vs independent per-pair oracle on small patches (Route B performance/correctness)
    def grid_patch(y_base, count):
        # Deterministic spatially separated strips: BVH pruning is measurable
        # independent of the random seed, while 8x8 oracle pairs stay cheap.
        out = []
        for i in range(count):
            x = i * 0.5
            y = y_base + (i % 3) * 0.01
            z = (i % 2) * 0.02
            out.append([[x, y, z], [x + .2, y + .02, z], [x + .02, y + .2, z + .03]])
        return out
    patch_a = grid_patch(0.0, 8)
    patch_b = grid_patch(1.8, 8)
    public_t0 = time.perf_counter()
    bvh_public = gm.closest_triangle_pair(patch_a, patch_b)
    bvh_seconds = time.perf_counter() - public_t0
    pairs_oracle = [triangle_triangle_distance_oracle(a, b) for a in patch_a for b in patch_b]
    result["bvh_patch"] = {
        "triangles_a": len(patch_a), "triangles_b": len(patch_b),
        "pair_queries": len(pairs_oracle),
        "bvh_distance": bvh_public["distance"],
        "oracle_min_distance": min(pairs_oracle),
        "distance_error": abs(bvh_public["distance"] - min(pairs_oracle)),
        "candidates": bvh_public["candidates"],
        "pruned_nodes": bvh_public["pruned_nodes"],
        "bvh_seconds": bvh_seconds,
    }
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("--pairs", type=int, default=50)
    cli.add_argument("--seed", type=int, default=20261223)
    cli.add_argument("--skip-meshlab", action="store_true")
    cli.add_argument("--json-out", type=Path)
    args = cli.parse_args(argv)
    out = run(args.pairs, args.seed, args.skip_meshlab)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Geometry judge bench")
    print(f"  point-tri: max_err={out['point_triangle']['max_distance_error']:.3e}, "
          f"mismatch={len(out['point_triangle']['mismatches_over_1e-9'])}")
    print("  crafted:")
    for item in out["crafted"]:
        ml = item.get("meshlab_self_intersection", "n/a")
        print(f"    {item['name']:<30} gm={item['gm_distance']:.3g} kind={item['gm_kind']:<15} "
              f"oracle={item['oracle_distance']:.3g} meshLab={ml}")
    rp = out["random_pairs"]
    print(f"  random pairs: {rp['count']}, max_dist_err={rp['max_distance_error']:.3e}, "
          f"dist_mismatch={len(rp['distance_mismatches'])}, bool_mismatch={len(rp['boolean_mismatches'])}")
    print(f"  timing: gm={rp['gm_us_per_pair']:.1f}us/pair, oracle={rp['oracle_ms_per_pair']:.3f}ms/pair, "
          f"gm_speedup={rp['speedup_gm_vs_oracle']:.1f}x")
    if "meshlab" in rp:
        m = rp["meshlab"]
        print(f"  meshLab random: positives={m['judge_positive']}, agree={m['agreement']}, "
              f"ml+gm-={m['meshlab_positive_gm_negative']}, ml-gm+={m['meshlab_negative_gm_positive']}")
    b = out["bvh_patch"]
    print(f"  BVH patch: {b['triangles_a']}x{b['triangles_b']} pairs={b['pair_queries']} "
          f"err={b['distance_error']:.3e} time={b['bvh_seconds']*1e3:.3f}ms pruned={b['pruned_nodes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
