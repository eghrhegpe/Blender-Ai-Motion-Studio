# test-suite: blender order=4
"""Pure NumPy checks for the form-quality metrics used by chapter expect.form."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from form_quality import slice_roundness, max_dihedral


def prism(sides, height=2.0, radius=1.0, stretch_x=1.0):
    """Closed n-gon prism as a triangle mesh, centred on Z."""
    pts = []
    for z in (0.0, height):
        for k in range(sides):
            a = 2 * math.pi * k / sides
            pts.append([radius * math.cos(a) * stretch_x, radius * math.sin(a), z])
    tris = []
    for k in range(sides):
        a, b = k, (k + 1) % sides
        c, d = sides + k, sides + (k + 1) % sides
        tris += [[a, b, d], [a, d, c]]
    bottom = list(range(sides))[::-1]
    top = list(range(sides, 2 * sides))
    for i in range(1, sides - 1):
        tris.append([bottom[0], bottom[i], bottom[i + 1]])
        tris.append([top[0], top[i], top[i + 1]])
    return np.array(pts, float), np.array(tris, int)

# A fine regular prism reads as a circle; a square or stretched section must not.
pts, tris = prism(96)
r = slice_roundness(pts, tris, 'Z', 1.0)
assert r['roundness'] < 0.001, r

pts, tris = prism(4, radius=math.sqrt(2))
r = slice_roundness(pts, tris, 'Z', 1.0)
assert r['roundness'] > 0.10, r

pts, tris = prism(96, stretch_x=1.25)
r = slice_roundness(pts, tris, 'Z', 1.0)
assert r['roundness'] > 0.1, r

# A plane outside the mesh must fail loudly instead of returning a fake 0.
try:
    slice_roundness(pts, tris, 'Z', 5.0)
except ValueError:
    pass
else:
    raise AssertionError('slice outside mesh must raise')

# Flat square: two triangles share a diagonal, so the largest dihedral is 0.
flat_pts = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
flat_tris = np.array([[0, 1, 2], [0, 2, 3]], int)
angle, count = max_dihedral(flat_pts, flat_tris)
assert count == 1 and angle < 1e-6, (angle, count)

# Two triangles folded to 90 degrees around their shared edge.
fold_pts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
fold_tris = np.array([[0, 1, 2], [0, 3, 1]], int)
angle, count = max_dihedral(fold_pts, fold_tris)
assert count == 1 and abs(angle - 90.0) < 1e-6, (angle, count)

# Box filter: keep only edges whose two endpoints lie inside the box.
angle, count = max_dihedral(flat_pts, flat_tris, box=[-0.1, -0.1, -0.1, 1.1, 1.1, 0.1])
assert count == 1 and angle < 1e-6, (angle, count)
try:
    max_dihedral(flat_pts, flat_tris, box=[10, 10, 10, 11, 11, 11])
except ValueError:
    pass
else:
    raise AssertionError('empty box must raise')

# Cube: all 12 edges are 90-degree creases; a box around one face only sees its flat diagonal.
cube_pts = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
cube_tris = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                      [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], int)
angle, _ = max_dihedral(cube_pts, cube_tris)
assert abs(angle - 90.0) < 1e-6, angle

# Bad inputs are rejected: no triangles / degenerate normals must not pass silently.
try:
    max_dihedral(np.zeros((3, 3)), np.array([[0, 1, 2]]))
except ValueError:
    pass
else:
    raise AssertionError('empty-mesh dihedral must raise')

print('form quality metrics OK')
