"""Standalone prototype: recover internal structural regions from one welded mesh.

This module is a research probe for round 11.  It is intentionally NOT imported
by ``zero_rule_shadow`` or ``zero_rule_l2``: outputs are shadow-only, non-blocking,
and never alter the existing structural verdicts.

Method (pure geometry, no names/materials/course ids/training):
  1. Sample the union interior on a scale-relative axis-aligned grid using
     watertight ray-parity tests (same rule for separate parts or one welded mesh).
  2. Split occupied columns into vertical intervals and merge neighbouring
     columns whose intervals match within one coarse tolerance -> regions.
  3. Build the region contact graph from shared voxel faces.
  4. Classify geometric roles relative to the largest horizontal slab (primary
     bearing surface: support columns below, braces, low-fill reinforcements,
     mounted columns/masses above, auxiliary attachments), with triangle-index
     witnesses traced back to the input mesh.
"""
import math

from engine import geometry_math as gm
from engine import zero_rule_solid as zsolid

DEFAULT_GRID_RESOLUTION = 18
INTERVAL_TOLERANCE_CELLS = 2
SLAB_ASPECT_MAX = 0.30
COLUMN_ASPECT_MIN = 2.2
NONBOX_FILL_MAX = 0.90


def _bbox(parts):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for p in parts:
        for v in p.get("vertices") or []:
            for k in range(3):
                lo[k] = min(lo[k], float(v[k]))
                hi[k] = max(hi[k], float(v[k]))
    if not all(math.isfinite(x) for x in lo + hi):
        return None, None
    return lo, hi


def _build_bvhs(parts):
    out = []
    for p in parts:
        tris = zsolid.part_tris(p)
        if tris:
            out.append((p, gm.TriangleBVH(tris), tris))
    return out


def _inside_union(point, bvhs):
    for _p, bvh, _tris in bvhs:
        root = bvh.root
        if any(point[k] < root.lo[k] - 1e-9 or point[k] > root.hi[k] + 1e-9 for k in range(3)):
            continue
        if zsolid.point_inside(point, bvh) == 1:
            return True
    return False


def _sample_occupancy(parts, resolution=DEFAULT_GRID_RESOLUTION):
    lo, hi = _bbox(parts)
    if lo is None:
        return None
    sizes = [hi[k] - lo[k] for k in range(3)]
    max_dim = max(sizes)
    if max_dim <= 1e-12:
        return None
    step = max_dim / float(resolution)
    dims = [max(1, int(math.ceil(sizes[k] / step - 1e-9))) for k in range(3)]
    bvhs = _build_bvhs(parts)
    if not bvhs:
        return None
    occupied = set()
    for ix in range(dims[0]):
        cx = lo[0] + (ix + 0.5) * step
        for iy in range(dims[1]):
            cy = lo[1] + (iy + 0.5) * step
            for iz in range(dims[2]):
                cz = lo[2] + (iz + 0.5) * step
                if _inside_union((cx, cy, cz), bvhs):
                    occupied.add((ix, iy, iz))
    return {"lo": lo, "hi": hi, "step": step, "dims": dims, "occupied": occupied,
            "parts": len(parts), "triangles": sum(len(p.get("triangles") or []) for p in parts)}


def _column_intervals(occupied):
    cols = {}
    for ix, iy, iz in occupied:
        cols.setdefault((ix, iy), []).append(iz)
    intervals = []
    for (ix, iy), zs in sorted(cols.items()):
        zs.sort()
        start = prev = zs[0]
        for z in zs[1:]:
            if z == prev + 1:
                prev = z
                continue
            intervals.append((ix, iy, start, prev))
            start = prev = z
        intervals.append((ix, iy, start, prev))
    return intervals


