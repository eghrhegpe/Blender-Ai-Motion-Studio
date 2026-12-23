"""Matched-time cloth metrics, using original hem order and vertex identity."""
import numpy as np


def compare_hem(standing, moving, ordered_ids, *, eps=2e-6):
    """Compare XY radial pleats, not a collision or full 3D shape test.

    Signed amplitude is the projection of local radial contrast onto that of
    the matched standing control. 1 means the same projected amplitude; -1
    means inverted. It can miss distortions, so report residual and phase too.
    """
    a, b = (np.asarray(x, dtype=float) for x in (standing, moving))
    ids = np.asarray(ordered_ids)
    if (a.ndim != 2 or a.shape[1] != 3 or a.shape != b.shape
            or not np.isfinite(a).all() or not np.isfinite(b).all()
            or ids.ndim != 1 or ids.size < 3 or ids.dtype.kind not in "iu"
            or ids.min() < 0 or ids.max() >= len(a) or len(set(ids)) != len(ids)):
        raise ValueError("invalid matched cage/hem correspondence")

    def profile(x):
        xy = x[ids, :2]
        r = np.linalg.norm(xy - xy.mean(axis=0), axis=1)
        previous, following = np.roll(r, 1), np.roll(r, -1)
        phase = np.where(r > np.maximum(previous, following)+eps, 1,
                         np.where(r < np.minimum(previous, following)-eps, -1, 0))
        return r-(previous+following)/2, phase

    x, p = profile(a)
    y, q = profile(b)
    norm = np.dot(x, x)
    return {
        "standing_crests": int(np.count_nonzero(p == 1)),
        "moving_crests": int(np.count_nonzero(q == 1)),
        "retained_crests": int(np.count_nonzero((p == 1) & (q == 1))),
        "opposite_columns": int(np.count_nonzero(p*q == -1)),
        "amplitude_ratio": float(np.dot(x, y)/norm) if norm > len(x)*eps**2 else None,
        "contrast_rmse_mm": float(np.sqrt(np.mean((x-y)**2))*1000),
    }
