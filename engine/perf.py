"""Process-level operation counters for the performance microscope.

Production code only calls ``inc(name)`` at architecture-significant points
(mesh uploads, full-screen draws, font loads, history scans ...).  A dict
update per event is cheap enough to stay enabled in normal builds, and the
counts are deterministic: they do not depend on machine speed or load.

Probes and tests read them through ``snapshot()`` / ``reset()``.
"""

from collections import defaultdict
import time

_counts = defaultdict(int)


def inc(name, n=1):
    """Add ``n`` to counter ``name``.  Never raises; safe inside hot loops."""
    _counts[name] += n


def get(name):
    return _counts.get(name, 0)


def snapshot():
    """Return a plain dict copy of every counter recorded since reset()."""
    return dict(sorted(_counts.items()))


def reset():
    _counts.clear()


class timer:
    """Wall-clock context manager: ``with timer() as t: ...; t.elapsed``."""

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.elapsed = time.perf_counter() - self.t0
        return False


def measure(fn, *args, **kwargs):
    """Run ``fn`` once and return ``(result, elapsed_seconds)``."""
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, time.perf_counter() - t0