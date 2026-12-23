"""Pure-NumPy geometry primitives for the Anny foot-to-last experiment.

The functions intentionally avoid Blender so they can be unit-tested under the
repository's fast test suite.  They are the reusable part of the "human surface
-> simple clothing control grid" method: horizontal sections, angular outer
envelope sampling, circular smoothing, pitch and lower-boundary envelopes.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


def smoothstep(x: np.ndarray | float) -> np.ndarray | float:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def circular_gaussian_smooth(values: np.ndarray, sigma_samples: float = 1.2) -> np.ndarray:
    """Smooth a cyclic angular signal without a seam at theta=0/2pi."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n < 3 or sigma_samples <= 0:
        return values.copy()
    radius = max(1, int(math.ceil(3.0 * sigma_samples)))
    offsets = np.arange(-radius, radius + 1)
    kernel = np.exp(-0.5 * (offsets / sigma_samples) ** 2)
    kernel /= kernel.sum()
    padded = np.concatenate([values[-radius:], values, values[:radius]])
    return np.convolve(padded, kernel, mode="valid")


def circular_max_filter(values: np.ndarray, width: int = 3) -> np.ndarray:
    """Cyclic local maximum; used to fill narrow toe-web valleys without
    erasing the longitudinal toe/heel extents the way Gaussian smoothing does."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if width < 3 or n < 3:
        return values.copy()
    half = width // 2
    padded = np.concatenate([values[-half:], values, values[:half]])
    out = np.empty(n, dtype=float)
    for i in range(n):
        out[i] = np.max(padded[i:i + width])
    return out


def section_segments(vertices: np.ndarray, triangles: np.ndarray, z: float) -> np.ndarray:
    """Return triangle-plane intersection segments at horizontal plane z.

    The caller must choose z away from raw vertex heights.  Every crossed
    triangle contributes one segment; duplicate edges from adjacent triangles
    are harmless for radial envelope tests.
    """
    v = np.asarray(vertices, dtype=float)
    tri = np.asarray(triangles, dtype=np.int64)
    if len(tri) == 0:
        return np.empty((0, 2, 2), dtype=float)
    out = []
    for face in tri:
        hits = []
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            pa, pb = v[a], v[b]
            ha, hb = pa[2] - z, pb[2] - z
            if (ha < 0) == (hb < 0):
                continue
            t = ha / (ha - hb)
            hits.append(pa + t * (pb - pa))
        if len(hits) == 2:
            out.append((hits[0][:2], hits[1][:2]))
    return np.asarray(out, dtype=float).reshape(-1, 2, 2)


def radial_ray_segment_t(segments: np.ndarray, center: Sequence[float], theta: float) -> float:
    """Farthest positive ray intersection with an unordered set of 2D segments."""
    if len(segments) == 0:
        return math.nan
    o = np.asarray(center, dtype=float)
    d = np.array([math.cos(theta), math.sin(theta)])
    a = segments[:, 0, :]
    e = segments[:, 1, :] - a
    denom = d[0] * e[:, 1] - d[1] * e[:, 0]
    valid = np.abs(denom) > 1e-12
    if not np.any(valid):
        return math.nan
    aa, ee, dd = a[valid], e[valid], denom[valid]
    ao = aa - o
    t = (ao[:, 0] * ee[:, 1] - ao[:, 1] * ee[:, 0]) / dd
    u = (ao[:, 0] * d[1] - ao[:, 1] * d[0]) / dd
    hit = (t > 1e-7) & (u >= -1e-7) & (u <= 1.0 + 1e-7)
    if not np.any(hit):
        return math.nan
    return float(np.max(t[hit]))


def sample_outer_radii(
    segments: np.ndarray,
    center: Sequence[float],
    count: int = 32,
    smooth_sigma: float = 1.2,
    dilation: int = 0,
) -> np.ndarray:
    """Sample the farthest radial envelope of all section contours.

    Separate toe islands are intentionally merged by taking the outer ray
    intersection.  Circular smoothing removes toe gaps and small scan noise.
    """
    theta = np.linspace(0.0, 2.0 * math.pi, count, endpoint=False)
    radii = np.full(count, math.nan)
    for i, ang in enumerate(theta):
        radii[i] = radial_ray_segment_t(segments, center, ang)
    if not np.any(np.isfinite(radii)):
        raise ValueError("no radial section intersection")
    if not np.all(np.isfinite(radii)):
        valid = np.isfinite(radii)
        idx = np.arange(count)
        radii = np.interp(idx, idx[valid], radii[valid], period=count)
    if dilation > 0:
        radii = circular_max_filter(radii, 2 * dilation + 1)
    return circular_gaussian_smooth(radii, smooth_sigma)


def rings_to_quads(ring_count: int, angular_count: int) -> np.ndarray:
    """Quad indices for a cyclic ring loft.

    Face orientation is corrected later by bmesh; this only defines topology.
    """
    faces = []
    for r in range(ring_count - 1):
        for j in range(angular_count):
            a = r * angular_count + j
            b = r * angular_count + (j + 1) % angular_count
            c = (r + 1) * angular_count + (j + 1) % angular_count
            d = (r + 1) * angular_count + j
            faces.append((a, b, c, d))
    return np.asarray(faces, dtype=np.int64)


def pitch_transform(
    vertices: np.ndarray,
    angle_deg: float,
    pivot_y: float,
    pivot_z: float = 0.0,
) -> np.ndarray:
    """Rigid X-axis pitch about the ball/ankle pivot; negative angle raises heel."""
    v = np.asarray(vertices, dtype=float).copy()
    theta = math.radians(angle_deg)
    c, s = math.cos(theta), math.sin(theta)
    y = v[:, 1] - pivot_y
    z = v[:, 2] - pivot_z
    v[:, 1] = pivot_y + y * c - z * s
    v[:, 2] = pivot_z + y * s + z * c
    return v


def heel_weight(y: np.ndarray, y_toe: float, y_heel: float) -> np.ndarray:
    """1 at heel and 0 at toe for a smooth longitudinal wedge."""
    return smoothstep((y_toe - y) / max(1e-9, y_toe - y_heel))


def lower_envelope(y: np.ndarray, z: np.ndarray, query_y: np.ndarray, bins: int = 48) -> np.ndarray:
    """Lower z envelope of a foot cloud as a function of longitudinal y.

    Used to place an outsole just under the sock without relying on a flat
    anatomical ground after pitch.  Missing bins are interpolated.
    """
    y = np.asarray(y, dtype=float)
    z = np.asarray(z, dtype=float)
    q = np.asarray(query_y, dtype=float)
    if len(y) == 0:
        raise ValueError("lower envelope needs foot vertices")
    edges = np.linspace(float(y.min()), float(y.max()), bins + 1)
    idx = np.clip(np.digitize(y, edges) - 1, 0, bins - 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    mins = np.full(bins, np.nan)
    for b in range(bins):
        values = z[idx == b]
        if len(values):
            mins[b] = float(np.min(values))
    valid = np.isfinite(mins)
    if not np.any(valid):
        raise ValueError("no lower-envelope bins")
    return np.interp(q, centers[valid], mins[valid])


def perimeter(points_xy: np.ndarray) -> float:
    """Closed polygon perimeter; points are ordered by angle."""
    p = np.asarray(points_xy, dtype=float)
    if len(p) < 3:
        return 0.0
    q = np.roll(p, -1, axis=0)
    return float(np.sum(np.linalg.norm(q - p, axis=1)))
