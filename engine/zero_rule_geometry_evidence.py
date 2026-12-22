"""Round-12 standalone geometry-representation research module.

NOT imported by zero_rule_shadow.py or zero_rule_l2.py.  It combines:
  * body-frame estimation from area-weighted face-normal clusters with PCA
    fallback and explicit ambiguity records;
  * interior + surface-raster voxel sampling (thin shells no longer depend on
    a cell centre landing inside the solid);
  * column-interval decomposition with optional 8-neighbour connectivity for
    curved rims;
  * per-region multi-evidence role support/opposition with coverage and
    explicit unresolved reasons, plus triangle-index witnesses.
"""
import math
from collections import Counter

import numpy as np

from engine import geometry_math as gm
from engine import zero_rule_solid as zsolid
from engine.zero_rule_internal_structure import (
    probe_internal_structure, _bbox, _build_bvhs, _inside_union,
    _column_intervals, _region_metrics, _contact_graph, INTERVAL_TOLERANCE_CELLS)

SLAB_ASPECT_MAX = 0.30
COLUMN_ASPECT_MIN = 2.2
NONBOX_FILL_MAX = 0.90
NORMAL_CLUSTER_COS = math.cos(math.radians(10.0))
ORTHO_SIN = math.sin(math.radians(15.0))


def _norm(v):
    n = math.sqrt(sum(x * x for x in v))
    if n <= 1e-12:
        return None
    return [x / n for x in v]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def _face_normal_clusters(parts):
    clusters = []  # [normal, area]
    for p in parts:
        verts = p.get("vertices") or []
        for tri in p.get("triangles") or []:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts) for i in tri):
                continue
            a, b, c = (np.array(verts[i], float) for i in tri)
            n = np.cross(b - a, c - a)
            area = float(np.linalg.norm(n) * 0.5)
            if area <= 1e-14:
                continue
            n = (n / (2.0 * area)).tolist()
            placed = False
            for cl in clusters:
                if abs(_dot(n, cl[0])) >= NORMAL_CLUSTER_COS:
                    sign = 1.0 if _dot(n, cl[0]) >= 0 else -1.0
                    wsum = cl[1] + area
                    cl[0] = _norm([cl[0][k] * cl[1] + sign * n[k] * area for k in range(3)])
                    cl[1] = wsum
                    placed = True
                    break
            if not placed:
                clusters.append([_norm(n), area])
    clusters.sort(key=lambda x: -x[1])
    return clusters


def _pca_axes(parts):
    pts, weights = [], []
    for p in parts:
        verts = p.get("vertices") or []
        for tri in p.get("triangles") or []:
            if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
                a, b, c = (np.array(verts[i], float) for i in tri)
                area = float(np.linalg.norm(np.cross(b - a, c - a)) * 0.5)
                if area > 1e-14:
                    pts.append((a + b + c) / 3.0)
                    weights.append(area)
    if len(pts) < 3:
        return [[1, 0, 0], [0, 1, 0], [0, 0, 1]], {"eigen_ratio": None}
    X = np.array(pts, float)
    w = np.array(weights, float)
    mean = (X * w[:, None]).sum(0) / w.sum()
    D = X - mean
    cov = (D * w[:, None]).T @ D / w.sum()
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1]
    axes = [vecs[:, i].tolist() for i in order]
    ratio = float(vals[order[0]] / max(vals[order[1]], 1e-12))
    return axes, {"eigen_ratio": round(ratio, 4),
                  "eigenvalues": [round(float(vals[i]), 8) for i in order]}


