"""Sparse offline projection of the same presentation samples used by cut.shot."""
import numpy as np
import overlay
from film import data, snaps
from lesson_ir import sample, snapshot
from timeline import FPS, total, starts12, counts, events


def compile_track(pieces, frames):
    track = []
    previous = None
    times = set()
    for frame in range(round(total * FPS)):
        m = sample(frame)
        if m is None or m.scene_time in times:
            continue
        times.add(m.scene_time)
        i, q, rows, _, _ = data(m.scene_time)
        assert i == m.step
        snap = snapshot(i, q)
        assert len(rows) == len(snaps[snap])
        vertices = None
        selection = [[], [], []]
        if rows:
            key = frames[snap-1][-1][0]
            base, edges, tris = pieces[key][:3]
            points = rows[-1][:, :3]
            xyz = np.array(base)
            if tris:
                ids = np.array(tris)[:, :3].reshape(-1)
                xyz[ids] = points
                if not np.allclose(xyz[ids], points, atol=1e-6):
                    raise ValueError(f'Inconsistent indexed surface at frame {frame}')
            else:
                xyz = points[::3]
            if not np.allclose(xyz, base, atol=1e-7, rtol=0):
                vertices = xyz.round(7).tolist()
            edit = overlay.editstate(i, q)
            if edit and len(edit[1]) == len(base) and len(edit[2]) == len(edges):
                selection = edit[-1]
        pose = [i, snap, vertices, selection]
        if pose != previous:
            track.append([frame, *pose])
            previous = pose
    steps = [dict(start=start, length=count, cues=[[c.frame,c.text] for c in row])
             for start,count,row in zip(starts12,counts,events)]
    return dict(version=1, fps=FPS, length=round(total*FPS), steps=steps, track=track)
