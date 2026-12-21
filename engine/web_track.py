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
    mesh_key = None
    last_row = None
    last_vertices = None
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
            if key != mesh_key:
                mesh_key = key
                base_array = np.array(base)
                ids = np.array(tris)[:, :3].reshape(-1) if tris else None
                last_row = None
            # Film keeps unchanged rows by identity. Reuse only the previous
            # projection for the same mesh key and exact row array; cues and
            # selections must still be sampled on every call.
            row = rows[-1]
            if row is not last_row:
                points = row[:, :3]
                if ids is not None:
                    xyz = base_array.copy()
                    xyz[ids] = points
                    if not np.allclose(xyz[ids], points, atol=1e-6):
                        raise ValueError(f'Inconsistent indexed surface at frame {frame}')
                else:
                    xyz = points[::3]
                last_vertices = (
                    xyz.round(7).tolist() if not np.allclose(xyz, base_array, atol=1e-7, rtol=0) else None
                )
                last_row = row
            vertices = last_vertices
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