def estimate_body_axes(parts, up_hint=(0.0, 0.0, 1.0), precomputed_clusters=None):
    """Estimate an orthonormal body frame and record source + ambiguity."""
    hint = _norm(up_hint) or [0.0, 0.0, 1.0]
    clusters = precomputed_clusters if precomputed_clusters is not None else _face_normal_clusters(parts)
    axes = []
    method = "face_normal_clusters"
    for norm, _area in clusters:
        cand = _norm(norm)
        if cand is None:
            continue
        if any(abs(_dot(cand, a)) >= ORTHO_SIN for a in axes):
            continue
        if axes:
            # Gram-Schmidt against the first axis, then normalise.
            proj = _dot(cand, axes[0])
            cand = _norm([cand[k] - proj * axes[0][k] for k in range(3)])
            if cand is None:
                continue
        axes.append(cand)
        if len(axes) == 2:
            third = _norm(_cross(axes[0], axes[1]))
            if third is not None:
                axes.append(third)
            break
    pca_info = {"eigen_ratio": None}
    if len(axes) < 3:
        pca_axes, pca_info = _pca_axes(parts)
        method = "pca_fallback" if not axes else "normal_plus_pca_fallback"
        for cand in pca_axes:
            cand = _norm(cand)
            if cand is None or any(abs(_dot(cand, a)) >= ORTHO_SIN for a in axes):
                continue
            if axes:
                proj = _dot(cand, axes[0])
                cand = _norm([cand[k] - proj * axes[0][k] for k in range(3)])
                if cand is None:
                    continue
            axes.append(cand)
            if len(axes) == 3:
                break
    if len(axes) < 3:
        # last-resort orthogonal completion
        base = axes[0] if axes else [1.0, 0.0, 0.0]
        trial = [0.0, 1.0, 0.0] if abs(base[1]) < 0.9 else [1.0, 0.0, 0.0]
        proj = _dot(trial, base)
        second = _norm([trial[k] - proj * base[k] for k in range(3)])
        axes = [base, second, _norm(_cross(base, second))]
    axes = axes[:3]
    projs = [abs(_dot(a, hint)) for a in axes]
    up_idx = int(max(range(3), key=lambda i: projs[i]))
    z = axes[up_idx] if _dot(axes[up_idx], hint) >= 0 else [-x for x in axes[up_idx]]
    rem = [axes[i] for i in range(3) if i != up_idx]
    x = rem[0]
    # remove any residual component along z
    p = _dot(x, z)
    x = _norm([x[k] - p * z[k] for k in range(3)]) or rem[0]
    y = _norm(_cross(z, x))
    orthogonal_error = max(abs(_dot(x, y)), abs(_dot(x, z)), abs(_dot(y, z)))
    ties = sum(1 for p in projs if abs(p - projs[up_idx]) <= 1e-6)
    symmetry = None
    if len(clusters) >= 3:
        areas = [a for _n, a in clusters[:3]]
        symmetry = bool(max(areas) / max(min(areas), 1e-12) <= 1.25)
    return {
        "axes": [x, y, z],
        "up_axis": z,
        "method": method,
        "up_hint": hint,
        "up_axis_index": up_idx,
        "orthogonality_error": round(float(orthogonal_error), 8),
        "up_axis_ties_with_hint": ties,
        "symmetric_axes_ambiguity": symmetry,
        "normal_clusters": [{"area": round(float(a), 6), "normal": [round(v, 5) for v in n]}
                            for n, a in clusters[:6]],
        "pca": pca_info,
        "note": "sign of up follows up_hint; an isolated perfectly symmetric model can have equivalent axis permutations",
    }


def _to_frame_parts(parts, axes):
    x, y, z = axes
    out = []
    for p in parts:
        out.append({
            "name": p.get("name", "part"),
            "vertices": [[_dot(v, x), _dot(v, y), _dot(v, z)] for v in p.get("vertices") or []],
            "triangles": [list(t) for t in p.get("triangles") or []],
        })
    return out


