# test-suite: blender order=3
"""BRIDGE 原语的无头 Blender 回归：U 形杯把成功路径 + 全部拒绝路径。

运行：python tests/test_bridge.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from toolchain import blender_command

SCRIPT = r'''
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, ENGINE_DIR)
from mesh_ops import edit

SEGMENTS, RINGS, RADIUS, HEIGHT = 4, 6, 1.6, 2.0
RING_DZ = HEIGHT / RINGS


def new_tube():
    bm = bmesh.new()
    rings = []
    for r in range(RINGS + 1):
        z = -HEIGHT / 2 + RING_DZ * r
        rings.append([bm.verts.new((RADIUS * math.cos(2 * math.pi * s / SEGMENTS),
                                    RADIUS * math.sin(2 * math.pi * s / SEGMENTS), z))
                      for s in range(SEGMENTS)])
    for r in range(RINGS):
        for s in range(SEGMENTS):
            bm.faces.new((rings[r][s], rings[r][(s + 1) % SEGMENTS],
                          rings[r + 1][(s + 1) % SEGMENTS], rings[r + 1][s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bm.normal_update()
    return bm


def side_face(bm, ring, seg=0):
    tz = -HEIGHT / 2 + RING_DZ * (ring + 0.5)
    ta = 2 * math.pi * (seg + 0.5) / SEGMENTS
    for f in bm.faces:
        if len(f.verts) != 4:
            continue
        c = f.calc_center_median()
        if abs(c.z - tz) <= 1e-4 and abs((math.atan2(c.y, c.x) % (2 * math.pi)) - ta) <= 1e-4:
            return f
    raise AssertionError('side face not found')


def extrude_turn(bm, face, dist, axis=None, angle=0.0, vec=None):
    n = face.normal.copy()
    pivot = face.calc_center_median()
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    verts = [g for g in res['geom'] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts, vec=(vec if vec is not None else n * dist))
    if axis is not None and abs(angle) > 1e-9:
        rot = Matrix.Rotation(angle, 3, axis)
        for v in verts:
            v.co = pivot + rot @ (v.co - pivot)
    bmesh.ops.delete(bm, geom=[face], context='FACES_ONLY')
    bm.normal_update()
    for g in res['geom']:
        if isinstance(g, bmesh.types.BMFace) and all(v in verts for v in g.verts):
            return g
    raise AssertionError('no tip')


def build(turn=True, wide_hole=False):
    bm = new_tube()
    up = side_face(bm, 4, 0)
    n = up.normal.copy()
    t = Vector((-n.y, n.x, 0)).normalized()
    tip = extrude_turn(bm, up, 0.50)
    if turn:
        tip = extrude_turn(bm, tip, 1.00, axis=t, angle=math.pi / 2)
        tip = extrude_turn(bm, tip, 0.35, axis=t, angle=math.pi / 2)
    else:
        # 与杯壁同向的平移手臂：spike 实测这组几何桥接后不可定向
        tip = extrude_turn(bm, tip, 0.0, vec=n * 0.30 + Vector((0, 0, -0.50)))
    bmesh.ops.delete(bm, geom=[tip], context='FACES_ONLY')
    bm.normal_update()
    holes = [side_face(bm, 1, 0)]
    if wide_hole:
        holes.append(side_face(bm, 1, 1))
    bmesh.ops.delete(bm, geom=holes, context='FACES_ONLY')
    bm.normal_update()
    return bm


def make_object(bm, name):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    return ob


def enter_edit(ob, select='boundary'):
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bm = bmesh.from_edit_mesh(ob.data)
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        e.select = (e.is_boundary if select == 'boundary' else True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def bridge(ob):
    return edit(ob, {'op': 'BRIDGE', 'args': []}, {})


def conflicts(bm):
    bm.verts.index_update()
    inc = {}
    for f in bm.faces:
        vs = [v.index for v in f.verts]
        for i in range(len(vs)):
            x, y = vs[i], vs[(i + 1) % len(vs)]
            inc.setdefault((x, y) if x < y else (y, x), []).append(1 if x < y else -1)
    return sum(1 for d in inc.values() if len(d) == 2 and d[0] == d[1])


def refused(ob, needle):
    try:
        bridge(ob)
    except ValueError as exc:
        assert needle in str(exc), 'wanted %r, got %s' % (needle, exc)
        return
    raise AssertionError('expected ValueError containing %r' % needle)


# ---- 成功路径：U 形杯把，两环面对面
ob = make_object(build(), 'Mug')
enter_edit(ob)
rec = bridge(ob)
assert rec['mode'] == 'FACE', rec['mode']
assert len(rec['sel'][2]) == 4, rec['sel'][2]
sv = {v for f in rec['sel'][2] for v in rec['f'][f]}
se = {i for i, e in enumerate(rec['e']) if e[0] in sv and e[1] in sv}
assert rec['sel'][0] == sorted(sv) and rec['sel'][1] == sorted(se), 'BRIDGE selection not flushed to new faces/edges/verts'
assert (len(rec['f']), len(rec['e']), len(rec['v'])) == (40, 80, 40), (len(rec['f']), len(rec['e']), len(rec['v']))
bm = bmesh.from_edit_mesh(ob.data)
bm.normal_update()
assert conflicts(bm) == 0, 'bridge left inconsistent winding'
assert sum(e.is_boundary for e in bm.edges) == 0
assert sum(len(e.link_faces) > 2 for e in bm.edges) == 0
assert len(bm.verts) - len(bm.edges) + len(bm.faces) == 0
bm.free()

# ---- 拒绝：两环同向（手臂末端没转回来）-> 不可定向
ob = make_object(build(turn=False), 'Flat')
enter_edit(ob)
refused(ob, 'non-orientable')

# ---- 拒绝：两环边数不等
ob = make_object(build(wide_hole=True), 'Wide')
enter_edit(ob)
refused(ob, 'equal edge counts')

# ---- 拒绝：只有一条环
ob = make_object(build(), 'OneLoop')
bpy.context.view_layer.objects.active = ob
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_mode(type='EDGE')
bm = bmesh.from_edit_mesh(ob.data)
bm.verts.index_update()
for e in bm.edges:
    e.select = e.is_boundary and (e.verts[0].co.x + e.verts[0].co.y) > 1.7
bm.select_flush_mode()
bmesh.update_edit_mesh(ob.data)
refused(ob, 'exactly two boundary loops')

# ---- 拒绝：选区内含非边界边
ob = make_object(build(), 'NonBoundary')
enter_edit(ob, select='all')
refused(ob, 'boundary edges only')

# ---- 拒绝：什么都没选
ob = make_object(build(), 'None')
bpy.context.view_layer.objects.active = ob
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_mode(type='EDGE')
refused(ob, 'Select two closed boundary loops')

print('BRIDGE_OK')
'''

with tempfile.TemporaryDirectory() as tmp:
    script = Path(tmp) / 'bridge_probe.py'
    script.write_text(
        SCRIPT.replace('ENGINE_DIR', repr(str(Path(__file__).resolve().parents[1] / 'engine'))),
        encoding='utf8')
    res = subprocess.run([blender_command(), '-b', '--factory-startup', '--python', str(script)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    out = res.stdout.decode(errors='replace')
    assert res.returncode == 0 and 'BRIDGE_OK' in out, out[-4000:]
    print('test_bridge OK')
