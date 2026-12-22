#!/usr/bin/env python3
"""Benchmark and validate closest_cage_surface against the reference loop.

Usage:
  python3 perf/bench_cage_surface.py --trials 3 --json build/cage-bench.json
  python3 perf/bench_cage_surface.py --skip-oracle --all-real

The reference loop is the original film.cage implementation.  Real course pairs
are read from build/<course>/preview/output/<course>/mesh.json if present.
"""
import argparse, gc, json, statistics, sys, time, tracemalloc, warnings
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from cage_motion import project_surface  # noqa: E402
from cage_surface import closest_cage_surface  # noqa: E402


def reference_cage_surface(A, N, P):
    nz = N[:, 0]/np.maximum(np.linalg.norm(N[:, 0], axis=1, keepdims=True), 1e-9)
    best = np.full(len(P), 1e9); BP = np.zeros_like(P); BN = np.zeros_like(P)
    for k in range(len(A)):
        a0, b, c = A[k]
        ab = b-a0; ac = c-a0; ap = P-a0
        d1 = ab@ab; d2 = ab@ac; d3 = ac@ac; det = d1*d3-d2*d2
        r1 = ap@ab; r2 = ap@ac
        s = (d3*r1-d2*r2)/det; t = (d1*r2-d2*r1)/det
        q = a0+s[:, None]*ab+t[:, None]*ac
        d = np.where((s >= 0) & (t >= 0) & (s+t <= 1), np.linalg.norm(P-q, axis=1), 1e9); Q = q
        for S0, E0 in ((a0, b), (b, c), (c, a0)):
            dv = E0-S0; tt = np.clip(((P-S0)@dv)/(dv@dv), 0, 1)
            Qe = S0+tt[:, None]*dv; de = np.linalg.norm(P-Qe, axis=1)
            m = de < d; d = np.where(m, de, d); Q = np.where(m[:, None], Qe, Q)
        m = d < best; best = np.where(m, d, best); BP[m] = Q[m]; BN[m] = nz[k]
    return BP, BN


