"""Shared vessel geometry pipeline (L2 structure + vessel probes, Blender-free).

Every function here works on plain Python vertex / polygon arrays.  Course
probes only convert the evaluated Blender mesh to arrays (and keep their
course control-cage / semantic checks in L3); both the formal FILL goblet and
the cavity build feed the *same* ruler:
  * inner/outer/rim partition by top-ray seed + connected flood fill,
  * face-centre, normal-ray and exact triangle-triangle wall measurements,
  * closed boundary loop validation + single cap + signed volume,
  * independent vertical-ray grid integration with multi-resolution convergence.

No course names or course parameters live in this module.
"""
import math
import time
from collections import deque

from engine import geometry_math as gm
from engine import geometry_structure as gs


# --------------------------------------------------------------- conversion

def face_metrics(vertices, faces):
    """Area-weighted normals and area centroids for polygon faces."""
    normals, centroids, areas = [], [], []
    for f in faces:
        pts = [vertices[i] for i in f]
        c = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
        # Newell normal (robust for polygons; magnitude = 2 * area).
        nx = ny = nz = 0.0
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        normals.append((nx / ln, ny / ln, nz / ln) if ln > 1e-18 else (0.0, 0.0, 0.0))
        centroids.append(tuple(c))
        areas.append(0.5 * ln)
    return normals, centroids, areas


def triangulate(vertices, faces, ids=None):
    """Fan-triangulate polygons; returns (triangles, triangle_to_original_face)."""
    ids = list(range(len(faces))) if ids is None else list(ids)
    tris, owner = [], []
    for fi in ids:
        f = faces[fi]
        if len(f) < 3:
            continue
        p0 = vertices[f[0]]
        for k in range(1, len(f) - 1):
            tris.append((p0, vertices[f[k]], vertices[f[k + 1]]))
            owner.append(fi)
    return tris, owner


# ------------------------------------------------------------- classification

def classify_vessel(vertices, faces, mouth_dir=(0.0, 0.0, 1.0), rim_band_m=None,
                    band_frac=0.02, rim_nz=0.35, seed_face=None,
                    ray_origin=None, rim_band_abs_min=0.015,
                    rim_faces=None, seed_reject=None, method_note=None,
                    mode="auto"):
    """Partition faces into cavity / rim lip / outer skin by connectivity.

    Default (v1) rule: the cavity starts at the face hit by a centre ray along
    -mouth_dir and floods over shared edges while refusing to enter faces in
    the mouth band whose normal points along the mouth axis.  All thresholds
    and optional precomputed ``rim_faces`` are parameters so course-agnostic
    callers and structural experiments share the identical flood-fill code.
    """
    axis = _normalize(mouth_dir)
    if mode == "visibility":
        return classify_vessel_visibility(vertices, faces, mouth_dir=axis)
    normals, centroids, _areas = face_metrics(vertices, faces)
    # A globally inside-out but otherwise consistent shell keeps the same
    # connectivity; flip only the normal signs used for the rim band so the
    # top-cap rejection behaves identically.  Bad (mixed) winding is rejected
    # by the static topology contract downstream, not hidden here.
    source_flipped = False
    try:
        if gs.signed_volume(vertices, faces) < 0 and gs.orientation_consistent(faces):
            normals = [(-x, -y, -z) for x, y, z in normals]
            source_flipped = True
    except Exception:
        pass
    along = [gm._dot(c, axis) for c in centroids]
    along_max = max(along) if along else 0.0
    along_min = min(along) if along else 0.0
    height = along_max - along_min
    band_h = rim_band_m if rim_band_m is not None else max(rim_band_abs_min, band_frac * height)

    if rim_faces is None:
        rim = {i for i in range(len(faces))
               if along[i] > along_max - band_h and gm._dot(normals[i], axis) > rim_nz}
    else:
        rim = set(rim_faces)
    all_ids = set(range(len(faces)))

    if seed_face is None:
        if ray_origin is None:
            # Centre of the AABB in the plane perpendicular to the axis, above top.
            lo = [min(v[k] for v in vertices) for k in range(3)]
            hi = [max(v[k] for v in vertices) for k in range(3)]
            centre = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
            # Push to the far end along the axis and extend beyond the bbox.
            t = gm._dot(centre, axis)
            base = gm._sub(centre, gm._mul(axis, t))
            span = max(gm._len(gm._sub(hi, lo)), 1.0)
            ray_origin = gm._add(gm._add(base, gm._mul(axis, along_max + span + 0.5)),
                                 gm._mul(axis, 0.0))
        tris, owner = triangulate(vertices, faces)
        bvh = gm.TriangleBVH(tris)
        hit = bvh.ray_cast(ray_origin, gm._mul(axis, -1.0), 1e12)
        if hit is None:
            return {"inner": set(), "rim": rim, "outer": set(all_ids),
                    "floor_index": None, "floor_hit": None,
                    "reason": "top ray missed", "rim_band_m": band_h,
                    "axis": axis}
        dist, loc, tri_i = hit
        seed_face = owner[tri_i]
        hit_along = gm._dot(loc, axis)
    else:
        loc = centroids[seed_face] if seed_face < len(centroids) else None
        hit_along = along[seed_face] if seed_face < len(along) else None

    rejected = seed_face in rim or (hit_along is not None and hit_along > along_max - 2 * band_h)
    if seed_reject is not None:
        rejected = bool(seed_reject)
    if rejected:
        return {"inner": set(), "rim": rim, "outer": set(all_ids),
                "floor_index": seed_face, "floor_hit": loc,
                "reason": "top ray hit top cap/rim; no cavity",
                "rim_band_m": band_h, "axis": axis, "source_flipped": source_flipped}

    inner, _blocked = gs.flood_region(faces, seed_face, stop_faces=rim)
    outer = all_ids - inner - rim
    out = {"inner": inner, "rim": rim, "outer": outer,
           "floor_index": seed_face, "floor_hit": loc, "reason": None,
           "rim_band_m": band_h, "axis": axis, "source_flipped": source_flipped,
           "method": method_note or "connected flood from mouth-axis ray, stop at mouth band"}
    if mode == "auto" and not _partition_ok(vertices, faces, out):
        out["band_valid"] = False
        candidates = [axis]
        pca = principal_axis(vertices)
        if gm._dist(pca, axis) > 1e-3 and gm._dist(pca, gm._mul(axis, -1.0)) > 1e-3:
            candidates.append(pca)
        best = None
        for cand in candidates:
            vis = classify_vessel_visibility(vertices, faces, mouth_dir=cand)
            if _partition_ok(vertices, faces, vis):
                score = (len(vis["inner"]), -len(vis["rim"]))
                if best is None or score > best[0]:
                    best = (score, vis)
        if best is not None:
            res = dict(best[1])
            res.update({"fallback_from": "band",
                        "band_partition": {"inner": len(inner), "rim": len(rim),
                                           "outer": len(outer)},
                        "source_flipped": source_flipped})
            return res
        out["fallback_failed"] = True
        out["fallback_note"] = "band partition invalid and visibility fallback found no valid split"
    out.setdefault("band_valid", True)
    return out


