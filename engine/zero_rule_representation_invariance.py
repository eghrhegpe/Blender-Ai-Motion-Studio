"""Round-14 standalone representation-invariance helpers (shadow-only).

The round-12/13 prototype estimates the up axis with ``up_hint``, but leaves
the two in-plane axes to face-normal cluster order.  A rigid rotation about a
non-axis direction can therefore permute/rotate the in-plane frame and change
how the voxel grid intersects the same solid.  This module adds a rotation-
equivariant in-plane frame (area-weighted triangle-centroid PCA + skewness
sign) and an opt-in analysis wrapper.  It never changes production detectors or
the historical default of ``analyze_geometry_evidence``.
"""
import numpy as np

from engine import zero_rule_geometry_evidence as ze
from engine.zero_rule_structure_geometry import tri_infos

IN_PLANE_EIG_TIE_MARGIN = 0.02  # diagnostic only; not used for classification
ORIENTATION_SIGN_BIAS_MIN = 0.02  # diagnostic only


def _triangle_centroids_and_areas(parts):
    rows = tri_infos(parts)
    centroids, areas = [], []
    for row in rows:
        n = np.cross(row["b"] - row["a"], row["c"] - row["a"])
        area = float(np.linalg.norm(n) * 0.5)
        if area > 1e-14:
            centroids.append(row["centroid"])
            areas.append(area)
    if not centroids:
        return np.zeros((0, 3)), np.zeros(0)
    return np.array(centroids, float), np.array(areas, float)


def canonical_body_frame(parts, up_hint=(0.0, 0.0, 1.0)):
    """Return a rotation-equivariant body frame plus explicit ambiguity flags.

    Up direction still follows the estimated up axis / ``up_hint`` (a known
    boundary, not hidden).  In the plane perpendicular to up, the x axis is the
    principal direction of area-weighted triangle centroids; its sign follows
    the normalised third moment (skewness).  Near-isotropic footprints or
    near-zero skew are reported as ambiguous instead of being treated as solved.
    """
    if isinstance(parts, dict):
        parts = [parts]
    base = ze.estimate_body_axes(parts, up_hint=up_hint)
    z = np.array(base["up_axis"], float)
    z /= max(float(np.linalg.norm(z)), 1e-12)
    centroids, weights = _triangle_centroids_and_areas(parts)
    if len(centroids) == 0:
        return {
            "axes": [list(a) for a in base["axes"]],
            "up_axis": z.tolist(),
            "method": "up_only_fallback",
            "up_method": base["method"],
            "up_hint": list(base["up_hint"]),
            "metrics": {"in_plane_eigen_ratio": None, "in_plane_axis_margin": None,
                        "orientation_bias": None},
            "ambiguity": {"in_plane_eigen_tie": True, "orientation_sign_weak": True},
        }
    mean = (centroids * weights[:, None]).sum(0) / weights.sum()
    d = centroids - mean
    d = d - np.outer(d @ z, z)
    cov = (d * weights[:, None]).T @ d / weights.sum()
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1]
    l1, l2 = float(vals[order[0]]), float(vals[order[1]]) if len(order) > 1 else 0.0
    x = vecs[:, order[0]]
    x = x - float(x @ z) * z
    nx = float(np.linalg.norm(x))
    if nx <= 1e-12:
        x = np.array([1.0, 0.0, 0.0])
        x = x - float(x @ z) * z
        nx = float(np.linalg.norm(x))
        if nx <= 1e-12:
            x = np.array([0.0, 1.0, 0.0])
            x = x - float(x @ z) * z
            nx = float(np.linalg.norm(x))
    x = x / max(nx, 1e-12)
    proj_x = d @ x
    std_x = float(np.std(proj_x))
    skew = float(np.sum(weights * proj_x ** 3) / weights.sum())
    bias = skew / max(std_x ** 3, 1e-12)
    if bias < 0:
        x = -x
    y = np.cross(z, x)
    y /= max(float(np.linalg.norm(y)), 1e-12)
    margin = (l1 - l2) / max(l1, 1e-12)
    return {
        "axes": [x.tolist(), y.tolist(), z.tolist()],
        "up_axis": z.tolist(),
        "method": "canonical_plan_pca",
        "up_method": base["method"],
        "up_hint": list(base["up_hint"]),
        "metrics": {
            "in_plane_eigen_ratio": round(l1 / max(l2, 1e-12), 4) if l1 > 0 else None,
            "in_plane_axis_margin": round(float(margin), 4),
            "orientation_bias": round(float(bias), 5),
        },
        "ambiguity": {
            "in_plane_eigen_tie": bool(margin < IN_PLANE_EIG_TIE_MARGIN),
            "orientation_sign_weak": bool(abs(bias) < ORIENTATION_SIGN_BIAS_MIN),
        },
    }


def analyze_with_canonical_frame(parts, resolution=16, sampling="hybrid",
                                 connectivity=8, up_hint=(0.0, 0.0, 1.0),
                                 grid_phase=(0.0, 0.0, 0.0), grid_supersample=1,
                                 role_margin=0.0, return_cell_sets=False,
                                 interval_tolerance=None, extent_trim=0.0):
    """Run the round-12 geometry probe in the canonical in-plane frame."""
    if isinstance(parts, dict):
        parts = [parts]
    frame = canonical_body_frame(parts, up_hint=up_hint)
    result = ze.analyze_geometry_evidence(
        parts, resolution=resolution, sampling=sampling, connectivity=connectivity,
        estimate_frame=False, body_axes=frame["axes"], up_hint=up_hint,
        grid_phase=grid_phase, grid_supersample=grid_supersample,
        role_margin=role_margin, return_cell_sets=return_cell_sets,
        interval_tolerance=interval_tolerance, extent_trim=extent_trim)
    result["body_frame"] = frame
    return result


def structural_signature(result):
    """Compact interpretation signature independent of region ids."""
    roles = {}
    for region in result.get("regions", []):
        role = region.get("role", "unknown")
        roles[role] = roles.get(role, 0) + 1
    unresolved = roles.get("unresolved", 0)
    return {
        "region_count": len(result.get("regions", [])),
        "roles": dict(sorted(roles.items())),
        "unresolved_count": unresolved,
    }

def alternative_frames(frame):
    """Enumerate proper right-handed frame alternatives implied by ambiguity.

    Candidate axes are generated only by rotations in SO(3): a sign ambiguity
    flips both in-plane axes (180 deg about z), and an eigenvalue tie swaps the
    in-plane axes via +/-90 deg rotations.  No mirror reflection is emitted;
    every candidate must have orthonormal unit axes and determinant +1.
    """
    x, y, z = (np.array(axis, float) for axis in frame["axes"])
    amb = frame.get("ambiguity") or {}
    variants = [("base", [x, y, z])]
    if amb.get("orientation_sign_weak"):
        variants.append(("rotate_180", [-x, -y, z]))
    if amb.get("in_plane_eigen_tie"):
        variants.append(("rotate_90", [y, -x, z]))
        variants.append(("rotate_minus_90", [-y, x, z]))
    out = []
    for label, axes in variants:
        matrix = np.array(axes, float)
        det = float(np.linalg.det(matrix))
        if abs(det - 1.0) > 1e-6:
            raise ValueError(f"non right-handed candidate frame {label}: det={det}")
        out.append({"label": label, "axes": [a.tolist() for a in axes],
                    "determinant": round(det, 8)})
    return out