def _sample_occupancy(parts, resolution, sampling="hybrid", axes=None,
                      grid_phase=(0.0, 0.0, 0.0), grid_supersample=1):
    lo0, hi = _bbox(parts)
    if lo0 is None:
        return None
    sizes = [hi[k] - lo0[k] for k in range(3)]
    max_dim = max(sizes)
    if max_dim <= 1e-12:
        return None
    step = max_dim / float(resolution)
    supersample = max(1, int(grid_supersample))
    phase = [float(p) % 1.0 for p in grid_phase]
    lo = [lo0[k] - phase[k] * step for k in range(3)]
    dims = [max(1, int(math.ceil((sizes[k] + phase[k] * step) / step - 1e-9)))
            for k in range(3)]
    occupied = set()
    triangles = 0
    if sampling in ("interior", "hybrid"):
        bvhs = _build_bvhs(parts)
        if not bvhs:
            return None
        sub_offsets = [(s + 0.5) / supersample for s in range(supersample)]
        for ix in range(dims[0]):
            cx0 = lo[0] + ix * step
            for iy in range(dims[1]):
                cy0 = lo[1] + iy * step
                for iz in range(dims[2]):
                    cz0 = lo[2] + iz * step
                    if supersample == 1:
                        if _inside_union((cx0 + 0.5 * step, cy0 + 0.5 * step,
                                          cz0 + 0.5 * step), bvhs):
                            occupied.add((ix, iy, iz))
                        continue
                    hit = False
                    for ox in sub_offsets:
                        cx = cx0 + ox * step
                        for oy in sub_offsets:
                            cy = cy0 + oy * step
                            for oz in sub_offsets:
                                if _inside_union((cx, cy, cz0 + oz * step), bvhs):
                                    hit = True
                                    break
                            if hit:
                                break
                        if hit:
                            break
                    if hit:
                        occupied.add((ix, iy, iz))
    if sampling in ("surface", "hybrid"):
        surface_step = step / float(supersample)
        for p in parts:
            verts = p.get("vertices") or []
            for tri in p.get("triangles") or []:
                if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts) for i in tri):
                    continue
                triangles += 1
                a, b, c = (np.array(verts[i], float) for i in tri)
                edge = max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
                n = max(1, min(32 * supersample, int(math.ceil(edge / surface_step * 1.6))))
                for i in range(n + 1):
                    for j in range(n + 1 - i):
                        pnt = a + (b - a) * (i / n) + (c - a) * (j / n)
                        idx = []
                        for k in range(3):
                            t = int(math.floor((float(pnt[k]) - lo[k]) / step))
                            idx.append(min(max(t, 0), dims[k] - 1))
                        occupied.add(tuple(idx))
    return {"lo": lo, "hi": hi, "step": step, "dims": dims, "occupied": occupied,
            "parts": len(parts), "triangles": triangles, "sampling": sampling,
            "grid_phase": phase, "grid_supersample": supersample}


def _merge_intervals(intervals, tolerance=INTERVAL_TOLERANCE_CELLS, connectivity=8):
    by_col = {}
    for i, (ix, iy, _zlo, _zhi) in enumerate(intervals):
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

    offsets = [(1, 0), (0, 1)] if connectivity == 4 else [(1, 0), (0, 1), (1, 1), (1, -1)]
    for i, (ix, iy, zlo, zhi) in enumerate(intervals):
        for dx, dy in offsets:
            for j in by_col.get((ix + dx, iy + dy), []):
                _, _, lo2, hi2 = intervals[j]
                # For curved shells allow gradual endpoint drift within tolerance;
                # require minimum vertical overlap for tall intervals.
                overlap = min(zhi, hi2) - max(zlo, lo2) + 1
                min_len = max(1, min(zhi - zlo + 1, hi2 - lo2 + 1))
                if abs(zlo - lo2) <= tolerance and abs(zhi - hi2) <= tolerance and \
                        (overlap <= 0 or overlap >= 0.5 * min_len):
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


def _sanitize_extent_trim(value):
    """Clamp opt-in quantile trimming to a finite [0, 0.40] fraction."""
    try:
        q = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(q) or q <= 0.0:
        return 0.0
    return min(q, 0.40)


def _apply_extent_trim(regions, occ, extent_trim):
    """Opt-in robust region extents from per-axis trimmed cell quantiles.

    With extent_trim=0 this is a no-op and historical metrics are untouched.
    Positive q trims q of cell centers from each axis tail before adding one
    voxel width back, so isolated outlying cells cannot stretch a bbox by a
    full voxel on thin regions.  Fill is capped at 1.0 because trimming can
    make a compact box's volume exceed its trimmed bbox volume.
    """
    q = _sanitize_extent_trim(extent_trim)
    if q <= 0.0:
        return
    lo = np.asarray(occ["lo"], float)
    step = float(occ["step"])
    for r in regions:
        cells = r.get("cells") or []
        if not cells:
            continue
        arr = np.asarray(list(cells) if isinstance(cells, set) else cells, float)
        pts = lo[None, :] + (arr + 0.5) * step
        ext = []
        for k in range(3):
            qlo, qhi = np.quantile(pts[:, k], [q, 1.0 - q])
            ext.append(max(float(qhi - qlo) + step, step))
        lx, ly, lz = ext
        max_h = max(lx, ly)
        min_h = min(lx, ly)
        vol = len(cells) * step ** 3
        bbox_vol = max(lx * ly * lz, 1e-12)
        r["size"] = [round(v, 6) for v in ext]
        r["bbox_fill_ratio"] = round(min(1.0, vol / bbox_vol), 4)
        r["is_slab"] = bool(lz <= SLAB_ASPECT_MAX * max_h and lz <= 0.5 * max_h)
        r["is_column"] = bool(lz >= COLUMN_ASPECT_MIN * max_h and max_h > 0)
        r["horizontal_area"] = round(lx * ly, 6)
        r["max_horizontal"] = round(max_h, 6)
        r["min_horizontal"] = round(min_h, 6)


