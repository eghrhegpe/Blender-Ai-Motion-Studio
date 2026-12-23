# -*- coding: utf-8 -*-
"""Linear-blend-skinning inverse: turn a *corrected* posed mesh back into a rest-space delta.

Why: the Blender-native way to author a corrective shape is to sculpt it in the deformed
pose (e.g. with Corrective Smooth) and then store the result as a shape key. A shape key
lives in rest space, so the posed correction has to be un-skinned first.

For a vertex with skinning matrix S (rest -> pose, armature space), the shape-key delta that
reproduces a corrected position p' is

    d0 = S^-1 p' - p0

which is exact where S is invertible (a single bone, or a set of bones sharing one transform)
and a first-order approximation where several bones blend, which is precisely the regime a
smooth corrective lives in.

Pure NumPy, no bpy: the arithmetic is unit-tested on synthetic two-bone cases.
"""
from __future__ import annotations

import numpy as np


def blend_matrices(weights: np.ndarray, mats: np.ndarray) -> np.ndarray:
    """(n,b) weights x (b,4,4) matrices -> (n,4,4) per-vertex blended matrix."""
    weights = np.asarray(weights, dtype=np.float64)
    mats = np.asarray(mats, dtype=np.float64)
    if weights.ndim != 2 or mats.ndim != 3 or weights.shape[1] != mats.shape[0]:
        raise ValueError(f"weights {weights.shape} do not match matrices {mats.shape}")
    return np.einsum("nb,bij->nij", weights, mats)


def skin_matrices(weights: np.ndarray, pose_bone_mats: np.ndarray, rest_bone_mats: np.ndarray) -> np.ndarray:
    """Per-vertex rest->pose matrix: sum_b w_b * (pose_b @ rest_b^-1)."""
    # NOTE: this is pose @ inv(rest), i.e. einsum("bij,bjk->bik"). An earlier version summed
    # the wrong index pair and computed pose @ inv(rest)^T — invisible on pure rotations
    # (R^T == R^-1) and worth ~1.9 m of error on a real rig with non-orthogonal rest matrices.
    rel = np.einsum("bij,bjk->bik", np.asarray(pose_bone_mats, dtype=np.float64),
                    np.linalg.inv(np.asarray(rest_bone_mats, dtype=np.float64)))
    return blend_matrices(weights, rel)


def apply(mats: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Apply (n,4,4) affine matrices to (n,3) points."""
    points = np.asarray(points, dtype=np.float64)
    return np.einsum("nij,nj->ni", mats[:, :3, :3], points) + mats[:, :3, 3]


def rest_delta(posed_corrected: np.ndarray, rest: np.ndarray, mats: np.ndarray) -> np.ndarray:
    """Rest-space shape-key delta reproducing the corrected posed positions."""
    back = apply(np.linalg.inv(np.asarray(mats, dtype=np.float64)), np.asarray(posed_corrected, dtype=np.float64))
    return back - np.asarray(rest, dtype=np.float64)


def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, float(x)))
    return x * x * (3.0 - 2.0 * x)


def ramp(angle_deg: float, full_deg: float) -> float:
    """Shape-key weight as a function of flexion: 0 at rest, 1 from `full_deg` on."""
    if full_deg <= 0:
        raise ValueError("full_deg must be positive")
    return smoothstep(float(angle_deg) / float(full_deg))