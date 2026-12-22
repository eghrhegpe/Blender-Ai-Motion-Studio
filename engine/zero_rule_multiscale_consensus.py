"""Round-15 multiscale structural consensus (standalone shadow research).

Runs component-level observations at several sampling resolutions and preserves
each scale's evidence and conflicts.  It does not majority-vote a role: a
consensus kind is emitted only when at least two scales support it and every
supporting scale agrees on a non-ambiguous kind; conflicts and missing scales
remain explicit withholdings.  No production module imports this file.
"""
import time
from collections import Counter

import numpy as np

from engine.zero_rule_representation_invariance import analyze_with_canonical_frame
from engine.zero_rule_structure_components import aggregate_components
from engine.zero_rule_structure_stability import MATCH_CENTER_TOL, _region_spatial_index

AMBIGUOUS_KIND_MARKERS = ("mixed_", "unresolved")


def _component_index(result, parts):
    """Normalised component centroids/kinds derived from the existing region ledger."""
    spatial = _region_spatial_index(result, parts)
    agg = aggregate_components(result)
    out = []
    for comp in agg["components"]:
        members = [spatial[rid] for rid in comp["member_region_ids"] if rid in spatial]
        if not members:
            continue
        weights = np.array([max(1, len(m["points"]) if m["points"] is not None else 0)
                            for m in members], float)
        centers = np.array([m["center"] for m in members], float)
        center = np.average(centers, axis=0, weights=weights)
        sizes = np.array([m["size"] for m in members], float)
        out.append({
            "component_id": comp["id"],
            "component_kind": comp["component_kind"],
            "role_status": comp["role_status"],
            "region_ids": list(comp["member_region_ids"]),
            "region_count": comp["region_count"],
            "triangle_witness_count": comp["triangle_witness_count"],
            "witnesses_preserved": bool(agg["witnesses_preserved"]),
            "center": center,
            "size": sizes.max(0),
        })
    return out, agg


def collect_observations(parts, resolutions=(16, 18, 24, 32), sampling="hybrid",
                         connectivity=8, up_hint=(0.0, 0.0, 1.0),
                         grid_phase=(0.0, 0.0, 0.0)):
    """Run one geometry observation per resolution; preserve full result objects."""
    observations = []
    for res in resolutions:
        t0 = time.perf_counter()
        result = analyze_with_canonical_frame(
            parts, resolution=res, sampling=sampling, connectivity=connectivity,
            up_hint=up_hint, grid_phase=grid_phase)
        elapsed = (time.perf_counter() - t0) * 1000.0
        components, agg = _component_index(result, parts)
        kinds = Counter(c["component_kind"] for c in components)
        roles = Counter(r.get("role") for r in result.get("regions", []))
        observations.append({
            "resolution": res,
            "elapsed_ms": round(elapsed, 1),
            "result": result,
            "components": components,
            "summary": {
                "resolution": res,
                "applicability": result.get("applicability"),
                "region_count": len(result.get("regions", [])),
                "component_count": len(components),
                "component_kind_counts": dict(sorted(kinds.items())),
                "role_counts": dict(sorted(roles.items())),
                "unresolved_region_count": roles.get("unresolved", 0),
                "witnesses_preserved": bool(agg["witnesses_preserved"]),
                "elapsed_ms": round(elapsed, 1),
            },
        })
    return observations


def _cluster_observations(observations):
    clusters = []
    for oi, obs in enumerate(observations):
        res = obs["resolution"]
        ordered = sorted(obs["components"],
                         key=lambda c: (-int(c["triangle_witness_count"]),
                                        -int(c["region_count"]),
                                        str(c["component_kind"]), int(c["component_id"])))
        for comp in ordered:
            best = None
            for ci, cluster in enumerate(clusters):
                if res in cluster["support_resolutions"]:
                    continue
                dist = float(np.linalg.norm(comp["center"] - cluster["_mean"]))
                if dist <= MATCH_CENTER_TOL and (best is None or dist < best[0]):
                    best = (dist, ci)
            member = {
                "resolution": res,
                "observation_index": oi,
                "component_id": comp["component_id"],
                "component_kind": comp["component_kind"],
                "role_status": comp["role_status"],
                "region_ids": comp["region_ids"],
                "region_count": comp["region_count"],
                "triangle_witness_count": comp["triangle_witness_count"],
                "witnesses_preserved": comp["witnesses_preserved"],
            }
            if best is None:
                clusters.append({
                    "_mean": comp["center"].copy(),
                    "_centers": [comp["center"].copy()],
                    "support_resolutions": {res},
                    "members": [member],
                })
            else:
                dist, ci = best
                member["center_distance"] = round(dist, 4)
                cluster = clusters[ci]
                cluster["members"].append(member)
                cluster["support_resolutions"].add(res)
                cluster["_centers"].append(comp["center"].copy())
                cluster["_mean"] = np.mean(cluster["_centers"], axis=0)
    return clusters