def _primary_and_roles(regions, occ, shared):
    for r in regions:
        r["neighbors"] = sorted({(b if a == r["id"] else a): faces
                                 for (a, b), faces in shared.items()
                                 if a == r["id"] or b == r["id"]})
        # A sparse curved surface can have a thin bbox aspect yet low fill;
        # do not promote it to a planar slab on bbox aspect alone.
        if r["is_slab"] and r["bbox_fill_ratio"] < 0.5:
            r["is_slab"] = False
    slabs = [r for r in regions if r["is_slab"]]
    primary = max(slabs, key=lambda r: (r["horizontal_area"], r["top_z"], -r["id"])) if slabs else None
    pid = None if primary is None else primary["id"]
    pz0 = -1e9 if primary is None else primary["bottom_z"]
    pz1 = -1e9 if primary is None else primary["top_z"]
    pcz = -1e9 if primary is None else primary["centroid"][2]
    step = occ["step"]
    for r in regions:
        rid = r["id"]
        nbrs = r["neighbors"]
        if rid == pid:
            role = "bearing_surface"
        elif r["is_slab"]:
            if primary is not None and r["top_z"] <= pz0 + step * 1.01:
                ratio = r["max_horizontal"] / max(r["size"][2], 1e-9)
                role = "connector_brace" if ratio >= 3.0 else "secondary_plate"
            else:
                role = "auxiliary_plate"
        elif r["is_column"]:
            touches = pid in nbrs
            if touches and r["centroid"][2] >= pcz:
                role = "mounted_column"
            elif touches and r["centroid"][2] < pcz:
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
            r["role"] = "unresolved"
            r["unresolved_reason"] = "low_fill_region_without_structural_contact_evidence"
    for r in regions:
        if r["role"] != "mounted_body":
            continue
        nbr_roles = {by_id[n]["role"] for n in r["neighbors"]}
        if "mounted_column" in nbr_roles:
            r["role"] = "mounted_mass"
        elif "bearing_surface" in nbr_roles:
            r["role"] = "auxiliary_attachment"
        else:
            r["role"] = "unresolved"
            r["unresolved_reason"] = "above_plate_region_without_connector_evidence"
    return primary, by_id


def _role_threshold_margin(r):
    """Relative distance of region metrics to discrete shape thresholds.

    Returns the minimum relative margin across the slab aspect, column aspect,
    low-fill and slab-fill-override boundaries.  It is a diagnostic/uncertainty
    quantity, not a tuned classification threshold.
    """
    sz = r.get("size") or [0.0, 0.0, 0.0]
    max_h = max(float(sz[0]), float(sz[1]))
    aspect = float(sz[2]) / max_h if max_h > 1e-12 else 0.0
    fill = float(r.get("bbox_fill_ratio") or 0.0)
    return min(
        abs(aspect - SLAB_ASPECT_MAX) / SLAB_ASPECT_MAX,
        abs(aspect - COLUMN_ASPECT_MIN) / COLUMN_ASPECT_MIN,
        abs(fill - NONBOX_FILL_MAX) / NONBOX_FILL_MAX,
        abs(fill - 0.5) / 0.5,
    )


