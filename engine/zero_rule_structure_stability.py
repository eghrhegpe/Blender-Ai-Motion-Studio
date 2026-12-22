"""Round-13 standalone structure-identity stability research module.

Three layers kept separate (never flattened into one classification result):
  1. geometry regions  (from zero_rule_geometry_evidence);
  2. structural components (many regions may jointly form one member);
  3. component relations (supports / braces / mounted_on / contact).

Also provides resolution-stability scoring independent of region IDs and
triangle indices, and a curved-surface geometric-evidence probe that deliberately
withholds bearing_surface role assignment.  NOT imported by zero_rule_shadow.py
or engine/zero_rule_l2.py.
"""
import math
from collections import Counter

import numpy as np

from engine import zero_rule_geometry_evidence as ze

MATCH_CENTER_TOL = 0.24       # in max-extent-normalised body coordinates
WITNESS_POINT_TOL = 0.08      # witness centroid match radius, normalised
GAP_TOL_STEPS = 2.5           # collinear region gap for component merge
COLUMN_CONTINUATION_MIN = 0.70
SHELL_ROLES = {"body", "mounted_mass", "mounted_column"}
COLUMN_ROLES = {"support_column", "column"}
BEAM_ROLES = {"connector_brace", "reinforcement"}
NON_AGGREGATABLE = {"auxiliary_attachment", "auxiliary_plate", "secondary_plate"}


def _tri_info(parts, axes=None):
    rows = []
    tid = 0
    for pidx, part in enumerate(parts):
        verts = part.get("vertices") or []
        for tri in part.get("triangles") or []:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts)
                                    for i in tri):
                continue
            a, b, c = (np.array(verts[i], float) for i in tri)
            if axes is not None:
                a = np.array([float(np.dot(a, ax)) for ax in axes])
                b = np.array([float(np.dot(b, ax)) for ax in axes])
                c = np.array([float(np.dot(c, ax)) for ax in axes])
            rows.append({"tid": tid, "part": pidx, "a": a, "b": b, "c": c,
                         "centroid": (a + b + c) / 3.0})
            tid += 1
    return rows


def _model_bounds(parts, axes=None):
    pts = []
    for p in parts:
        for v in p.get("vertices") or []:
            pv = np.array(v, float)
            if axes is not None:
                pv = np.array([float(np.dot(pv, ax)) for ax in axes])
            pts.append(pv)
    if not pts:
        return np.zeros(3), 1.0
    X = np.array(pts, float)
    lo = X.min(0)
    hi = X.max(0)
    scale = float(np.max(hi - lo))
    return lo, max(scale, 1e-9)


def _region_spatial_index(result, parts):
    """Map region id -> role + normalised spatial key (IDs used only inside a run)."""
    axes = None
    bf = result.get("body_frame") or {}
    if bf.get("method") not in (None, "canonical_world_axes"):
        axes = bf.get("axes")
    lo, scale = _model_bounds(parts, axes)
    tris = _tri_info(parts, axes)
    by_tid = {t["tid"]: t for t in tris}
    out = {}
    ws = result.get("witnesses") or {}
    for r in result.get("regions", []):
        rid = r["id"]
        c = (np.array(r["centroid"], float) - lo) / scale
        size = np.array(r["size"], float) / scale
        pts = []
        for w in ws.get(str(rid), []):
            t = by_tid.get(w.get("triangle_index"))
            if t is not None:
                pts.append((t["centroid"] - lo) / scale)
        out[rid] = {"role": r["role"], "center": c, "size": size,
                    "points": np.array(pts, float) if pts else None}
    return out


def _greedy_match(a_idx, b_idx, any_role=False):
    cand = []
    for ia, ra in a_idx.items():
        for ib, rb in b_idx.items():
            if not any_role and ra["role"] != rb["role"]:
                continue
            d = float(np.linalg.norm(ra["center"] - rb["center"]))
            if d <= MATCH_CENTER_TOL:
                cand.append((d, ia, ib))
    cand.sort()
    used_a, used_b, pairs = set(), set(), []
    for d, ia, ib in cand:
        if ia in used_a or ib in used_b:
            continue
        used_a.add(ia); used_b.add(ib)
        pairs.append((ia, ib, d))
    return pairs