def _merge_intervals(intervals, tolerance=INTERVAL_TOLERANCE_CELLS):
    by_col = {}
    for i, (ix, iy, zlo, zhi) in enumerate(intervals):
        by_col.setdefault((ix, iy), []).append(i)
    parent = list(range(len(intervals)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i, (ix, iy, zlo, zhi) in enumerate(intervals):
        for dx, dy in ((1, 0), (0, 1)):
            for j in by_col.get((ix + dx, iy + dy), []):
                _, _, lo2, hi2 = intervals[j]
                if abs(zlo - lo2) <= tolerance and abs(zhi - hi2) <= tolerance:
                    union(i, j)
    groups = {}
    for i in range(len(intervals)):
        groups.setdefault(find(i), []).append(intervals[i])
    return sorted(groups.values(),
                  key=lambda g: (-sum(b - a + 1 for _x, _y, a, b in g),
                                 min(a for _x, _y, a, _b in g),
                                 min(x for x, _y, _a, _b in g),
                                 min(y for _x, y, _a, _b in g)))


def _cells_from_intervals(group):
    cells = set()
    for ix, iy, zlo, zhi in group:
        for iz in range(zlo, zhi + 1):
            cells.add((ix, iy, iz))
    return cells


def _contact_graph(regions):
    cell_region = {}
    for rid, r in enumerate(regions):
        for cell in r["cells"]:
            cell_region[cell] = rid
    shared = {}
    for (ix, iy, iz), a in cell_region.items():
        for nb in ((ix + 1, iy, iz), (ix, iy + 1, iz), (ix, iy, iz + 1)):
            b = cell_region.get(nb)
            if b is None or b == a:
                continue
            key = (a, b) if a < b else (b, a)
            shared[key] = shared.get(key, 0) + 1
    return cell_region, shared


def _region_metrics(r, occ):
    lo, step = occ["lo"], occ["step"]
    cells = r["cells"]
    xs = [c[0] for c in cells]; ys = [c[1] for c in cells]; zs = [c[2] for c in cells]
    x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys); z0, z1 = min(zs), max(zs)
    lx = (x1 - x0 + 1) * step; ly = (y1 - y0 + 1) * step; lz = (z1 - z0 + 1) * step
    max_h = max(lx, ly); min_h = min(lx, ly)
    vol = len(cells) * step ** 3
    bbox_vol = max(lx * ly * lz, 1e-12)
    return {
        "id": r["id"], "cell_count": len(cells),
        "bbox_lo": [round(lo[0] + x0 * step, 6), round(lo[1] + y0 * step, 6),
                    round(lo[2] + z0 * step, 6)],
        "bbox_hi": [round(lo[0] + (x1 + 1) * step, 6), round(lo[1] + (y1 + 1) * step, 6),
                    round(lo[2] + (z1 + 1) * step, 6)],
        "size": [round(lx, 6), round(ly, 6), round(lz, 6)],
        "volume": round(vol, 6), "bbox_fill_ratio": round(vol / bbox_vol, 4),
        "centroid": [round(lo[k] + sum(c[k] for c in cells) / len(cells) * step + 0.5 * step, 6)
                     for k in range(3)],
        "is_slab": bool(lz <= SLAB_ASPECT_MAX * max_h and lz <= 0.5 * max_h),
        "is_column": bool(lz >= COLUMN_ASPECT_MIN * max_h and max_h > 0),
        "horizontal_area": round(lx * ly, 6),
        "top_z": round(lo[2] + (z1 + 1) * step, 6),
        "bottom_z": round(lo[2] + z0 * step, 6),
        "max_horizontal": round(max_h, 6), "min_horizontal": round(min_h, 6),
    }


def _witness_triangles(parts, occ, cell_region, max_per_region=8):
    lo, step, dims = occ["lo"], occ["step"], occ["dims"]
    witnesses = {}
    tid = 0
    for part in parts:
        verts = part.get("vertices") or []
        for tri in part.get("triangles") or []:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts) for i in tri):
                tid += 1
                continue
            a, b, c = (verts[i] for i in tri)
            cen = [(float(a[k]) + float(b[k]) + float(c[k])) / 3.0 for k in range(3)]
            idx = []
            for k in range(3):
                t = int(math.floor((cen[k] - lo[k]) / step - 1e-9))
                idx.append(min(max(t, 0), dims[k] - 1))
            rid = cell_region.get(tuple(idx))
            if rid is not None:
                lst = witnesses.setdefault(rid, [])
                if len(lst) < max_per_region:
                    lst.append({"triangle_index": tid, "part_index": parts.index(part)})
            tid += 1
    return witnesses