def _apply_role_margin(by_id, role_margin):
    """Opt-in uncertainty: near-threshold roles become explicit unresolved."""
    if role_margin <= 0:
        return 0
    changed = 0
    for r in by_id.values():
        if r["role"] == "unresolved":
            continue
        if _role_threshold_margin(r) <= role_margin:
            r["pre_margin_role"] = r["role"]
            r["role"] = "unresolved"
            r["unresolved_reason"] = "near_geometric_decision_threshold"
            changed += 1
    return changed


def _relations(by_id, shared):
    out = []
    for (a, b), faces in sorted(shared.items()):
        ra, rb = by_id[a], by_id[b]
        roles = {ra["role"], rb["role"]}
        if "bearing_surface" in roles and "support_column" in roles:
            rel = "supports"
        elif "connector_brace" in roles and ({"support_column", "bearing_surface"} & roles):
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
        elif "unresolved" in roles or "auxiliary" in roles:
            rel = "unresolved_contact"
        else:
            rel = "contact"
        out.append({"a": a, "b": b, "a_role": ra["role"], "b_role": rb["role"],
                    "shared_voxel_faces": faces, "relation": rel})
    return out


def _tri_witnesses(parts, occ, cell_region, max_per_region=8):
    lo, step, dims = occ["lo"], occ["step"], occ["dims"]
    witnesses = {}
    tid = 0
    for pidx, part in enumerate(parts):
        verts = part.get("vertices") or []
        for tri in part.get("triangles") or []:
            if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
                a, b, c = (np.array(verts[i], float) for i in tri)
                pts = [a, b, c, (a + b) / 2.0, (b + c) / 2.0, (c + a) / 2.0,
                       (a + b + c) / 3.0,
                       (2 * a + b + c) / 4.0, (a + 2 * b + c) / 4.0,
                       (a + b + 2 * c) / 4.0]
                seen_rids = set()
                for pnt in pts:
                    idx = [min(max(int(math.floor((float(pnt[k]) - lo[k]) / step - 1e-9)), 0),
                               dims[k] - 1) for k in range(3)]
                    rid = cell_region.get(tuple(idx))
                    if rid is not None:
                        seen_rids.add(rid)
                for rid in sorted(seen_rids):
                    lst = witnesses.setdefault(rid, [])
                    if len(lst) < max_per_region:
                        lst.append({"triangle_index": tid, "part_index": pidx})
            tid += 1
    return witnesses


