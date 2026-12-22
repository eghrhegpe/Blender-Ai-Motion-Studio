"""Native Blender selection parity against a real exported umbrella cage.

blender -b --factory-startup --python-exit-code 1 -P courses/umbrella/tools/native_controls_probe.py -- build/umbrella/preview/output/umbrella/topology.json
"""
import json
import math
from pathlib import Path
import sys

import bpy
import bmesh

topo_path = Path(sys.argv[sys.argv.index('--') + 1])
course = json.loads((Path(__file__).resolve().parents[1] / 'umbrella.json').read_text(encoding='utf-8'))
steps = [s for ch in course['chapters'] for s in ch['steps']]
topo = json.loads(topo_path.read_text(encoding='utf-8'))


def enter(record, mode):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mesh = bpy.data.meshes.new('Cage')
    mesh.from_pydata(record['v'], record['e'], record['f'])
    mesh.update()
    ob = bpy.data.objects.new('Cage', mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type=mode)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    return mesh, bm


def selected_verts(mesh):
    return {v.index for v in bmesh.from_edit_mesh(mesh).verts if v.select}


i = next(i for i,s in enumerate(steps) if s['cmd'] == 'CHECKER 4')
before, after = topo[i-1], topo[i]
target = set(after['sel'][0])
assert len(before['sel'][0]) == 32 and len(target) == 8


def rim_setup():
    mesh, bm = enter(before, 'VERT')
    for v_id in before['sel'][0]:
        bm.verts[v_id].select_set(True)
    # first vertex after +X toward +Y (11.25 degrees on this 32-ring)
    origin = min(target, key=lambda j: (math.atan2(before['v'][j][1], before['v'][j][0]) + 2*math.pi) % (2*math.pi))
    bm.select_flush_mode()
    bm.select_history.clear()
    bm.select_history.add(bm.verts[origin])
    bmesh.update_edit_mesh(mesh)
    return mesh


mesh = rim_setup()
bpy.ops.mesh.select_nth(nth=1, skip=1, offset=0)
first = len(selected_verts(mesh))
bpy.ops.mesh.select_nth(nth=1, skip=1, offset=0)
second = len(selected_verts(mesh))
assert first == 16 and second != 8, (first, second)
mesh = rim_setup()
bpy.ops.mesh.select_nth(nth=1, skip=3, offset=3)
actual = selected_verts(mesh)
assert actual == target, (actual, target)
print('CHECKER_NATIVE', 32, first, second, 'one-pass', len(actual), sorted(actual))

# Use the lesson's exported radial paths as the oracle; from one seed at the
# bottom of each path expand with the real native Edge Loops operator.
i = next(i for i,s in enumerate(steps) if s['title'] == '选中 8 条伞骨径向上的 48 条边')
record = topo[i]
mesh, bm = enter(record, 'EDGE')
target_edges = {frozenset(record['e'][j]) for j in record['sel'][1]}
assert len(target_edges) == 48
seeds = []
for e in bm.edges:
    if frozenset(v.index for v in e.verts) not in target_edges:
        continue
    if min(v.co.z for v in e.verts) < 1.0:
        seeds.append(e)
assert len(seeds) == 8, len(seeds)
for e in seeds:
    e.select_set(True)
bmesh.update_edit_mesh(mesh)
bpy.ops.mesh.loop_multi_select(ring=False)
actual = {frozenset(v.index for v in e.verts) for e in bmesh.from_edit_mesh(mesh).edges if e.select}
assert actual == target_edges, (len(actual), len(actual-target_edges), len(target_edges-actual))
print('EDGE_LOOP_NATIVE', len(seeds), len(actual), 'no missing/extra')