def synthetic_cases():
    rng = np.random.default_rng(20261222)
    def tri_grid(nx, ny, sx=1.0, sy=1.0, origin=(0., 0., 0.)):
        tris = []; normals = []
        for ix in range(nx):
            for iy in range(ny):
                x = origin[0] + ix*sx; y = origin[1] + iy*sy; z = origin[2]
                tris.append([[x, y, z], [x+sx, y, z], [x, y+sy, z]])
                normals.append([0., 0., 1.])
        return np.array(tris, dtype=float), np.array(normals, dtype=float)
    cases = {}

    A, N = tri_grid(20, 25)
    P = np.column_stack([rng.uniform(0, 20, 2000), rng.uniform(0, 25, 2000),
                         rng.uniform(-0.05, 0.05, 2000)])
    cases["uniform_surface"] = (A, np.repeat(N[:, None, :], 3, axis=1), P, None)

    centres = np.array([1., 1., 1.]) + rng.normal(scale=1e-3, size=(800, 1, 3))
    off = np.array([[[0., 0., 0.], [2e-3, 0., 0.], [0., 2e-3, 0.]]])
    A = centres + off; N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), len(A), axis=0)
    P = np.array([1., 1., 1.]) + rng.normal(scale=4e-3, size=(1500, 3))
    cases["dense_cluster"] = (A, N, P, None)

    tris = []; normals = []
    for j in range(100):
        y = j*1e-4
        tris.append([[0., y, 0.], [120., y, 0.], [0., y+1e-5, 0.]])
        normals.append([0., 0., 1.])
    A = np.array(tris); N = np.repeat(np.array(normals)[:, None, :], 3, axis=1)
    P = np.column_stack([rng.uniform(0, 120, 1200), rng.uniform(-0.01, 0.01, 1200),
                         rng.uniform(-0.02, 0.02, 1200)])
    cases["long_skinny"] = (A, N, P, None)

    tris = []; normals = []
    for scale, origin in ((1e-3, (0., 0., 0.)), (1., (50., 0., 0.)), (1e3, (5000., 0., 0.))):
        for _ in range(70):
            c = np.array(origin) + rng.normal(scale=scale*10, size=(1, 3))
            tri = c + np.array([[0., 0., 0.], [scale, 0., 0.], [0., scale, 0.]])
            tris.append(tri); normals.append([0., 0., 1.])
    A = np.array(tris); N = np.repeat(np.array(normals)[:, None, :], 3, axis=1)
    P = np.concatenate([
        rng.normal(scale=1e-2, size=(400, 3)),
        rng.normal(scale=10., size=(400, 3)) + np.array([50., 0., 0.]),
        rng.normal(scale=1e4, size=(400, 3)) + np.array([5000., 0., 0.]),
    ])
    cases["multiscale"] = (A, N, P, None)

    A = np.array([
        [[0., 0., 0.], [0., 0., 0.], [0., 0., 0.]],
        [[0., 0., 0.], [2., 0., 0.], [4., 0., 0.]],
        [[0., 0., 1.], [0., 0., 1.], [1., 0., 1.]],
        [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]],
    ] + [[[10., 0., 0.], [11., 0., 0.], [10., 1., 0.]]]*20)
    N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), len(A), axis=0)
    P = np.column_stack([rng.uniform(-1, 12, 200), rng.uniform(-1, 2, 200),
                         rng.uniform(-1, 1, 200)])
    cases["degenerate_faces"] = (A, N, P, None)

    A, N = tri_grid(10, 10)
    P = np.concatenate([np.column_stack([rng.uniform(0, 10, 500), rng.uniform(0, 10, 500),
                                         rng.uniform(-0.5, 0.5, 500)]),
                        rng.normal(scale=500., size=(500, 3)) + np.array([5000., 5000., 0.])])
    cases["far_fallback"] = (A, np.repeat(N[:, None, :], 3, axis=1), P, None)

    A = np.array([[[0., 0., 0.], [100., 0., 0.], [0., 100., 100.]],
                  [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
    N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), 2, axis=0)
    P = np.array([[0.2, 0.2, -0.1], [1e4, -1e4, 1e4]])
    cases["span_guard"] = (A, N, P, 100)
    return cases


def load_real_pairs(build_root):
    out = {}
    for cid in ("lamp", "goblet", "goblet_cavity"):
        path = Path(build_root) / cid / "preview" / "output" / cid / "mesh.json"
        if not path.exists():
            continue
        meshes, snaps = json.loads(path.read_text())
        meshes = {k: np.asarray(v) for k, v in meshes.items()}
        pairs = []
        for i in range(len(snaps)-1):
            if not snaps[i] or not snaps[i+1]:
                continue
            k0 = snaps[i][-1][0]; k1 = snaps[i+1][-1][0]
            if k0 == k1:
                continue
            a = meshes[k0]; b = meshes[k1]
            T = len(a)//3; V = len(b)//3
            if T and V:
                pairs.append((T*V, i, k0, k1))
        for rank, (_, i, k0, k1) in enumerate(sorted(pairs, reverse=True)[:2]):
            a = meshes[k0]; b = meshes[k1]
            A = a[:, :3].reshape(-1, 3, 3); N = a[:, 3:6].reshape(-1, 3, 3)
            P = b[:, :3]
            out[f"{cid}_pair{i}"] = (A, N, P, None, path)
    return out


def peak_mb(fn):
    gc.collect(); tracemalloc.start()
    try:
        out = fn()
        _, peak = tracemalloc.get_traced_memory()
        return peak/1e6, out
    finally:
        tracemalloc.stop()


def timed(fn, trials):
    times = []
    out = None
    for _ in range(trials):
        t0 = time.perf_counter(); out = fn(); times.append(time.perf_counter()-t0)
    return statistics.median(times), out


def run_case(name, A, N, P, divisions, args, source=None):
    T, V = len(A), len(P)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ref_time = None; ref_out = None
        if not args.skip_oracle:
            if T*V <= args.max_oracle_pairs:
                ref_time, ref_out = timed(lambda: reference_cage_surface(A, N, P), 1)
            else:
                ref_out = None
        proj_time, proj_out = timed(lambda: project_surface(A, N[:, 0], P), args.trials)
        stats = {}
        spatial_fn = (lambda: closest_cage_surface(A, N, P)) if divisions is None else \
                     (lambda: closest_cage_surface(A, N, P, divisions=divisions, stats=stats))
        if divisions is None:
            spatial_time, spatial_out = timed(lambda: closest_cage_surface(A, N, P, stats=stats), args.trials)
        else:
            spatial_time, spatial_out = timed(spatial_fn, args.trials)
    eq_project = (spatial_out[0].tobytes() == proj_out[0].tobytes() and
                  spatial_out[1].tobytes() == proj_out[1].tobytes())
    eq_oracle = None
    if ref_out is not None:
        eq_oracle = (spatial_out[0].tobytes() == ref_out[0].tobytes() and
                     spatial_out[1].tobytes() == ref_out[1].tobytes())
    # Peak memory in separate single calls (tracemalloc distorts timing).
    proj_mb, _ = peak_mb(lambda: project_surface(A, N[:, 0], P))
    spatial_mb, _ = peak_mb((lambda: closest_cage_surface(A, N, P)) if divisions is None else
                            (lambda: closest_cage_surface(A, N, P, divisions=divisions)))
    return {
        "name": name, "source": str(source) if source else "synthetic",
        "triangles": T, "points_total": V, "points_unique": stats.get("points_unique"),
        "divisions": divisions or 32, "mode": stats.get("mode"),
        "oracle_s": ref_time, "project_s": proj_time, "spatial_s": spatial_time,
        "speedup_vs_project": proj_time/spatial_time if spatial_time else None,
        "speedup_vs_oracle": (ref_time/spatial_time) if ref_time and spatial_time else None,
        "bytes_equal_project": eq_project, "bytes_equal_oracle": eq_oracle,
        "peak_mb_project": proj_mb, "peak_mb_spatial": spatial_mb,
        "index_build_s": stats.get("index_build_s"), "search_s": stats.get("search_s"),
        "candidate_tests": stats.get("candidate_tests"),
        "fallback_points": stats.get("fallback_points"),
        "fallback_tests": stats.get("fallback_tests"),
        "dense_triangles": stats.get("dense_triangles"),
        "max_candidates_per_triangle": stats.get("max_candidates_per_triangle"),
        "candidate_p50": stats.get("candidate_p50"), "candidate_p90": stats.get("candidate_p90"),
        "candidate_p99": stats.get("candidate_p99"),
        "occupied_cells": stats.get("occupied_cells"), "cell_entries": stats.get("cell_entries"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--skip-oracle", action="store_true")
    ap.add_argument("--max-oracle-pairs", type=int, default=50_000_000)
    ap.add_argument("--all-real", action="store_true")
    ap.add_argument("--build-root", default=str(ROOT / "build"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    cases = []
    for name, (A, N, P, div) in synthetic_cases().items():
        cases.append(run_case(name, A, N, P, div, args))
    real = load_real_pairs(args.build_root)
    for name, (A, N, P, div, source) in real.items():
        if not args.all_real and not name.endswith(tuple(f"pair{i}" for i in (31, 32, 33, 34, 35, 36, 43))):
            continue
        # Keep only top pair per course unless --all-real (load_real_pairs returns top 2).
        if not args.all_real and list(real).index(name) % 2 == 1:
            continue
        cases.append(run_case(name, A, N, P, div, args, source))
    for r in cases:
        print(f"{r['name']:<24} T={r['triangles']:<6} V={r['points_total']:<6} U={r['points_unique']!s:<6} "
              f"oracle={r['oracle_s'] if r['oracle_s'] is None else round(r['oracle_s'], 3)}s "
              f"project={r['project_s']:.3f}s spatial={r['spatial_s']:.3f}s "
              f"xProj={r['speedup_vs_project']:.2f} eqP={r['bytes_equal_project']} eqO={r['bytes_equal_oracle']} "
              f"idx={r['index_build_s']:.4f}s cand={r['candidate_tests']} p90={r['candidate_p90']} "
              f"far={r['fallback_points']} dense={r['dense_triangles']} "
              f"memMB={r['peak_mb_project']:.2f}/{r['peak_mb_spatial']:.2f} mode={r['mode']}")
        assert r["bytes_equal_project"], f"spatial differs from project on {r['name']}"
        if r["bytes_equal_oracle"] is False:
            raise AssertionError(f"spatial differs from oracle on {r['name']}")
    if args.json:
        out = Path(args.json); out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(cases, indent=2))
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
