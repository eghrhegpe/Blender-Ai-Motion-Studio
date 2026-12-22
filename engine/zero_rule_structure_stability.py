"""Round-13 independent cross-resolution stability scoring (shadow-only).

Spatial comparison uses normalised body-frame positions and witness points,
never region IDs or triangle indices.  Region->component aggregation and
curved-surface evidence live in separate modules and are re-exported here for
older callers.
"""
from collections import Counter

import numpy as np

from engine import zero_rule_geometry_evidence as ze
from engine.zero_rule_structure_geometry import _model_bounds, _tri_info

MATCH_CENTER_TOL = 0.24       # in max-extent-normalised body coordinates
WITNESS_POINT_TOL = 0.08      # witness centroid match radius, normalised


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


# Compatibility re-exports for round-13 callers.
from engine.zero_rule_structure_components import aggregate_components  # noqa: E402,F401
from engine.zero_rule_surface_evidence import analyze_curved_surface_evidence  # noqa: E402,F401