def _normalize(v):
    ln = math.sqrt(sum(x * x for x in v))
    if ln <= 1e-15:
        return (0.0, 0.0, 1.0)
    return tuple(x / ln for x in v)


def subset_components(faces, ids):
    """Connected components (shared edges) of a face-id subset, in original ids."""
    ids = sorted(ids)
    if not ids:
        return []
    sub = [faces[i] for i in ids]
    count, labels = gs.face_components(sub)
    out = [[] for _ in range(count)]
    for k, lab in enumerate(labels):
        out[lab].append(ids[k])
    return out


def boundary_loop_info(vertices, faces, ids):
    """Boundary-loop summary for a face subset (used for the mouth loop)."""
    ids = sorted(ids)
    if not ids:
        return {"boundary_edges": 0, "loops": [], "loop_count": 0, "all_closed": True}
    sub = [list(faces[i]) for i in ids]
    # Count boundary edges over the subset directly (vertex indices may have gaps).
    edges = {}
    for f in sub:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            edges[(a, b)] = edges.get((a, b), 0) + 1
    boundary_pairs = set()
    for (a, b), n in edges.items():
        if n == 1 and edges.get((b, a), 0) == 0:
            boundary_pairs.add((a, b))
    loops = gs.boundary_loops(len(vertices), sub)
    detail = [{"edges": q["edges"], "closed": q["closed"]} for q in loops]
    return {"boundary_edges": len(boundary_pairs), "loops": detail,
            "loop_count": len(detail), "all_closed": all(q["closed"] for q in detail)}


# ------------------------------------------------------------- wall metrics

def _quantile(values, q):
    if not values:
        return None
    return values[min(len(values) - 1, int(q * (len(values) - 1)))]


