"""Evaluate the camera history and share fitted track within one fresh build."""
from bisect import bisect_left, bisect_right
from math import isfinite
import time
import numpy as np


class ViewHistory:
    """Replay only unsettled camera events, in the original accumulation order."""

    blend_seconds = .38

    def __init__(self, initial, events, ease):
        self.ease = ease
        events = tuple(events)
        # Events arrive in timeline order; equal starts keep their original order.
        self.starts = tuple(start for _, start in events)
        if (any(not isfinite(start) for start in self.starts) or
                any(a > b for a, b in zip(self.starts, self.starts[1:]))):
            raise ValueError("Camera events need finite chronological start times")
        self.ends = tuple(start + self.blend_seconds for start in self.starts)
        self.targets = tuple(np.array(target, dtype=float) for target, _ in events)
        self.prefix = [np.array(initial, dtype=float)]
        for target in self.targets:
            view = self.prefix[-1].copy()
            # Assignment to target is not equivalent in floating point.
            view += (target - view) * self.ease(1.)
            self.prefix.append(view)

    def sample(self, t):
        active_end = bisect_left(self.starts, t)  # legacy test is strictly t > start
        count = min(active_end, bisect_right(self.ends, t))
        # Addition in ends and subtraction in the old expression can round
        # differently at the boundary. Only skip fractions the old easing clamps
        # to 1; do not assume the polynomial stays monotonic in rounding noise.
        while count and (t - self.starts[count - 1]) / self.blend_seconds < 1.:
            count -= 1
        view = self.prefix[count].copy()
        for i in range(count, active_end):
            view += (self.targets[i] - view) * self.ease((t - self.starts[i]) / self.blend_seconds)
        return view, active_end - count


def run_track(work, mode, frames, fit):
    if not mode:
        return fit()

    path = work / ".camera-track.npy"
    started = time.perf_counter()
    if mode == "write":
        track = fit()
        temporary = path.with_suffix(".tmp")
        with temporary.open("xb") as stream:
            np.save(stream, track, allow_pickle=False)
        temporary.replace(path)
    elif mode == "read":
        try:
            with path.open("rb") as stream:
                track = np.load(stream, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            raise ValueError("Invalid run camera track; rebuild the course") from exc
        if (not isinstance(track, np.ndarray) or track.shape != (frames, 3)
                or track.dtype not in (np.dtype(float), np.dtype(int)) or not np.isfinite(track).all()):
            raise ValueError("Invalid run camera track; rebuild the course")
    else:
        raise ValueError(f"Unknown run camera track mode: {mode}")
    print(f"camera_track {mode}: {frames} frames, {time.perf_counter()-started:.3f}s", flush=True)
    return track
