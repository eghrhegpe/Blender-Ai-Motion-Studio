"""Evaluate the camera history and share fitted track within one fresh build."""
from bisect import bisect_left, bisect_right
from math import isfinite
import time
import numpy as np


class ViewHistory:
    """Replay only unsettled camera events, in the original accumulation order."""

    blend_seconds = .38

    def __init__(self, initial, events, ease, durations=None):
        self.ease = ease
        self.initial = np.array(initial, dtype=float)
        events = tuple(events)
        # Events arrive in timeline order; equal starts keep their original order.
        self.starts = tuple(start for _, start in events)
        if (any(not isfinite(start) for start in self.starts) or
                any(a > b for a, b in zip(self.starts, self.starts[1:]))):
            raise ValueError("Camera events need finite chronological start times")
        if durations is None:
            self.durs = tuple(self.blend_seconds for _ in self.starts)
        else:
            if len(durations) != len(self.starts):
                raise ValueError("Camera durations need one entry per event")
            self.durs = tuple(float(d) if d else self.blend_seconds for d in durations)
        self.variable = any(d != self.blend_seconds for d in self.durs)
        self.ends = tuple(start + d for start, d in zip(self.starts, self.durs))
        self.targets = []
        self.prefix = [np.array(initial, dtype=float)]
        for target, _ in events:
            view = self.prefix[-1].copy()
            aim = np.array(target, dtype=float)
            if aim.size > 1:
                # Take the short way round: 179° -> -179° is two degrees, not 358.
                # Only touch the value when it actually wraps, so the ordinary
                # near-identical cases stay bit for bit what they were.
                delta = aim[0] - view[0]
                if delta > 180. or delta < -180.:
                    aim[0] = view[0] + ((delta + 180.) % 360. - 180.)
            self.targets.append(aim)
            # Assignment to target is not equivalent in floating point.
            view += (aim - view) * self.ease(1.)
            self.prefix.append(view)
        self.targets = tuple(self.targets)

    def sample(self, t):
        if self.variable:
            # Unequal blends can overlap, so the settled prefix stops at the last
            # event that has finished; only the few live blends are replayed.
            settled = 0
            while settled < len(self.starts) and t > self.ends[settled]:
                settled += 1
            view = self.prefix[settled].copy()
            moving = 0
            for i in range(settled, len(self.starts)):
                if not t > self.starts[i]:
                    break
                fraction = (t - self.starts[i]) / self.durs[i]
                if fraction >= 1.:
                    view += (self.targets[i] - view) * self.ease(1.)
                else:
                    view += (self.targets[i] - view) * self.ease(fraction)
                    moving += 1
            return view, moving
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