def radial_wall_rows(vertices, faces, inner_ids, outer_ids, zs, x_start=3.0):
    """Horizontal radial wall thickness at given world-z heights."""
    outer_tris, _ = triangulate(vertices, faces, outer_ids)
    inner_tris, _ = triangulate(vertices, faces, inner_ids)
    obvh = gm.TriangleBVH(outer_tris) if outer_tris else None
    ibvh = gm.TriangleBVH(inner_tris) if inner_tris else None
    rows = []
    d = (-1.0, 0.0, 0.0)
    for z in zs:
        if obvh is None:
            rows.append({"z": round(z, 4), "outer_r": None, "inner_r": None, "thickness": None})
            continue
        oh = obvh.ray_cast((x_start, 0.0, z), d, 100.0)
        if oh is None:
            rows.append({"z": round(z, 4), "outer_r": None, "inner_r": None, "thickness": None})
            continue
        outer_r = oh[1][0]
        ih = ibvh.ray_cast((outer_r - 1e-4, 0.0, z), d, 100.0) if ibvh is not None else None
        ir = None if ih is None or ih[1][0] <= 0 else ih[1][0]
        rows.append({"z": round(z, 4), "outer_r": round(outer_r, 5),
                     "inner_r": None if ir is None else round(ir, 5),
                     "thickness": None if ir is None else round(outer_r - ir, 5)})
    return rows


def wall_metrics(vertices, faces, inner_ids, outer_ids, wall_rays=True):
    """Sampled, normal-ray and exact triangle-triangle wall measurements."""
    inner_ids, outer_ids = sorted(inner_ids), sorted(outer_ids)
    if not inner_ids or not outer_ids:
        return {"inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
                "face_center_nearest": None, "normal_ray": None, "true_min": None}
    normals, centroids, _ = face_metrics(vertices, faces)
    outer_tris, outer_owner = triangulate(vertices, faces, outer_ids)
    obvh = gm.TriangleBVH(outer_tris)

    sampled = None
    for i in inner_ids:
        p = centroids[i]
        res = obvh.nearest_point(p)
        if res is not None and (sampled is None or res[0] < sampled[0]):
            sampled = (res[0], p, res[1])
    face_center = None if sampled is None else {
        "distance": round(sampled[0], 5),
        "inner_point": [round(x, 4) for x in sampled[1]],
        "outer_point": [round(x, 4) for x in sampled[2]],
        "method": "inner face centres -> nearest point on outer polygons",
    }

    nr = {"samples": 0, "misses": 0, "min_m": None, "p10_m": None,
          "median_m": None, "p90_m": None,
          "method": "ray from inner face centre along -normal to outer skin"}
    if wall_rays:
        vals, misses = [], 0
        for i in inner_ids:
            p, n = centroids[i], normals[i]
            o = gm._sub(p, gm._mul(n, 1e-5))
            h = obvh.ray_cast(o, gm._mul(n, -1.0), 2.0)
            if h is None:
                misses += 1
            else:
                vals.append(h[0] + 1e-5)
        vals.sort()
        nr = {"samples": len(vals), "misses": misses,
              "min_m": None if not vals else round(vals[0], 5),
              "p10_m": None if not vals else round(_quantile(vals, 0.10), 5),
              "median_m": None if not vals else round(_quantile(vals, 0.50), 5),
              "p90_m": None if not vals else round(_quantile(vals, 0.90), 5),
              "method": "ray from inner face centre along -normal to outer skin"}

    exact = None
    if sampled is not None:
        upper = sampled[0]
        inner_tris, inner_owner = triangulate(vertices, faces, inner_ids)
        # Tighten the branch-and-bound upper bound with triangle centre samples.
        for tri in inner_tris:
            c = gm._mul(gm._add(gm._add(tri[0], tri[1]), tri[2]), 1.0 / 3.0)
            res = obvh.nearest_point(c)
            if res is not None and res[0] < upper:
                upper = res[0]
        pair = gm.closest_triangle_pair(inner_tris, outer_tris,
                                        upper_bound=upper * (1.0 + 1e-9) + 1e-9)
        if pair is not None:
            # Recover owner face ids from the BVH triangle indices.
            # closest_triangle_pair does not expose indices, so match centroids.
            def owner_of(pt, tris, owners):
                best_i = min(range(len(tris)), key=lambda k: gm._len2(
                    gm._sub(gm._mul(gm._add(gm._add(tris[k][0], tris[k][1]), tris[k][2]),
                                    1.0 / 3.0), pt)))
                return owners[best_i]
            # Report distance/points from exact pair; owners are best-effort.
            efi = None
            efo = None
            if pair["point_a"] is not None:
                efi = min(inner_ids, key=lambda fi: min(
                    gm._len2(gm._sub(vertices[v], pair["point_a"])) for v in faces[fi]))
                efo = min(outer_ids, key=lambda fi: min(
                    gm._len2(gm._sub(vertices[v], pair["point_b"])) for v in faces[fi]))
            exact = {
                "distance": round(pair["distance"], 5),
                "inner_point": [round(x, 4) for x in pair["point_a"]],
                "outer_point": [round(x, 4) for x in pair["point_b"]],
                "inner_face": efi, "outer_face": efo,
                "kind": pair["kind"],
                "candidates": pair["candidates"],
                "triangles_a": pair["triangles_a"], "triangles_b": pair["triangles_b"],
                "method": "exact triangle-triangle (vertex-face + edge-edge + intersection)"
            }
    return {"inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
            "face_center_nearest": face_center, "normal_ray": nr, "true_min": exact}