def _point_drift(pa, pb):
    if pa is None or pb is None or len(pa) == 0 or len(pb) == 0:
        return None, None
    def nn(src, dst):
        return float(np.mean([np.min(np.linalg.norm(dst - p, axis=1)) for p in src]))
    d1, d2 = nn(pa, pb), nn(pb, pa)
    drift = 0.5 * (d1 + d2)
    # Symmetric witness coverage: fraction of points with a counterpart within tol.
    cov_a = float(np.mean([np.min(np.linalg.norm(pb - p, axis=1)) <= WITNESS_POINT_TOL
                           for p in pa]))
    cov_b = float(np.mean([np.min(np.linalg.norm(pa - p, axis=1)) <= WITNESS_POINT_TOL
                           for p in pb]))
    return drift, 0.5 * (cov_a + cov_b)


def compare_runs(res_a, parts_a, res_b, parts_b):
    """Spatial comparison of two runs; no region ID or triangle index is compared."""
    ia = _region_spatial_index(res_a, parts_a)
    ib = _region_spatial_index(res_b, parts_b)
    same = _greedy_match(ia, ib, any_role=False)
    anyr = _greedy_match(ia, ib, any_role=True)
    units = len(ia) + len(ib)
    consistent = 2 * len(same)
    s = 1.0 if units == 0 else consistent / float(units)
    drifts, covs = [], []
    for a, b, _d in same:
        dr, cov = _point_drift(ia[a]["points"], ib[b]["points"])
        if dr is not None:
            drifts.append(dr); covs.append(cov)
    return {
        "S": round(float(s), 4),
        "comparable_units": units,
        "consistent_units": consistent,
        "matched_same_role": len(same),
        "role_changes": len(anyr) - len(same),
        "regions_a": len(ia), "regions_b": len(ib),
        "witness_drift_mean": round(float(np.mean(drifts)), 5) if drifts else None,
        "witness_drift_max": round(float(np.max(drifts)), 5) if drifts else None,
        "witness_overlap_rate": round(float(np.mean(covs)), 4) if covs else None,
        "matched_pairs": [
            {"a_region": a, "b_region": b, "role": ia[a]["role"],
             "center_distance": round(float(d), 4)}
            for a, b, d in same],
    }


def scan_resolution_stability(parts, resolutions=(12, 14, 16, 18, 20),
                              sampling="hybrid", connectivity=8, up_hint=(0, 0, 1),
                              aggregate=True):
    """Scan resolutions and score cross-resolution structural signature consistency."""
    runs, results = [], []
    for res in resolutions:
        r = ze.analyze_geometry_evidence(
            parts, resolution=res, sampling=sampling, connectivity=connectivity,
            up_hint=up_hint)
        results.append(r)
        roles = Counter(x["role"] for x in r.get("regions", []))
        row = {
            "resolution": res, "applicability": r.get("applicability"),
            "region_count": len(r.get("regions", [])),
            "role_counts": dict(sorted(roles.items())),
            "unresolved_count": roles.get("unresolved", 0),
            "primary_bearing_region": r.get("primary_bearing_region"),
            "occupied_cells": (r.get("grid") or {}).get("occupied_cells"),
        }
        if aggregate:
            agg = aggregate_components(r)
            row["component_count"] = agg["component_count"]
            row["component_kind_counts"] = dict(sorted(Counter(
                c["component_kind"] for c in agg["components"]).items()))
            row["merged_region_count"] = agg["merged_region_count"]
        runs.append(row)
    pairs = []
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            c = compare_runs(results[i], parts, results[j], parts)
            c["resolutions"] = [resolutions[i], resolutions[j]]
            pairs.append(c)
    tot_units = sum(p["comparable_units"] for p in pairs)
    tot_consistent = sum(p["consistent_units"] for p in pairs)
    ss = [p["S"] for p in pairs]
    drifts = [p["witness_drift_mean"] for p in pairs if p["witness_drift_mean"] is not None]
    covers = [p["witness_overlap_rate"] for p in pairs if p["witness_overlap_rate"] is not None]
    unresolved = [r["unresolved_count"] for r in runs]
    role_sigs = {tuple(sorted(r["role_counts"].items())) for r in runs}
    primary_vals = [r["primary_bearing_region"] for r in runs]
    return {
        "resolutions": list(resolutions),
        "sampling": sampling, "connectivity": connectivity,
        "runs": runs,
        "pairs": pairs,
        "S_pooled": round(tot_consistent / tot_units, 4) if tot_units else None,
        "S_mean": round(float(np.mean(ss)), 4) if ss else None,
        "S_min": round(float(np.min(ss)), 4) if ss else None,
        "role_signature_distinct": len(role_sigs),
        "role_signature_stable": len(role_sigs) == 1,
        "role_change_total": sum(p["role_changes"] for p in pairs),
        "witness_drift_mean": round(float(np.mean(drifts)), 5) if drifts else None,
        "witness_overlap_rate": round(float(np.mean(covers)), 4) if covers else None,
        "unresolved_range": [min(unresolved), max(unresolved)] if unresolved else [0, 0],
        "primary_bearing_presence": sum(1 for x in primary_vals if x is not None),
        "component_counts": [r.get("component_count") for r in runs] if aggregate else None,
        "component_count_stable": (
            len({r.get("component_count") for r in runs}) == 1) if aggregate else None,
    }


