"""Experimental native Spin, not a new lesson command or production exporter.

Run from repository root with Blender:
  blender -b -t 2 --factory-startup --python-exit-code 1 -P \
    courses/mug/variants/spin_export.py -- /tmp/mug-spin/spin8/mug.json 8

The target mug.json must be a copy of the unmodified formal mug lesson.  The
existing export machinery produces model.blend/wire.json/mesh.json/topology.json.
The checkpoint, unchanged bridge and native spin direction are all verified.
"""
import math
import runpy
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
args = sys.argv[sys.argv.index('--') + 1:]
course = Path(args[0]).resolve()
if course == ROOT / 'courses/mug/mug.json' or course.name != 'mug.json':
    raise ValueError('Use a copied mug.json in a fresh evidence directory')
if course.read_bytes() != (ROOT / 'courses/mug/mug.json').read_bytes():
    raise ValueError('Copy the current formal mug.json without edits')
if (course.parent / 'output').exists():
    raise FileExistsError('Evidence output already exists; choose a fresh directory')
segments = int(args[1])
if abs(segments) not in (4, 8, 12, 16):
    raise ValueError('Expected 4/8/12/16 segments (negative is reversed control)')
sys.argv = [sys.argv[0], '--', str(course)]
sys.path.insert(0, str(ROOT / 'engine'))
import scene
import mesh_ops

base = scene.S
start = next(i for i, st in enumerate(base)
             if st['op'] == 'E' and st['args'] == ['X', '0.29']) + 1
end = next(i for i, st in enumerate(base[start:], start) if st['op'] == 'DELETE_FACE')
assert [st['op'] for st in base[start:end]].count('E') == 8
assert [st['op'] for st in base[start:end]].count('R') == 8
assert [st['op'] for st in base[start:end]].count('G') == 6
assert end - start == 22 and base[end + 1]['op'] == 'EDGE'
scene.S = (base[:start] + [dict(base[start], op='SPIN_TRIAL')]
           + [base[end], dict(base[end+1], op='BOUNDARIES_TRIAL')] + base[end+2:])
scene.edit_ops.update(('SPIN_TRIAL', 'BOUNDARIES_TRIAL'))
original_edit = mesh_ops.edit


def centroid(ob, vertices):
    return sum((ob.matrix_world @ v.co for v in sorted(vertices, key=lambda v: v.index)),
               Vector()) / len(vertices)


def pilot_edit(ob, st, previous):
    op = st['op']
    if op == 'SPIN_TRIAL':
        bm = bmesh.from_edit_mesh(ob.data)
        chosen = [v for v in bm.verts if v.select]
        boundary = {v for e in bm.edges if e.is_boundary for v in e.verts}
        assert len(chosen) == len(boundary) == 6, (len(chosen), len(boundary))
        assert len([f for f in bm.faces if f.select]) == 2
        a, b = centroid(ob, chosen), centroid(ob, boundary)
        up = Vector((0, 0, 1))
        out = a - b
        out -= up * out.dot(up)
        out.normalize()
        # Match the original handle's intended form within the lesson's tolerance.
        # This is a tuned root-clearance design parameter, not a generic constant.
        target = b + .12 * out
        pivot = (a + target) / 2
        axis = up.cross(out)
        direction = -1 if segments > 0 else 1
        print('spin', {'segments': abs(segments), 'a': list(a), 'b': list(b),
                       'target': list(target), 'pivot': list(pivot), 'axis': list(axis),
                       'angle': direction * math.pi})
        result = bpy.ops.mesh.spin(steps=abs(segments), angle=direction * math.pi,
                                   center=pivot, axis=axis, dupli=False, use_auto_merge=False)
        assert result == {'FINISHED'}, result
        bm = bmesh.from_edit_mesh(ob.data)
        cap = [v for v in bm.verts if v.select]
        actual = centroid(ob, cap)
        assert len(cap) == 6 and (actual - target).length < 1e-5, (len(cap), list(actual))
        print('spin endpoint error', (actual - target).length)
    elif op == 'BOUNDARIES_TRIAL':
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.mesh.select_non_manifold(extend=False, use_wire=False, use_boundary=True,
                                         use_multi_face=False, use_non_contiguous=False,
                                         use_verts=False)
        bm = bmesh.from_edit_mesh(ob.data)
        selected = [e for e in bm.edges if e.select]
        assert len(selected) == 12 and all(e.is_boundary for e in selected)
        print('selected bridge boundaries', len(selected))
    return original_edit(ob, st, previous)


mesh_ops.edit = pilot_edit
runpy.run_path(str(ROOT / 'engine/export.py'), run_name='__main__')
