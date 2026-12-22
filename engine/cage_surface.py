"""Exact closest point on the previous low-poly cage surface, pruned with a point grid.

The naive loop evaluated every target vertex against every triangle (O(U*T)).
Modifier snapshots made that a multi-second hotspot.  Target rows are first
deduplicated by exact bytes (preserving signed zero / NaN payload distinctions),
then bucketed into a uniform grid; each triangle only tests targets in cells
touching its two-cell-expanded AABB, and any target still at least one cell away
is finished by the full scan.  Ties keep the smallest triangle index.  The
reference loop is the differential oracle; byte parity is checked by tests.

Guards limit the fast path to safer numerical and workload conditions:
* NumPy's small matvec path rounds differently for a one-row batch than for the
  full target array.  Every evaluation batch is therefore padded to two rows
  when the caller supplied at least two targets, matching the reference loop's
  arithmetic in the validated NumPy path.
* If many targets lie far outside the cage grid (so the fallback would dominate),
  the function skips the grid and scans the retained unique batch instead.
* Nonfinite inputs and unsafe cell size/index arithmetic use the original full
  batch, not quantized positions or clipped coordinates.

The optional ``stats`` dict receives deterministic candidate/index counters and
wall-clock phases (``index_build_s``, ``search_s``, ``total_s``) plus ``mode``
(``spatial``, ``full_scan``, ``delegated`` or ``empty``) for profiling.
Candidate counts are logical unique rows, excluding the singleton padding.
"""
import time

import numpy as np

DIVISIONS = 32
# One cell for distance and one more for cell-boundary rounding.
HALO = 2
# Per-triangle cell span guard: a huge/skinny triangle spanning most of the grid
# would otherwise spend more time enumerating empty cells than projecting points.
SPAN_GUARD_CELLS = 4096


def _row_major_xyz(a):
    """Accept native float64 rows such as the strided XYZ view of mesh data."""
    return (a.dtype == np.dtype(np.float64) and a.strides[-1] == a.itemsize
            and all(outer >= inner * count
                    for outer, inner, count in zip(a.strides, a.strides[1:], a.shape[1:])))


def _unique_targets(pos):
    """Group only identical XYZ bytes; keep signed zeros and NaN payloads distinct."""
    if len(pos) < 2:
        return pos, None
    coords = np.ascontiguousarray(pos)
    keys = coords.view(np.dtype((np.void, coords.dtype.itemsize * 3))).ravel()
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    if len(first) == len(pos):
        return pos, None
    return coords[first], inverse


def _evaluate(A, nz, P, pts, tris, best, best_k, BP, BN, pad_single=False):
    # Copy / pad the evaluation rows once; ``pts`` never includes repeated targets
    # except this two-row padding, which keeps BLAS on the same rounding path as
    # the full-array reference loop.
    work = pts
    if pad_single and len(work) == 1:
        work = np.repeat(work, 2)
    Qp = P[work]
    for k in tris:
        a0, b, c = A[k]
        ab = b-a0; ac = c-a0
        ap = Qp-a0
        d1 = ab@ab; d2 = ab@ac; d3 = ac@ac; det = d1*d3-d2*d2
        r1 = ap@ab; r2 = ap@ac
        s = (d3*r1-d2*r2)/det; t = (d1*r2-d2*r1)/det
        q = a0+s[:, None]*ab+t[:, None]*ac
        d = np.where((s >= 0) & (t >= 0) & (s+t <= 1), np.linalg.norm(Qp-q, axis=1), 1e9); Q = q
        for S0, E0 in ((a0, b), (b, c), (c, a0)):
            dv = E0-S0; tt = np.clip(((Qp-S0)@dv)/(dv@dv), 0, 1)
            Qe = S0+tt[:, None]*dv; de = np.linalg.norm(Qp-Qe, axis=1)
            m = de < d; d = np.where(m, de, d); Q = np.where(m[:, None], Qe, Q)
        cur = best[work]
        m = (d < cur) | ((d == cur) & (d < 1e9) & (k < best_k[work]))
        if m.any():
            hit = work[m]
            BP[hit] = Q[m]; BN[hit] = nz[k]
            best[hit] = d[m]; best_k[hit] = k


def _project(A, nz, P, best, best_k, BP, BN, k, pts, dense_triangles):
    if dense_triangles is not None:
        dense_triangles.append(k)
    _evaluate(A, nz, P, pts, (k,), best, best_k, BP, BN)