def _continuation_ok(a, b, step):
    ca = np.array(a["centroid"], float)
    cb = np.array(b["centroid"], float)
    delta = cb - ca
    dist = float(np.linalg.norm(delta))
    if dist <= 1e-9:
        return True
    if a["role"] in COLUMN_ROLES and b["role"] in COLUMN_ROLES:
        return abs(delta[2]) / dist >= COLUMN_CONTINUATION_MIN
    if a["role"] in BEAM_ROLES and b["role"] in BEAM_ROLES:
        dom = int(np.argmax(np.abs(delta)))
        if abs(delta[dom]) / dist >= 0.80:
            # gap between bounding extents along dominant axis
            ea = float(a["size"][dom]); eb = float(b["size"][dom])
            gap = dist - 0.5 * (ea + eb)
            if gap <= GAP_TOL_STEPS * step:
                others = [k for k in range(3) if k != dom]
                if all(abs(delta[k]) <= max(1.5 * step, 0.35 * max(float(a["size"][k]),
                                                                   float(b["size"][k])))
                       for k in others):
                    return True
        return bool(a["id"] in b.get("neighbors", []) or b["id"] in a.get("neighbors", []))
    return False


def aggregate_components(result):
    """Aggregate geometry regions into structural components, preserving witnesses."""
    regions = result.get("regions") or []
    by_id = {r["id"]: r for r in regions}
    if not regions:
        return {"components": [], "component_relations": [],
                "region_count": 0, "component_count": 0,
                "merged_region_count": 0, "preserved_region_ids": [],
                "witnesses_preserved": True}
    step = float((result.get("grid") or {}).get("step") or 0.0) or 1e-6
    parent = {r["id"]: r["id"] for r in regions}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    adj = []
    for r in regions:
        for n in r.get("neighbors", []):
            if n in by_id and r["id"] < n:
                adj.append((r, by_id[n]))

    # Rule 1a: adjacent collinear column segments.
    for a, b in adj:
        if a["role"] == b["role"] and a["role"] in COLUMN_ROLES:
            if _continuation_ok(a, b, step):
                union(a["id"], b["id"])
    # Rule 1b: collinear beam/reinforcement segments, including small sampling gaps.
    for i, a in enumerate(regions):
        if a["role"] not in BEAM_ROLES:
            continue
        for b in regions[i + 1:]:
            if b["role"] != a["role"]:
                continue
            if _continuation_ok(a, b, step):
                union(a["id"], b["id"])

    # Rule 2: shell assembly = connected shell-role regions; unresolved curved rim
    # regions may attach to a shell component, but never to decoration or columns.
    for a, b in adj:
        if a["role"] in SHELL_ROLES and b["role"] in SHELL_ROLES:
            union(a["id"], b["id"])
    shell_connected = {rid for rid, r in by_id.items()
                       if r["role"] in SHELL_ROLES}
    changed = True
    while changed:
        changed = False
        for r in regions:
            if r["role"] != "unresolved" or r["id"] in shell_connected:
                continue
            targets = [n for n in r.get("neighbors", [])
                       if n in shell_connected and by_id[n]["role"] in SHELL_ROLES | {"unresolved"}]
            if targets:
                shell_connected.add(r["id"])
                for n in targets:
                    union(r["id"], n)
                changed = True

    groups = {}
    for r in regions:
        groups.setdefault(find(r["id"]), []).append(r)
    comps = []
    comp_of_region = {}
    witnesses_in = result.get("witnesses") or {}
    for cid, members in enumerate(sorted(groups.values(),
                                         key=lambda g: (min(x["id"] for x in g),))):
        ids = sorted(x["id"] for x in members)
        for rid in ids:
            comp_of_region[rid] = cid
        roles = Counter(x["role"] for x in members)
        if len(members) == 1:
            kind = members[0]["role"]
            role_status = "uniform"
            rule = "single_region"
        elif set(roles) == {"unresolved"}:
            kind = "unresolved_group"
            role_status = "unresolved"
            rule = "adjacent_same_role"
        elif set(roles) <= SHELL_ROLES:
            kind = "shell_assembly"
            role_status = "uniform" if len(roles) == 1 else "mixed_roles"
            rule = "adjacent_shell_roles"
        elif set(roles) <= SHELL_ROLES | {"unresolved"}:
            kind = "curved_shell_assembly"
            role_status = "partially_unresolved"
            rule = "adjacent_shell_with_unresolved_rim"
        elif len(roles) == 1 and next(iter(roles)) in COLUMN_ROLES:
            kind = next(iter(roles))
            role_status = "uniform"
            rule = "collinear_adjacent_column_segments"
        elif len(roles) == 1 and next(iter(roles)) in BEAM_ROLES:
            kind = next(iter(roles))
            role_status = "uniform"
            rule = "collinear_beam_segments_with_gap_tolerance"
        else:
            kind = "mixed_" + "_".join(sorted(roles))
            role_status = "mixed_roles"
            rule = "specified_continuation"
        w_by_region = {}
        total_w = 0
        for rid in ids:
            ws = witnesses_in.get(str(rid), [])
            w_by_region[str(rid)] = ws
            total_w += len(ws)
        comps.append({
            "id": cid,
            "component_kind": kind,
            "role_status": role_status,
            "role_counts": dict(sorted(roles.items())),
            "member_region_ids": ids,
            "region_count": len(ids),
            "merged_from_regions": len(ids) > 1,
            "merge_rule": rule,
            "witnesses_by_region": w_by_region,
            "triangle_witness_count": total_w,
            "region_witness_coverage_complete": all(
                len(w_by_region[str(rid)]) > 0 for rid in ids),
        })
    rels = {}
    for q in result.get("relations") or []:
        ca, cb = comp_of_region.get(q["a"]), comp_of_region.get(q["b"])
        if ca is None or cb is None or ca == cb:
            continue
        key = (min(ca, cb), max(ca, cb), q["relation"])
        item = rels.setdefault(key, {"a": key[0], "b": key[1], "relation": key[2],
                                     "supporting_region_pairs": 0})
        item["supporting_region_pairs"] += 1
    comp_rels = sorted(rels.values(), key=lambda x: (x["a"], x["b"], x["relation"]))
    return {
        "components": comps,
        "component_relations": comp_rels,
        "region_count": len(regions),
        "component_count": len(comps),
        "merged_region_count": sum(len(c["member_region_ids"]) - 1 for c in comps),
        "preserved_region_ids": sorted(by_id),
        "witnesses_preserved": all(
            len(c["witnesses_by_region"][str(rid)]) == len(witnesses_in.get(str(rid), []))
            for c in comps for rid in c["member_region_ids"]),
    }


