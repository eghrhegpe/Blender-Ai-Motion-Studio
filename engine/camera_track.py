"""Share the fitted camera track only inside one fresh studio build."""
import time
import numpy as np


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