def _delegate(A, N, P, stats, divisions, reason, t_start):
    try:
        from .cage_motion import _project_surface, project_surface
    except ImportError:
        from cage_motion import _project_surface, project_surface
    kernel = project_surface if reason == "layout" else _project_surface
    if stats is None:
        return kernel(A, N[:, 0], P)
    start = time.perf_counter()
    points, normals = kernel(A, N[:, 0], P)
    done = time.perf_counter()
    stats.update(
        triangles=len(A), points_total=len(P), points_unique=len(P),
        divisions=divisions, mode="delegated", fallback_reason=reason,
        occupied_cells=0, cell_entries=0, candidate_tests=len(A)*len(P),
        fallback_points=0, fallback_tests=0, dense_triangles=len(A),
        max_candidates_per_triangle=len(P), max_triangle_cells=0,
        cell_size=0.0, index_build_s=start-t_start, search_s=done-start, total_s=done-t_start,
        candidate_p50=len(P), candidate_p90=len(P), candidate_p99=len(P))
    return points, normals


def closest_cage_surface(A, N, P, divisions=DIVISIONS, stats=None):
    """Return closest points and face normals, with the full batch as oracle."""
    if divisions < 1:
        raise ValueError("divisions must be >= 1")
    timing = stats is not None
    t_start = time.perf_counter() if timing else 0.0
    A = np.asarray(A); N = np.asarray(N); P = np.asarray(P)
    if not all(_row_major_xyz(a) for a in (A, N, P)):
        # Other dtypes/layouts can select a different BLAS kernel; delegate to the
        # original batch-preserving oracle rather than guessing its rounding.
        return _delegate(A, N, P, stats, divisions, "layout", t_start)
    if not np.isfinite(A).all() or not np.isfinite(P).all():
        # A nonfinite row must not poison the grid for other, valid triangles.
        return _delegate(A, N, P, stats, divisions, "nonfinite", t_start)
    nz = N[:, 0]/np.maximum(np.linalg.norm(N[:, 0], axis=1, keepdims=True), 1e-9)
    points_total = len(P)
    triangles = len(A)
    # Work on exact-byte unique target rows, then expand back to the caller's row order.
    targets, inverse = _unique_targets(P)
    unique_count = len(targets)
    BP_u = np.zeros_like(targets); BN_u = np.zeros_like(targets)
    best = np.full(unique_count, 1e9); best_k = np.full(unique_count, triangles)
    counters = {
        "triangles": triangles,
        "points_total": points_total,
        "points_unique": unique_count,
        "divisions": divisions,
        "occupied_cells": 0,
        "cell_entries": 0,
        "candidate_tests": 0,
        "fallback_points": 0,
        "fallback_tests": 0,
        "dense_triangles": 0,
        "max_candidates_per_triangle": 0,
        "max_triangle_cells": 0,
        "cell_size": 0.0,
        "mode": "",
        "fallback_reason": None,
    }
    dense = []
    candidate_counts = [] if timing else None
    mode = "spatial"
    if triangles and unique_count:
        pad_single = points_total >= 2
        lo = A.reshape(-1, 3).min(0); hi = A.reshape(-1, 3).max(0)
        # Check the floating-point cell coordinates before converting to int64.
        # Keep one bit of headroom for the padded bounds and use Python integers
        # for the potentially much larger product of three cell spans.
        with np.errstate(over="ignore", invalid="ignore"):
            extent = float((hi-lo).max())
            cell_size = max(extent/divisions, 1e-6) if divisions <= 2**62 else 0.
            scaled = (targets-lo)/cell_size if 0. < cell_size < np.inf else None
        max_coord = max(float(np.abs(lo).max()), float(np.abs(hi).max()),
                        float(np.abs(targets).max()))
        resolution_slack = (16*np.finfo(np.float64).eps)*max_coord
        if (scaled is None or cell_size <= resolution_slack
                or not np.all(np.abs(scaled) < 2.**62)):
            return _delegate(A, N, P, stats, divisions, "unsafe_grid", t_start)
        # Cheap lower bound on the fallback population: targets whose distance to
        # the cage bounding box already exceeds one cell.  If too many would need
        # the full scan, skip the grid and run one exact full-batch pass.
        outside = np.maximum(np.maximum(lo-targets, 0.0), targets-hi)
        bbox_dist = np.linalg.norm(outside, axis=1)
        outside_far = int(np.count_nonzero(bbox_dist >= cell_size))
        if unique_count >= 16 and outside_far*4 >= unique_count:
            mode = "full_scan"
            counters["mode"] = mode
            counters["candidate_tests"] = unique_count*triangles
            counters["max_candidates_per_triangle"] = unique_count
            counters["dense_triangles"] = triangles
            counters["max_triangle_cells"] = 0
            counters["occupied_cells"] = 0
            counters["cell_entries"] = 0
            counters["cell_size"] = cell_size
            if candidate_counts is not None:
                candidate_counts.extend([unique_count]*triangles)
            index_done = time.perf_counter() if timing else 0.0
            all_pts = np.arange(unique_count, dtype=np.int64)
            _evaluate(A, nz, targets, all_pts, range(triangles), best, best_k,
                      BP_u, BN_u, pad_single=pad_single)
        else:
            counters["mode"] = mode
            def cells(points):
                return np.floor((points-lo)/cell_size).astype(np.int64)

            point_grid = {}
            point_cells = np.floor(scaled).astype(np.int64)
            for idx, cell in enumerate(map(tuple, point_cells.tolist())):
                point_grid.setdefault(cell, []).append(idx)
            tlo = cells(A.min(1)); thi = cells(A.max(1))
            index_done = time.perf_counter() if timing else 0.0
            pad = 2*HALO + 1
            for k in range(triangles):
                x0, y0, z0 = map(int, tlo[k]); x1, y1, z1 = map(int, thi[k])
                span = (x1-x0+pad)*(y1-y0+pad)*(z1-z0+pad)
                counters["max_triangle_cells"] = max(counters["max_triangle_cells"], int(span))
                if span >= SPAN_GUARD_CELLS:
                    pts = np.arange(unique_count, dtype=np.int64)
                    dense.append(k)
                    counters["dense_triangles"] += 1
                else:
                    pts_list = []
                    for x in range(x0-HALO, x1+HALO+1):
                        for y in range(y0-HALO, y1+HALO+1):
                            for z in range(z0-HALO, z1+HALO+1):
                                found = point_grid.get((x, y, z))
                                if found:
                                    pts_list.extend(found)
                    if not pts_list:
                        if candidate_counts is not None:
                            candidate_counts.append(0)
                        continue
                    pts = np.asarray(pts_list, dtype=np.int64)
                counters["candidate_tests"] += len(pts)
                counters["max_candidates_per_triangle"] = max(
                    counters["max_candidates_per_triangle"], len(pts))
                if candidate_counts is not None:
                    candidate_counts.append(len(pts))
                _evaluate(A, nz, targets, pts, (k,), best, best_k, BP_u, BN_u,
                          pad_single=pad_single)
            counters["occupied_cells"] = len(point_grid)
            counters["cell_entries"] = unique_count
            # Points still at or beyond one cell from the cage need the full scan.
            far = np.nonzero(best >= cell_size)[0]
            counters["fallback_points"] = len(far)
            counters["fallback_tests"] = len(far)*triangles
            counters["cell_size"] = cell_size
            if len(far):
                _evaluate(A, nz, targets, far, range(triangles), best, best_k,
                          BP_u, BN_u, pad_single=pad_single)
    else:
        index_done = time.perf_counter() if timing else 0.0
        counters["mode"] = "empty"
    if inverse is None:
        BP, BN = BP_u, BN_u
    else:
        BP = np.zeros_like(P); BN = np.zeros_like(P)
        BP[:] = BP_u[inverse]; BN[:] = BN_u[inverse]
    if stats is not None:
        t_done = time.perf_counter()
        stats.update(counters)
        stats["index_build_s"] = index_done - t_start
        stats["search_s"] = t_done - index_done
        stats["total_s"] = t_done - t_start
        if candidate_counts:
            ordered = sorted(candidate_counts)
            def q(p):
                return int(ordered[min(len(ordered)-1, max(0, int(round(p*(len(ordered)-1)))))])
            stats["candidate_p50"] = q(.50)
            stats["candidate_p90"] = q(.90)
            stats["candidate_p99"] = q(.99)
        else:
            stats["candidate_p50"] = stats["candidate_p90"] = stats["candidate_p99"] = 0
    return BP, BN