def analyze_curved_surface_evidence(parts, resolution=20, up_hint=(0.0, 0.0, 1.0),
                                    radius_factor=2.2):
    """Measure curved-surface geometry evidence; never assigns bearing_surface."""
    if isinstance(parts, dict):
        parts = [parts]
    frame = ze.estimate_body_axes(parts, up_hint=up_hint)
    axes = frame["axes"]
    local_parts = ze._to_frame_parts(parts, axes)
    lo, scale = _model_bounds(local_parts)
    step = scale / float(resolution)
    tris = _tri_info(local_parts)
    area_total = 0.0
    up_area = 0.0
    up_idx = []
    normals, centers, areas = [], [], []
    for t in tris:
        a, b, c = t["a"], t["b"], t["c"]
        nraw = np.cross(b - a, c - a)
        ar = float(np.linalg.norm(nraw) * 0.5)
        if ar <= 1e-14:
            continue
        n = nraw / (2.0 * ar)
        normals.append(n); centers.append(t["centroid"]); areas.append(ar)
        area_total += ar
        if n[2] >= 0.35:
            up_area += ar
            up_idx.append(len(normals) - 1)
    if not normals:
        return {"applicability": "no_surface_triangles", "assigned_role": None,
                "role_decision": "withheld", "evidence_status": "insufficient",
                "body_frame": frame, "metrics": {}, "reasons": ["no_surface_triangles"]}
    normals = np.array(normals); centers = np.array(centers); areas = np.array(areas)
    bin_size = max(step * radius_factor, 1e-6)
    radius = radius_factor * step
    grid = {}
    for idx, c in enumerate(centers):
        key = tuple(int(math.floor(v / bin_size)) for v in c)
        grid.setdefault(key, []).append(idx)
    # Local tangent / normal continuity on upward-facing spatial neighbours.
    up_set = set(up_idx)
    pair_count, smooth_pairs, curved_pairs = 0, 0, 0
    per_tri_smooth = [0] * len(normals)
    seen = set()
    for idx in up_idx:
        c = centers[idx]
        key = tuple(int(math.floor(v / bin_size)) for v in c)
        nbrs = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    nbrs.extend(grid.get((key[0] + dx, key[1] + dy, key[2] + dz), ()))
        for j in nbrs:
            if j == idx or j not in up_set:
                continue
            edge = (idx, j) if idx < j else (j, idx)
            if edge in seen:
                continue
            if float(np.linalg.norm(centers[j] - centers[idx])) > radius:
                continue
            seen.add(edge)
            pair_count += 1
            dot = float(np.clip(np.dot(normals[idx], normals[j]), -1.0, 1.0))
            ang = math.degrees(math.acos(dot))
            if ang <= 35.0:
                smooth_pairs += 1
                per_tri_smooth[idx] += 1
                per_tri_smooth[j] += 1
            if 3.0 < ang <= 35.0:
                curved_pairs += 1
    # Upward-facing patch continuity in xy bins (spatial continuity of load surface).
    if up_idx:
        up_centers = centers[up_idx]
        up_areas = areas[up_idx]
        xy_bins = {}
        for k, c in enumerate(up_centers):
            xy_bins.setdefault((int(math.floor(c[0] / bin_size)),
                                int(math.floor(c[1] / bin_size))), 0.0)
            xy_bins[(int(math.floor(c[0] / bin_size)),
                     int(math.floor(c[1] / bin_size)))] += float(up_areas[k])
        keys = set(xy_bins)
        visited, comp_areas = set(), []
        for key in keys:
            if key in visited:
                continue
            stack = [key]; visited.add(key); comp = 0.0
            while stack:
                q = stack.pop(); comp += xy_bins[q]
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nb = (q[0] + dx, q[1] + dy)
                        if nb in keys and nb not in visited:
                            visited.add(nb); stack.append(nb)
            comp_areas.append(comp)
        largest_ratio = max(comp_areas) / max(up_area, 1e-12)
        patch_count = len(comp_areas)
        # footprint coverage relative to its own xy bbox
        xs = [k[0] for k in keys]; ys = [k[1] for k in keys]
        bbox_bins = (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1)
        plan_coverage = len(keys) / max(bbox_bins, 1)
        # upward normals directional spread (max pairwise angle among sampled up normals)
        sample = np.array([normals[i] for i in up_idx[::max(1, len(up_idx) // 60)]])
        dots = np.clip(sample @ sample.T, -1.0, 1.0)
        spread = float(math.degrees(math.acos(min(1.0, float(dots.min())))))
    else:
        largest_ratio, patch_count, plan_coverage, spread = 0.0, 0, 0.0, 0.0
    up_ratio = up_area / max(area_total, 1e-12)
    smooth_ratio = smooth_pairs / max(pair_count, 1)
    curved_ratio = curved_pairs / max(pair_count, 1)
    metrics = {
        "triangle_count": len(normals),
        "total_area": round(area_total, 6),
        "upward_area_ratio": round(up_ratio, 4),
        "normal_pair_count": pair_count,
        "smooth_pair_ratio": round(smooth_ratio, 4),
        "curved_pair_ratio": round(curved_ratio, 4),
        "upward_normal_spread_deg": round(spread, 2),
        "upward_patch_count": patch_count,
        "largest_upward_patch_ratio": round(largest_ratio, 4),
        "projected_plan_coverage": round(plan_coverage, 4),
        "grid_step": round(step, 6),
    }
    reasons = []
    if up_ratio < 0.15:
        reasons.append("upward_facing_area_below_threshold")
    if smooth_ratio < 0.75:
        reasons.append("surface_normal_continuity_below_threshold")
    if curved_ratio < 0.03:
        reasons.append("local_curvature_below_threshold")
    if largest_ratio < 0.60:
        reasons.append("upward_patch_fragmented")
    if plan_coverage < 0.35:
        reasons.append("projected_plan_coverage_below_threshold")
    sufficient = not reasons
    return {
        "applicability": "curved_surface_evidence_shadow_probe",
        "mode": "shadow", "blocking": False,
        "assigned_role": None,
        "role_decision": "withheld_pending_role_contract",
        "evidence_status": "sufficient_for_role_review" if sufficient else "insufficient",
        "body_frame": frame,
        "metrics": metrics,
        "reasons": reasons,
        "local_tangent": {"basis": "body_frame_z_up",
                          "up_facing_threshold": 0.35},
    }
