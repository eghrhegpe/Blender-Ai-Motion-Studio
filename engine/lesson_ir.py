"""Compile teaching cues into immutable, frame-addressable presentation samples."""
from bisect import bisect_right
from dataclasses import dataclass
from scene import S, starts, duration
from timeline import FPS, Cue, starts12, state, last, total
import perf


@dataclass(frozen=True)
class Sample:
    step: int
    local: int
    cue: Cue | None
    phase: float
    scene_time: float


def sample(frame):
    perf.inc('ir.sample')
    if not 0 <= frame < round(total * FPS):
        raise IndexError(frame)
    i = bisect_right(starts12, frame) - 1
    if i < 0 or frame >= round(last * FPS):
        return None  # Both bookends show the finished asset.
    local = frame - starts12[i]
    cue, q = state(i, local)
    return Sample(i, local, cue, q, starts[i] + q * duration(S[i]['op']) / 2)


def snapshot(i, q):
    """Index into Blender snapshots, including the empty scene at zero."""
    op = S[i]['op']
    if op in ('ADD', 'CYL', 'TOR', 'SEG', 'CIRC', 'PLANE'):
        return i + int(q >= .85)
    if op == 'SUBDIVIDE':
        return i + int(q >= .85)
    if op == 'CUT':
        return i + int(q >= 1.12)
    if op in ('I', 'E', 'BEVEL', 'PS', 'SOFT', 'TS', 'PG', 'PGF', 'CREASE', 'FILL', 'DELETE_FACE', 'BRIDGE') or (op in ('S', 'G') and S[i]['in_edit']):
        return i + int(q >= .48)
    if op == 'SPIN':
        # Blender captures one snapshot per step, so the sweep itself has no intermediate geometry:
        # keep the starting profile on screen for the whole key sequence and commit the swept result
        # at 85% (same threshold the primitives use), otherwise the view jumps to the finished tube at q=0.
        return i + int(q >= .85)
    if op == 'ARRAY':
        return i + int(q >= 1.15)  # all fixed-count/offset controls have been set
    if op in ('APPLY', 'MIRROR', 'SOLIDIFY', 'ROUND', 'MODUP', 'ECREASE', 'VCREASE'):
        return i + int(q >= .55)
    return i + 1