def consensus_from_observations(observations):
    """Aggregate scale observations while preserving conflicts and missing scales."""
    if not observations:
        return {"components": [], "summary": {
            "observations": 0, "cluster_count": 0, "unanimous_count": 0,
            "unanimous_partial_count": 0, "conflicted_count": 0,
            "withheld_single_scale_count": 0, "withheld_ambiguous_kind_count": 0,
            "unresolved_count": 0, "full_support_clusters": 0,
            "coverage_mean": None, "spatial_spread_mean": None,
            "consensus_kind_counts": {}, "single_scale_component_total": 0,
            "elapsed_ms": 0.0}}
    all_res = sorted({obs["resolution"] for obs in observations})
    raw = _cluster_observations(observations)
    components = []
    for cid, raw_c in enumerate(sorted(
            raw, key=lambda c: (float(c["_mean"][2]), float(c["_mean"][0]),
                                float(c["_mean"][1])))):
        members = sorted(raw_c["members"], key=lambda m: (m["resolution"], m["component_id"]))
        support = sorted(raw_c["support_resolutions"])
        kinds = Counter(m["component_kind"] for m in members)
        coverage = round(len(support) / float(len(all_res)), 4)
        mean = raw_c["_mean"]
        spread = max(float(np.linalg.norm(c - mean)) for c in raw_c["_centers"])
        if len(kinds) > 1:
            status, consensus_kind = "conflicted", None
        else:
            only = next(iter(kinds))
            if any(marker in only for marker in AMBIGUOUS_KIND_MARKERS):
                status, consensus_kind = "withheld_ambiguous_kind", None
            elif len(support) < 2:
                status, consensus_kind = "withheld_single_scale", None
            elif coverage < 1.0:
                status, consensus_kind = "unanimous_partial", only
            else:
                status, consensus_kind = "unanimous", only
        components.append({
            "id": cid,
            "status": status,
            "consensus_kind": consensus_kind,
            "withheld": consensus_kind is None,
            "kind_counts": dict(sorted(kinds.items())),
            "kind_candidates": sorted(kinds),
            "support_resolutions": support,
            "missing_resolutions": [r for r in all_res if r not in support],
            "coverage": coverage,
            "center": [round(float(x), 4) for x in mean],
            "spatial_spread": round(spread, 4),
            "members": members,
        })
    counts = Counter(c["status"] for c in components)
    final_kinds = Counter(c["consensus_kind"] for c in components
                          if c["consensus_kind"] is not None)
    summary = {
        "observations": len(observations),
        "resolutions": all_res,
        "cluster_count": len(components),
        "unanimous_count": counts.get("unanimous", 0),
        "unanimous_partial_count": counts.get("unanimous_partial", 0),
        "conflicted_count": counts.get("conflicted", 0),
        "withheld_single_scale_count": counts.get("withheld_single_scale", 0),
        "withheld_ambiguous_kind_count": counts.get("withheld_ambiguous_kind", 0),
        "unresolved_count": sum(1 for c in components
                                if all(m["component_kind"].startswith("unresolved")
                                       for m in c["members"])),
        "withheld_total": sum(1 for c in components if c["withheld"]),
        "full_support_clusters": sum(1 for c in components if c["coverage"] == 1.0),
        "coverage_mean": round(float(np.mean([c["coverage"] for c in components])), 4),
        "spatial_spread_mean": round(float(np.mean(
            [c["spatial_spread"] for c in components])), 4),
        "consensus_kind_counts": dict(sorted(final_kinds.items())),
        "single_scale_component_total": sum(len(obs["components"]) for obs in observations),
        "elapsed_ms": round(sum(float(obs.get("elapsed_ms") or 0.0)
                                for obs in observations), 1),
    }
    return {"components": components, "summary": summary}


def multiscale_structural_consensus(parts, resolutions=(16, 18, 24, 32),
                                    sampling="hybrid", connectivity=8,
                                    up_hint=(0.0, 0.0, 1.0),
                                    grid_phase=(0.0, 0.0, 0.0)):
    """Convenience API: observe each scale then aggregate with ambiguity preserved."""
    observations = collect_observations(
        parts, resolutions=resolutions, sampling=sampling,
        connectivity=connectivity, up_hint=up_hint, grid_phase=grid_phase)
    consensus = consensus_from_observations(observations)
    consensus["observations"] = [obs["summary"] for obs in observations]
    consensus["sampling"] = sampling
    consensus["connectivity"] = connectivity
    return consensus


def _consensus_key(comp):
    if comp.get("consensus_kind") is not None:
        return "kind:" + comp["consensus_kind"]
    return "withheld:" + comp["status"]


def compare_consensus(cons_a, cons_b):
    """ID-free spatial agreement between two consensus descriptions."""
    a = cons_a.get("components") or []
    b = cons_b.get("components") or []
    cand = []
    for ia, ca in enumerate(a):
        pa = np.array(ca["center"], float)
        for ib, cb in enumerate(b):
            if _consensus_key(ca) != _consensus_key(cb):
                continue
            d = float(np.linalg.norm(pa - np.array(cb["center"], float)))
            if d <= MATCH_CENTER_TOL:
                cand.append((d, ia, ib))
    cand.sort()
    used_a, used_b, pairs = set(), set(), []
    for d, ia, ib in cand:
        if ia in used_a or ib in used_b:
            continue
        used_a.add(ia); used_b.add(ib)
        pairs.append((ia, ib, d))
    units = len(a) + len(b)
    s = 1.0 if units == 0 else 2.0 * len(pairs) / float(units)
    return {
        "S": round(s, 4),
        "components_a": len(a), "components_b": len(b),
        "matched": len(pairs),
        "matched_pairs": [{"a": ia, "b": ib, "distance": round(d, 4)}
                          for ia, ib, d in pairs],
    }