# ------------------------------------------------------------ cavity volume

class VerticalRayIntegrator:
    """Vertical ray chord integration accelerated by a uniform XY cell grid."""

    def __init__(self, vertices, faces, bin_grid=128):
        tris, _ = triangulate(vertices, faces)
        self.tris = []
        filt = []
        xs, ys, zs = [], [], []
        for tri in tris:
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = tri
            det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(det) < 1e-18:
                continue  # vertical face never crosses a vertical ray cleanly
            filt.append((tri, det))
            xs += [ax, bx, cx]; ys += [ay, by, cy]; zs += [az, bz, cz]
        self.bounds = (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
        self.tris = [t for t, _ in filt]
        self.dets = [d for _, d in filt]
        self.bin_n = bin_grid
        x0, x1, y0, y1, _z0, _z1 = self.bounds
        self.x0, self.y0 = x0, y0
        self.dx = (x1 - x0) / bin_grid if x1 > x0 else 1e-9
        self.dy = (y1 - y0) / bin_grid if y1 > y0 else 1e-9
        self.cells = {}
        for ti, tri in enumerate(self.tris):
            tx0 = min(p[0] for p in tri); tx1 = max(p[0] for p in tri)
            ty0 = min(p[1] for p in tri); ty1 = max(p[1] for p in tri)
            ix0 = max(0, int((tx0 - x0) / self.dx - 1e-9))
            ix1 = min(bin_grid - 1, int((tx1 - x0) / self.dx + 1e-9))
            iy0 = max(0, int((ty0 - y0) / self.dy - 1e-9))
            iy1 = min(bin_grid - 1, int((ty1 - y0) / self.dy + 1e-9))
            for ix in range(ix0, ix1 + 1):
                for iy in range(iy0, iy1 + 1):
                    self.cells.setdefault((ix, iy), []).append(ti)

    def hits(self, x, y):
        ix = int((x - self.x0) / self.dx)
        iy = int((y - self.y0) / self.dy)
        zs = []
        for ti in self.cells.get((ix, iy), ()):
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = self.tris[ti]
            det = self.dets[ti]
            u = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / det
            v = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / det
            if u < -1e-9 or v < -1e-9 or u + v > 1.0 + 1e-9:
                continue
            zs.append(az + (bz - az) * u + (cz - az) * v)
        if not zs:
            return zs
        zs.sort(reverse=True)
        out = [zs[0]]
        for z in zs[1:]:
            if abs(z - out[-1]) > 1e-7:
                out.append(z)
        return out

    def chord_length(self, x, y):
        zs = self.hits(x, y)
        if len(zs) < 2:
            return 0.0
        return sum(zs[k] - zs[k + 1] for k in range(0, len(zs) - 1, 2))

    def volume_adaptive(self, base=16, max_depth=3, tol=0.02, max_samples=20000):
        """Adaptive quadtree integration of the vertical chord field.

        Each cell samples its centre and four corners.  Cells whose sample
        spread indicates a boundary/curved transition above ``tol`` relative
        to their local volume are split; flat interior and empty exterior cells
        stop at the base level.  Sample values are cached by coordinate so
        sibling cells share corners.  At the maximum depth the 5-point average
        is used instead of a single midpoint, which removes the staircase bias
        at curved walls without refining the whole domain uniformly.
        """
        x0, x1, y0, y1, _z0, _z1 = self.bounds
        width, depth = x1 - x0, y1 - y0
        step0 = max(width / base, depth / base, 1e-9)
        nx = max(1, int(math.ceil(width / step0)))
        ny = max(1, int(math.ceil(depth / step0)))
        stack = [(x0 + i * step0, y0 + j * step0,
                  x0 + (i + 1) * step0, y0 + (j + 1) * step0, 0)
                 for i in range(nx) for j in range(ny)]
        cache = {}
        ledger = {"samples": 0, "lookups": 0}

        def sample(x, y):
            key = (x, y)
            ledger["lookups"] += 1
            v = cache.get(key)
            if v is None:
                v = self.chord_length(x, y)
                cache[key] = v
                ledger["samples"] += 1
            return v

        total = 0.0
        error_est = 0.0
        leaves = 0
        refined = 0
        max_depth_used = 0
        budget_hit = False
        while stack:
            ax, ay, bx, by, d = stack.pop()
            cx, cy = (ax + bx) * 0.5, (ay + by) * 0.5
            area = (bx - ax) * (by - ay)
            vals = (sample(cx, cy), sample(ax, ay), sample(bx, ay),
                    sample(ax, by), sample(bx, by))
            lo, hi = min(vals), max(vals)
            avg = sum(vals) / 5.0
            err_bound = (hi - lo) * area
            can_refine = (d < max_depth and
                          ledger["samples"] + 3 <= max_samples)
            if can_refine and err_bound > tol * max(avg * area, 1e-12):
                refined += 1
                max_depth_used = max(max_depth_used, d + 1)
                stack.extend([(ax, ay, cx, cy, d + 1),
                              (cx, ay, bx, cy, d + 1),
                              (ax, cy, cx, by, d + 1),
                              (cx, cy, bx, by, d + 1)])
            else:
                if d < max_depth and not can_refine:
                    budget_hit = True
                total += avg * area
                error_est += err_bound
                leaves += 1
        return {"volume_m3": total, "samples": ledger["samples"],
                "lookups": ledger["lookups"], "leaves": leaves,
                "refined_cells": refined, "max_depth": max_depth_used,
                "budget_hit": budget_hit,
                "error_estimate_m3": error_est,
                "params": {"base": base, "max_depth": max_depth,
                           "tol": tol, "max_samples": max_samples}}

    def volume(self, n):
        x0, x1, y0, y1, z0, z1 = self.bounds
        width, depth = x1 - x0, y1 - y0
        # Same cell footprint rule as the original probe: square cells sized by
        # the larger horizontal extent, ceil columns on the smaller extent.
        step = max(width / n, depth / n, 1e-9)
        nx = max(1, int(math.ceil(width / step)))
        ny = max(1, int(math.ceil(depth / step)))
        total, cells = 0.0, 0
        for i in range(nx):
            x = x0 + (i + 0.5) * step
            for j in range(ny):
                y = y0 + (j + 0.5) * step
                zs = self.hits(x, y)
                if len(zs) >= 2:
                    total += sum(zs[k] - zs[k + 1] for k in range(0, len(zs) - 1, 2)) * step * step
                    cells += 1
        return total, cells


def grid_volume(vertices, faces, n):
    return VerticalRayIntegrator(vertices, faces).volume(n)


def adaptive_volume(vertices, faces, base=16, max_depth=3, tol=0.02,
                    max_samples=20000, bin_grid=128):
    """Adaptive vertical chord integration; returns the same ledger as volume."""
    integ = VerticalRayIntegrator(vertices, faces, bin_grid=bin_grid)
    t0 = time.perf_counter()
    res = integ.volume_adaptive(base=base, max_depth=max_depth, tol=tol,
                                max_samples=max_samples)
    res["seconds"] = round(time.perf_counter() - t0, 4)
    return res


def cavity_metrics(vertices, faces, inner_ids, grid_sizes=(32, 64, 96, 192),
                   primary_grid=96, run_crosscheck=True):
    """Validate, cap and measure the cavity; returns schema-2 cavity dict."""
    inner_ids = sorted(inner_ids)
    if not inner_ids:
        return {"volume_m3": None, "liters": None,
                "pre_cap": {"faces": 0, "failed_faces": 0},
                "post_cap": {"closed": False}, "crosscheck_grid": {},
                "multi_resolution": []}
    sub = [list(faces[i]) for i in inner_ids]
    loops = boundary_loop_info(vertices, faces, inner_ids)
    base = {
        "pre_cap": {"faces": len(sub), "boundary_edges": loops["boundary_edges"],
                    "boundary_loops": loops["loop_count"], "failed_faces": 0},
    }
    try:
        res = gs.cap_and_measure(vertices, sub, expected_loops=1, min_loop_edges=32,
                                 force_positive=True)
    except ValueError as exc:
        return {**base, "cap_faces_added": 0,
                "post_cap": {"closed": False, "components": None,
                             "orientation_consistent": False, "reason": str(exc)},
                "signed_volume_raw": None, "normals_flipped": False,
                "volume_m3": None, "liters": None, "crosscheck_grid": {},
                "multi_resolution": [],
                "method": "connected cavity faces + single mouth cap; signed mesh volume"}
    volume = res["volume_m3"]
    capped = res["faces"]
    post = res["post_cap"]
    cross = {"grid": primary_grid, "cells": 0, "volume_m3": None,
             "relative_diff": None, "method": "vertical ray chord integration"}
    multi = []
    if run_crosscheck and volume:
        integrator = VerticalRayIntegrator(vertices, capped, bin_grid=128)
        for g in sorted(set(grid_sizes) | {primary_grid}):
            t0 = time.perf_counter()
            gv, cells = integrator.volume(int(g))
            rel = None if not volume else abs(gv - volume) / volume
            multi.append({"grid": int(g), "cells": cells,
                          "volume_m3": round(gv, 6),
                          "relative_diff": None if rel is None else round(rel, 6),
                          "seconds": round(time.perf_counter() - t0, 4)})
            if int(g) == int(primary_grid):
                cross = {"grid": int(g), "cells": cells,
                         "volume_m3": round(gv, 5),
                         "relative_diff": None if rel is None else round(rel, 5),
                         "seconds": round(time.perf_counter() - t0, 4),
                         "method": "vertical ray chord integration"}
    inner_vertices = sorted({v for f in sub for v in f})
    max_r = max((math.hypot(vertices[v][0], vertices[v][1]) for v in inner_vertices), default=0.0)
    mesh_vol = volume
    conv = None
    if multi:
        conv = {
            "primary_grid": int(primary_grid),
            "mesh_volume_m3": round(mesh_vol, 6),
            "max_rel_diff": max(q["relative_diff"] for q in multi),
            "primary_rel_diff": next((q["relative_diff"] for q in multi
                                      if q["grid"] == int(primary_grid)), None),
            "resolutions": [q["grid"] for q in multi],
            "all_below_2pct": all(q["relative_diff"] <= 0.02 for q in multi),
        }
    out = {
        "pre_cap": res["pre_cap"], "cap_faces_added": res["cap_faces_added"],
        "post_cap": post,
        "signed_volume_raw": round(res["signed_volume_raw"], 6),
        "normals_flipped": res["normals_flipped"],
        "volume_m3": round(volume, 5),
        "liters": round(volume * 1000, 2),
        "method": "connected cavity faces + single mouth cap; signed mesh volume",
        "crosscheck_grid": cross,
        "multi_resolution": multi,
        "convergence": conv,
        "max_radius_projected": round(max_r, 4),
    }
    return out

# ------------------------------------------------------ control cage loops

def _connected(nodes, edges):
    if not nodes:
        return False
    adj = {n: [] for n in nodes}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    seen = {nodes[0]}
    stack = [nodes[0]]
    while stack:
        u = stack.pop()
        for w in adj[u]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    return len(seen) == len(nodes)


class _CagePoint:
    __slots__ = ("x", "y", "z")
    def __init__(self, p):
        self.x, self.y, self.z = p[0], p[1], p[2]


def control_cage_loops(vertices, edges):
    """Extract topological vertex rings from a pre-modifier control cage.

    Vertices are grouped into z levels with a tight tolerance (1 mm), then
    same-level edges connecting equal-radius vertices (ring edges, not rim
    spokes) form connected components. Each component is checked as a closed
    cycle with uniform radial/angular spacing, then rings are ordered along the
    cage adjacency graph rather than by z sorting alone.
    """
    verts = [_CagePoint(v) for v in vertices]
    mesh_edges = list(edges)
    if not verts:
        return {"loops": [], "order": [], "graph_is_path": False, "graph_connected": False}
    order = sorted(range(len(verts)), key=lambda i: verts[i].z)
    z_level = {}
    level = 0
    ref = verts[order[0]].z
    for i in order:
        if verts[i].z - ref > 0.001:
            level += 1
            ref = verts[i].z
        z_level[i] = level
    groups = {}
    for i in range(len(verts)):
        groups.setdefault((z_level[i], round(math.hypot(verts[i].x, verts[i].y), 3)), []).append(i)
    v_group = {i: g for g, ids in groups.items() for i in ids}
    ring_edges = {g: [] for g in groups}
    all_edges = []
    for a, b in mesh_edges:
        all_edges.append((a, b))
        ga, gb = v_group[a], v_group[b]
        if ga == gb:
            ring_edges[ga].append((a, b))
    v_loop = {}
    loops = []
    for g, ids in sorted(groups.items()):
        edges = ring_edges[g]
        adj = {i: [] for i in ids}
        for a, b in edges:
            adj[a].append(b)
            adj[b].append(a)
        seen, comps = set(), []
        for i in ids:
            if i in seen:
                continue
            stack, comp = [i], []
            seen.add(i)
            while stack:
                u = stack.pop()
                comp.append(u)
                for w in adj[u]:
                    if w not in seen:
                        seen.add(w)
                        stack.append(w)
            comps.append(comp)
        for comp in comps:
            comp_set = set(comp)
            ec = [(a, b) for a, b in edges if a in comp_set and b in comp_set]
            deg = {i: len(adj[i]) for i in comp}
            closed_cycle = (len(ec) == len(comp) and len(comp) >= 4
                            and all(d == 2 for d in deg.values())
                            and _connected(comp, ec))
            rs = [math.hypot(verts[i].x, verts[i].y) for i in comp]
            zs = [verts[i].z for i in comp]
            angles = sorted(math.atan2(verts[i].y, verts[i].x) % (2 * math.pi) for i in comp)
            gaps = [angles[k + 1] - angles[k] for k in range(len(angles) - 1)]
            gaps.append(angles[0] + 2 * math.pi - angles[-1])
            rmean = sum(rs) / len(rs)
            rvar = sum((r - rmean) ** 2 for r in rs) / len(rs)
            lid = len(loops)
            for i in comp:
                v_loop[i] = lid
            loops.append({
                "id": lid, "z": round(sum(zs) / len(zs), 4),
                "r_mean": round(rmean, 4), "r_min": round(min(rs), 4),
                "r_max": round(max(rs), 4), "vertices": len(comp),
                "edges": len(ec), "closed_cycle": closed_cycle,
                "radial_std": round(math.sqrt(rvar), 6),
                "radial_rel_std": round(math.sqrt(rvar) / rmean, 5) if rmean else None,
                "max_angle_gap_deg": round(math.degrees(max(gaps)), 2),
                "angular_uniform": max(gaps) <= 1.35 * (2 * math.pi / len(comp)) + 1e-3,
            })
    adj_loops = {q["id"]: set() for q in loops}
    for a, b in all_edges:
        la, lb = v_loop.get(a), v_loop.get(b)
        if la is not None and lb is not None and la != lb:
            adj_loops[la].add(lb)
            adj_loops[lb].add(la)
    deg = {k: len(v) for k, v in adj_loops.items()}
    graph_connected = len(loops) > 0 and _connected(list(adj_loops), [
        (a, b) for a, nb in adj_loops.items() for b in nb])
    is_path = (graph_connected and sum(1 for d in deg.values() if d == 1) == 2
               and all(d in (1, 2) for d in deg.values()))
    if is_path:
        start = min((k for k, d in deg.items() if d == 1),
                    key=lambda k: (loops[k]["z"], loops[k]["r_max"]))
        order, prev = [start], None
        cur = start
        while True:
            nxt = [x for x in adj_loops[cur] if x != prev]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            order.append(cur)
    else:
        start = min(range(len(loops)), key=lambda k: (loops[k]["z"], loops[k]["r_max"]))
        order, seen = [], set()
        dq = deque([start])
        while dq:
            cur = dq.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            order.append(cur)
            for nb in sorted(adj_loops[cur]):
                if nb not in seen:
                    dq.append(nb)
        for k in range(len(loops)):
            if k not in seen:
                order.append(k)
    for pos, lid in enumerate(order):
        loops[lid]["order_index"] = pos
    return {"loops": loops, "order": order, "graph_is_path": is_path,
            "graph_connected": graph_connected}




def _axis_origin(vertices, axis):
    """Point on the vessel's central axis: bbox centre projected onto the axis line."""
    if not vertices:
        return (0.0, 0.0, 0.0)
    lo = [min(v[k] for v in vertices) for k in range(3)]
    hi = [max(v[k] for v in vertices) for k in range(3)]
    centre = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
    t = gm._dot(centre, axis)
    return gm._mul(axis, t)


def principal_axis(vertices):
    """Largest-index principal direction from the vertex covariance (power iteration)."""
    n = len(vertices)
    if n < 3:
        return (0.0, 0.0, 1.0)
    c = [sum(p[k] for p in vertices) / n for k in range(3)]
    cov = [[0.0] * 3 for _ in range(3)]
    for p in vertices:
        d = [p[k] - c[k] for k in range(3)]
        for i in range(3):
            for j in range(3):
                cov[i][j] += d[i] * d[j]
    x = [0.3, 0.2, 1.0]
    for _ in range(80):
        y = [sum(cov[i][j] * x[j] for j in range(3)) for i in range(3)]
        ln = math.sqrt(sum(v * v for v in y))
        if ln <= 1e-18:
            return (0.0, 0.0, 1.0)
        x = [v / ln for v in y]
    if x[2] < 0:
        x = [-v for v in x]
    return _normalize(x)


def _partition_ok(vertices, faces, part):
    if part.get("reason"):
        return False
    inner, rim, outer = part.get("inner") or set(), part.get("rim") or set(), part.get("outer") or set()
    if not inner or not outer or not rim:
        return False
    if len(gs.boundary_loops(len(vertices), [list(faces[i]) for i in sorted(inner)])) != 1:
        return False
    info = boundary_loop_info(vertices, faces, sorted(inner))
    if info["loop_count"] != 1 or not info["all_closed"]:
        return False
    inner_edges = set()
    for fi in inner:
        f = faces[fi]
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            inner_edges.add((a, b) if a < b else (b, a))
    for fi in outer:
        f = faces[fi]
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            if ((a, b) if a < b else (b, a)) in inner_edges:
                return False
    return True


# --------------------------------------------- threshold-free rim experiment

def _orthonormal_basis(axis):
    ref = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = gm._cross(axis, ref)
    u = _normalize(u)
    v = _normalize(gm._cross(axis, u))
    return u, v


def classify_vessel_visibility(vertices, faces, mouth_dir=(0.0, 0.0, 1.0),
                               axis_origin=None, interior_point=None,
                               exterior_ring=8, radial_scale=2.5,
                               axial_margin=0.15, interior_margin=0.2):
    """Rim/inner/outer split from visibility instead of a height/normal band.

    Inner faces are visible from an interior viewpoint on the mouth axis; rim
    faces are additionally visible from an exterior ring around the vessel;
    every remaining face is outer.  No fixed height band or normal.z threshold
    is used, so slanted / rolled / non-axisymmetric mouths can be tested.
    """
    axis = _normalize(mouth_dir)
    if axis_origin is None:
        axis_origin = _axis_origin(vertices, axis)
    normals, centroids, _ = face_metrics(vertices, faces)
    along = [gm._dot(gm._sub(c, axis_origin), axis) for c in centroids]
    along_max, along_min = (max(along), min(along)) if along else (0.0, 0.0)
    height = max(along_max - along_min, 1e-6)
    tris, owner = triangulate(vertices, faces)
    bvh = gm.TriangleBVH(tris)

    # A virtual inspection camera above the mouth centre looks down through the
    # opening: it sees the inner wall, floor and lip, while lateral exterior
    # viewpoints see outer wall, bottom and lip.  The overlap is the rim band;
    # no fixed height band or normal.z threshold is used.
    if interior_point is None:
        interior_point = gm._add(axis_origin,
                                 gm._mul(axis, along_max + interior_margin * height))

    rmax = max((gm._len(gm._sub(gm._sub(v, axis_origin),
                                gm._mul(axis, gm._dot(gm._sub(v, axis_origin), axis))))
                for v in vertices), default=1.0)
    rmax = max(rmax, 1e-6)
    u, v = _orthonormal_basis(axis)
    # Exterior ring: placed high and far enough outside that the mouth opening
    # is occluded by the rim/outer wall, so only outer-facing lip faces qualify.
    base_axis = gm._sub(gm._add(axis_origin, gm._mul(axis, along_max)),
                        gm._mul(axis, 0.0))
    ex_points = []
    for k in range(exterior_ring):
        th = 2.0 * math.pi * k / exterior_ring
        radial = gm._add(gm._mul(u, math.cos(th)), gm._mul(v, math.sin(th)))
        p = gm._add(base_axis, gm._mul(radial, radial_scale * rmax))
        p = gm._add(p, gm._mul(axis, axial_margin * height))
        ex_points.append(p)

    def visible(pt, c):
        d = gm._sub(c, pt)
        dist = gm._len(d)
        if dist <= 1e-6:
            return True
        hit = bvh.ray_cast(pt, gm._mul(d, 1.0 / dist), dist - 1e-4)
        return hit is None

    inside = set()
    rim = set()
    for i, c in enumerate(centroids):
        if not visible(interior_point, c):
            continue
        inside.add(i)
        if any(visible(p, c) for p in ex_points):
            rim.add(i)
    inner = inside - rim
    outer = set(range(len(faces))) - inner - rim
    # A measured wall needs inner and outer to be non-adjacent; on a wavy lip
    # some top-lip quads may be missed by the chosen viewpoints.  Promote any
    # outer face edge-adjacent to the cavity into the rim so separation is
    # guaranteed topologically rather than by viewpoint luck.
    inner_edges = set()
    for fi in inner:
        f = faces[fi]
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            inner_edges.add((a, b) if a < b else (b, a))
    promoted = set()
    for fi in outer:
        f = faces[fi]
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            if ((a, b) if a < b else (b, a)) in inner_edges:
                promoted.add(fi)
                break
    if promoted:
        rim |= promoted
        outer -= promoted
    reason = None
    if not inner:
        reason = "visibility found no inner faces"
    elif not rim:
        reason = "visibility found no shared inner/exterior rim faces"
    return {"inner": inner, "rim": rim, "outer": outer,
            "floor_index": None, "floor_hit": None, "reason": reason,
            "axis": axis, "interior_point": list(interior_point),
            "exterior_points": [list(q) for q in ex_points],
            "rim_promoted": len(promoted),
            "method": "visibility from interior axis point + exterior ring (threshold-free)",
            "rim_band_m": None}
