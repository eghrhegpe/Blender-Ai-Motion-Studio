"""Nearest edit-cage movement with the same exact tie order in smaller batches."""
import numpy as np


def nearest_cage_motion(pos, cage, origins):
    motion = cage - origins
    rows = np.empty_like(pos, dtype=motion.dtype)
    for start in range(0, len(pos), 1024):
        batch = pos[start:start+1024]
        nearest = ((batch[:, None, :] - cage[None, :, :])**2).sum(-1).argmin(1)
        rows[start:start+len(batch)] = motion[nearest]
    return rows
