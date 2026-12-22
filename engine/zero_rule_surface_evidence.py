"""Curved-surface geometric evidence probe (withholds bearing role assignment)."""
import math

import numpy as np

from engine import zero_rule_geometry_evidence as ze
from engine.zero_rule_structure_geometry import _model_bounds, _tri_info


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