def probe_internal_structure(parts, resolution=DEFAULT_GRID_RESOLUTION):
    """Return a shadow-only structural-region hypothesis with geometric witnesses."""
    if isinstance(parts, dict):
        parts = [parts]
    occ = _sample_occupancy(parts, resolution=resolution)
    if occ is None or not occ["occupied"]:
        return {"schema": 1, "mode": "shadow", "blocking": False,
                "integrated_into_zero_rule_l2": False,
                "applicability": "no_watertight_interior_sampled",
                "regions": [], "relations": [], "witnesses": {}}
    intervals = _column_intervals(occ["occupied"])
    groups = _merge_intervals(intervals)
    regions = []
    for rid, g in enumerate(groups):
        cells = _cells_from_intervals(g)
        r = _region_metrics({"id": rid, "cells": cells}, occ)
        r["cells"] = cells
        regions.append(r)
    cell_region, shared = _contact_graph(regions)
    for r in regions:
        r["neighbors"] = sorted({(b if a == r["id"] else a): shared[key]
                                 for key, (a, b) in ((k, k) for k in shared)
                                 for _ in [0]
                                 if a == r["id"] or b == r["id"]})
    slabs = [r for r in regions if r["is_slab"]]
    primary = None
    if slabs:
        primary = max(slabs, key=lambda r: (r["horizontal_area"], r["top_z"], -r["id"]))
    primary_id = None if primary is None else primary["id"]
    pz0 = -1e9 if primary is None else primary["bottom_z"]
    pz1 = -1e9 if primary is None else primary["top_z"]
    pcz = -1e9 if primary is None else primary["centroid"][2]
    step = occ["step"]
    for r in regions:
        rid = r["id"]
        nbrs = r["neighbors"]
        if rid == primary_id:
            role = "bearing_surface"
        elif r["is_slab"]:
            if primary is not None and r["top_z"] <= pz0 + step * 1.01:
                ratio = r["max_horizontal"] / max(r["size"][2], 1e-9)
                role = "connector_brace" if ratio >= 3.0 else "secondary_plate"
            else:
                role = "auxiliary_plate"
        elif r["is_column"]:
            touches_primary = primary_id in nbrs
            if touches_primary and r["centroid"][2] >= pcz:
                role = "mounted_column"
            elif touches_primary and r["centroid"][2] < pcz:
                role = "support_column"
            elif primary is not None and r["bottom_z"] >= pz1 - step * 2.01:
                role = "mounted_column"
            elif primary is not None and r["top_z"] <= pz0 + step * 2.01:
                role = "support_column"
            else:
                role = "column"
        elif r["bbox_fill_ratio"] < NONBOX_FILL_MAX:
            role = "low_fill_region"
        elif primary is not None and r["bottom_z"] >= pz1 - step * 2.01:
            role = "mounted_body"
        else:
            role = "body"
        r["role"] = role
    by_id = {r["id"]: r for r in regions}
    # Refine low-fill regions into reinforcement only when touching both the
    # primary bearing and a support/mounted column; otherwise leave auxiliary.
    for r in regions:
        if r["role"] != "low_fill_region":
            continue
        nbr_roles = {by_id[n]["role"] for n in r["neighbors"]}
        if "bearing_surface" in nbr_roles and (
                "support_column" in nbr_roles or "mounted_column" in nbr_roles):
            r["role"] = "reinforcement"
        elif "mounted_column" in nbr_roles:
            r["role"] = "mounted_mass"
        elif "bearing_surface" in nbr_roles:
            r["role"] = "auxiliary_attachment"
        else:
            r["role"] = "auxiliary"
    # Refine generic bodies above a primary plate: attached directly to the
    # plate is an auxiliary attachment; attached through a mounted column is a
    # mounted mass.  Intent is not inferred beyond this geometric distinction.
    for r in regions:
        if r["role"] != "mounted_body":
            continue
        nbr_roles = {by_id[n]["role"] for n in r["neighbors"]}
        if "mounted_column" in nbr_roles:
            r["role"] = "mounted_mass"
        elif "bearing_surface" in nbr_roles:
            r["role"] = "auxiliary_attachment"
        else:
            r["role"] = "auxiliary"
    relations = []
    for (a, b), faces in sorted(shared.items()):
        ra, rb = by_id[a], by_id[b]
        roles = {ra["role"], rb["role"]}
        if "bearing_surface" in roles and "support_column" in roles:
            rel = "supports"
        elif ("connector_brace" in roles
              and ({"support_column", "bearing_surface"} & roles)):
            rel = "braces"
        elif "reinforcement" in roles and (
                {"bearing_surface", "support_column", "mounted_column"} & roles):
            rel = "reinforces"
        elif "mounted_column" in roles and "bearing_surface" in roles:
            rel = "mounted_on"
        elif "mounted_mass" in roles and "mounted_column" in roles:
            rel = "mounted_on"
        elif "auxiliary_attachment" in roles and "bearing_surface" in roles:
            rel = "auxiliary_contact"
        elif "auxiliary" in roles:
            rel = "auxiliary_contact"
        else:
            rel = "contact"
        relations.append({
            "a": a, "b": b, "a_role": ra["role"], "b_role": rb["role"],
            "shared_voxel_faces": faces, "relation": rel,
        })
    public_regions = []
    for r in regions:
        d = {k: v for k, v in r.items() if k != "cells"}
        public_regions.append(d)
    witnesses = _witness_triangles(parts, occ, cell_region)
    return {
        "schema": 1, "mode": "shadow", "blocking": False,
        "integrated_into_zero_rule_l2": False,
        "applicability": "single_or_merged_closed_mesh_interior",
        "grid": {"step": round(occ["step"], 6), "dims": occ["dims"],
                 "occupied_cells": len(occ["occupied"]), "resolution": resolution},
        "primary_bearing_region": primary_id,
        "regions": public_regions,
        "relations": relations,
        "witnesses": {str(rid): tri_list for rid, tri_list in sorted(witnesses.items())},
        "uncertainty": [
            "axis-aligned voxel decomposition assumes an orthogonal body frame; rotated frames need a caller-supplied body frame",
            "roles describe geometric load-path organization, not design intent, material or manufacturing process",
            "coarse voxel resolution can merge features thinner than one cell; witness triangles are sampled surface centroids",
        ],
    }
