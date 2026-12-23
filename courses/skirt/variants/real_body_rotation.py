"""Bounded pure rotation fits for independently weighted skirt sectors.

Each column is a Blender LBS sector rotating about a fixed world-space pivot.
The unused weight belongs to the identity waist bone. No translations, scale,
pose history, source body data or Blender runtime are needed for this fit.
"""
import numpy as np


def _terms(points, weights, pivots, axes):
    points, weights, pivots, axes = map(lambda x: np.asarray(x, dtype=float),
                                        (points, weights, pivots, axes))
    if (points.ndim != 2 or points.shape[1] != 3 or not len(points)
            or weights.ndim != 2 or weights.shape[0] != len(points) or not weights.shape[1]
            or pivots.shape != (weights.shape[1], 3) or axes.shape != pivots.shape
            or not all(np.isfinite(x).all() for x in (points, weights, pivots, axes))
            or (weights < 0.).any() or (weights.sum(axis=1) > 1.+1e-7).any()):
        raise ValueError("invalid cage, axes, pivots, or LBS weights")
    length = np.linalg.norm(axes, axis=1)
    if (length < 1e-12).any():
        raise ValueError("rotation axes must be nonzero")
    unit = axes / length[:, None]
    offset = points[:, None, :] - pivots[None, :, :]
    tangent = np.cross(unit, offset)
    radial = np.cross(tangent, unit)
    return points, radial * weights[:, :, None], tangent * weights[:, :, None]


def deform(points, weights, pivots, axes, radians):
    """Apply absolute LBS rotations to rest vertices (never to a previous result)."""
    xyz, radial, tangent = _terms(points, weights, pivots, axes)
    radians = np.asarray(radians, dtype=float)
    if radians.shape != (radial.shape[1],) or not np.isfinite(radians).all():
        raise ValueError("invalid sector angles")
    return xyz + np.einsum("isc,s->ic", radial, np.cos(radians)-1.) + np.einsum(
        "isc,s->ic", tangent, np.sin(radians))


def fit(points, weights, pivots, axes, matched_delta, *, cap_deg=35.):
    """Fit moving-minus-time-matched-standing; report residual and bound hits.

    Coordinate descent minimizes each one-axis subproblem exactly by projecting
    onto its sine/cosine basis. This is diagnostic, not a convex/global solve.
    A high residual or active cap is retained as evidence, not hidden.
    """
    xyz, radial, tangent = _terms(points, weights, pivots, axes)
    target = np.asarray(matched_delta, dtype=float)
    if (target.shape != xyz.shape or not np.isfinite(target).all()
            or not np.isfinite(cap_deg) or not 0. < cap_deg <= 90.):
        raise ValueError("invalid matched teacher residual or angle cap")
    cap = np.radians(cap_deg)
    angles = np.zeros(radial.shape[1])
    rv = radial.transpose(1, 0, 2).reshape(len(angles), -1)
    tv = tangent.transpose(1, 0, 2).reshape(len(angles), -1)
    residual = target.ravel().copy()
    for sweep in range(128):
        before = angles.copy()
        for i, (r, t) in enumerate(zip(rv, tv, strict=True)):
            if t @ t < 1e-20:
                continue
            old = (np.cos(angles[i])-1.)*r + np.sin(angles[i])*t
            center = residual + old + r
            c, s = center @ r, center @ t
            candidate = float(np.clip(np.arctan2(s,c), -cap, cap))
            opts = (angles[i], candidate, -cap, cap)
            angles[i] = max(opts, key=lambda a: c*np.cos(a)+s*np.sin(a))
            residual += old-((np.cos(angles[i])-1.)*r + np.sin(angles[i])*t)
        if np.max(abs(before-angles)) < 1e-10:
            break
    return {"radians": angles.tolist(), "capped": bool((abs(angles) >= cap-1e-8).any()),
            "observable_rank": int(np.linalg.matrix_rank(tv)),
            "sweeps": sweep+1,
            "teacher_rms_mm": float(np.linalg.norm(target)/np.sqrt(len(xyz))*1000),
            "fitted_rms_mm": float(np.linalg.norm(residual)/np.sqrt(len(xyz))*1000)}


def pose_angles(trained_radians, flexion_degrees):
    """Absolute activation: an extension or a return to 0° is always rest."""
    if not np.isfinite(flexion_degrees):
        raise ValueError("pose angle must be finite")
    t = float(np.clip((flexion_degrees - 10.) / 40., 0., 1.))
    return np.asarray(trained_radians, dtype=float) * (t*t*(3.-2.*t))
