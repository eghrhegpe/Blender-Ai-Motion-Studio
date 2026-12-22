# test-suite: manual
"""python tests/test_sync.py build/desk/desk.json — replay offline positions against film."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from film import data, out, end
from lesson_ir import sample
from overlay import editstate
from geometry_pool import read_geometry

html = (out / 'index.html').read_text(encoding='utf8')
pieces, frames, ir = read_geometry(html)
track = iter(ir['track'])
pending = next(track)
pose = None
seen = set()
for f in range(ir['length']):
    if pending and pending[0] == f:
        pose, pending = pending, next(track, None)
    m = sample(f)
    time = m.scene_time if m else end
    case = (time, pose[0] if m else None)
    if case in seen:
        continue
    seen.add(case)
    i, q, rows, _, names = data(time)
    if m:
        assert pose[1] == i == m.step
        objects = frames[pose[2]-1] if pose[2] else []
        edit = editstate(i, q)
        if edit and len(edit[1]) == len(pieces[objects[-1][0]][0]):
            assert pose[4] == edit[-1], f
    else:
        objects = frames[-1]
    assert names == [name for key, name in objects], f
    for j, (key, name) in enumerate(objects):
        xyz, _, triangles = pieces[key][:3]
        if m and j == len(objects)-1 and pose[3] is not None:
            xyz = pose[3]
        points = np.asarray(xyz)
        surface = points[np.array(triangles)[:, :3].reshape(-1)] if triangles else points.repeat(3, axis=0)
        np.testing.assert_allclose(surface, rows[j][:, :3], atol=2e-7, rtol=0, err_msg=str(f))
assert pending is None
print(ir['length'], 'frames OK,', len(seen), 'distinct sample/pose pairs')