def analyze_geometry_evidence(parts, resolution=20, sampling="hybrid", connectivity=8,
                              estimate_frame=True, body_axes=None, up_hint=(0, 0, 1),
                              grid_phase=(0.0, 0.0, 0.0), grid_supersample=1,
                              role_margin=0.0, return_cell_sets=False,
                              interval_tolerance=None, extent_trim=0.0):
    """Shadow-only multi-evidence geometry probe (never integrated into L2)."""
    if isinstance(parts, dict):
        parts = [parts]
    frame_info = None
    if body_axes is None and estimate_frame:
        frame_info = estimate_body_axes(parts, up_hint=up_hint)
        axes = frame_info["axes"]
    elif body_axes is not None:
        axes = [list(a) for a in body_axes]
        frame_info = {"axes": axes, "method": "caller_supplied", "up_hint": list(up_hint)}
    else:
        axes = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        frame_info = {"axes": axes, "method": "canonical_world_axes", "up_hint": list(up_hint)}
    local_parts = _to_frame_parts(parts, axes) if frame_info["method"] != "canonical_world_axes" else parts
    occ = _sample_occupancy(local_parts, resolution, sampling=sampling,
                            grid_phase=grid_phase, grid_supersample=grid_supersample)
    if occ is None or not occ["occupied"]:
        return {"schema": 2, "mode": "shadow", "blocking": False,
                "integrated_into_zero_rule_l2": False,
                "applicability": "no_interior_or_surface_cells_sampled",
                "body_frame": frame_info, "grid": None,
                "regions": [], "relations": [], "witnesses": {}}
    tolerance = INTERVAL_TOLERANCE_CELLS if interval_tolerance is None else max(0, int(interval_tolerance))
    intervals = _column_intervals(occ["occupied"])
    groups = _merge_intervals(intervals, tolerance=tolerance, connectivity=connectivity)
    regions = []
    for rid, g in enumerate(groups):
        cells = _cells_from_intervals(g)
        r = _region_metrics({"id": rid, "cells": cells}, occ)
        r["cells"] = cells
        regions.append(r)
    trim = _sanitize_extent_trim(extent_trim)
    _apply_extent_trim(regions, occ, trim)
    cell_region, shared = _contact_graph(regions)
    primary, by_id = _primary_and_roles(regions, occ, shared)
    margin_changed = _apply_role_margin(by_id, role_margin)
    relations = _relations(by_id, shared)
    witnesses = _tri_witnesses(local_parts, occ, cell_region)
    dims = occ["dims"]; step = occ["step"]
    # multi-evidence ledger per region
    for r in regions:
        zs = [c[2] for c in r["cells"]]
        sections = Counter(zs)
        vals = list(sections.values())
        section_ratio = (max(vals) / max(min(vals), 1e-9)) if vals else None
        nbr_roles = sorted({by_id[n]["role"] for n in r["neighbors"]})
        supports = []
        opposes = []
        role = r["role"]
        if role == "bearing_surface":
            supports.append("largest_horizontal_slab_by_area")
        elif role in ("support_column", "mounted_column"):
            supports += ["vertical_aspect_ratio_ge_threshold", "touches_primary_bearing"]
        elif role == "connector_brace":
            supports += ["horizontal_slab", "below_primary", "elongated_ratio_ge_3"]
        elif role == "reinforcement":
            supports += ["low_bbox_fill", "touches_bearing_and_column"]
        elif role == "auxiliary_attachment":
            supports += ["above_primary", "touches_primary", "no_load_path_role"]
        elif role == "unresolved":
            opposes.append(r.get("unresolved_reason", "insufficient_evidence"))
        if role in ("support_column", "mounted_column") and not r["is_column"]:
            opposes.append("not_column_like")
        if role == "reinforcement" and r["bbox_fill_ratio"] >= NONBOX_FILL_MAX:
            opposes.append("bbox_fill_too_high_for_nonbox")
        coverage = round(min(1.0, 0.25 * (1 + int(r["is_slab"]) + int(r["is_column"])
                                          + int(bool(r["neighbors"])))), 4)
        r["evidence"] = {
            "role": role,
            "supports": supports,
            "opposes": opposes,
            "coverage": coverage,
            "orientation": {"is_slab": r["is_slab"], "is_column": r["is_column"],
                            "bbox_fill_ratio": r["bbox_fill_ratio"]},
            "section": {"min_cells_per_slice": min(vals) if vals else 0,
                        "max_cells_per_slice": max(vals) if vals else 0,
                        "section_ratio": round(section_ratio, 4) if section_ratio else None},
            "continuity": {"neighbor_count": len(r["neighbors"]),
                           "neighbor_roles": nbr_roles,
                           "touches_primary": primary is not None and primary["id"] in r["neighbors"],
                           "bottom_z": r["bottom_z"], "top_z": r["top_z"]},
            "unresolved_reason": r.get("unresolved_reason"),
        }
    public = [{k: v for k, v in r.items() if k != "cells"} for r in regions]
    result = {
        "schema": 2, "mode": "shadow", "blocking": False,
        "integrated_into_zero_rule_l2": False,
        "applicability": "geometry_evidence_shadow_probe",
        "body_frame": frame_info,
        "grid": {"step": round(step, 6), "dims": dims,
                 "occupied_cells": len(occ["occupied"]), "resolution": resolution,
                 "sampling": sampling, "connectivity": connectivity,
                 "grid_phase": occ.get("grid_phase", [0.0, 0.0, 0.0]),
                 "grid_supersample": occ.get("grid_supersample", 1),
                 "interval_tolerance": tolerance, "extent_trim": trim},
        "primary_bearing_region": None if primary is None else primary["id"],
        "regions": public,
        "relations": relations,
        "witnesses": {str(k): v for k, v in sorted(witnesses.items())},
    }
    if role_margin > 0:
        result["role_margin"] = {"value": round(float(role_margin), 4),
                                 "changed_regions": margin_changed}
    if return_cell_sets:
        result["region_cells"] = {str(r["id"]): sorted([list(c) for c in r["cells"]])
                                  for r in regions}
        result["region_grid"] = {"lo": list(occ["lo"]), "step": step, "dims": list(dims)}
    return result
