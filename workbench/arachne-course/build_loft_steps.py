"""执行 loft_steps 产出的按键序列，并报出实测顶点数。

用途是给 loft_to_steps 做几何对账：翻译对不对，不看步数，看跑出来的
拓扑与尺寸。n29 第一步 loft 是 64 边 × 11 段，Arachne 一侧落成 640 个
四边形（1,280 三角），这里应该得到 704 顶点 / 640 面。

  blender -b --factory-startup -P workbench/arachne-course/build_loft_steps.py -- \
      --op /path/op-001.json --out /tmp/loft-steps.blend
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'workbench' / 'arachne-course'))
from loft_steps import expected_vert_count, loft_to_steps  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument('--op', required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args(argv)

op = json.loads(Path(a.op).read_text())
if 'operation' in op:
    op = op['operation']
plan = loft_to_steps(op)
steps, rings, seg = plan['steps'], plan['rings'], plan['segments']

bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new('LoftSteps')
ob = bpy.data.objects.new('LoftSteps', me)
bpy.context.collection.objects.link(ob)

bm = bmesh.new()
top = [bm.verts.new((math.cos(2 * math.pi * i / seg),
                     math.sin(2 * math.pi * i / seg), 0.0)) for i in range(seg)]
face = bm.faces.new(top)
bm.faces.ensure_lookup_table()


def scale_ring(verts, sx, sy):
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy


done = 0
prev_z = 0.0
for s in steps[1:]:
    parts = s['cmd'].split()
    if parts[0] == 'S' and len(parts) == 2:
        k = float(parts[1])
        scale_ring(top, k, k)
    elif parts[0] == 'S' and len(parts) == 3:
        k = float(parts[2])
        if parts[1] == 'Y':
            scale_ring(top, 1.0, k)
        elif parts[1] == 'X':
            scale_ring(top, k, 1.0)
        else:
            scale_ring(top, k, k)
    elif parts[0] == 'E':
        dz = float(parts[2])
        res = bmesh.ops.extrude_face_region(bm, geom=[face])
        top = [e for e in res['geom'] if isinstance(e, bmesh.types.BMVert)]
        face = [e for e in res['geom'] if isinstance(e, bmesh.types.BMFace)][0]
        bmesh.ops.translate(bm, verts=top, vec=(0, 0, dz))
        prev_z += dz
    else:
        raise SystemExit('unhandled step: %r' % s['cmd'])
    done += 1

# 每次挤出都会把上一环的圆环面留在原地。Arachne 的 loft 用 cap=false 时不封口，
# 这里同样把残留的 n-gon 删掉，否则会多出 11 个 64 边的面。
if not op.get('cap'):
    leftovers = [f for f in bm.faces if len(f.verts) == seg]
    if leftovers:
        bmesh.ops.delete(bm, geom=leftovers, context='FACES_ONLY')

bm.to_mesh(me)
bm.free()
me.update()

# 实测每一环的半径与高度，跟 sections 对账
zs = sorted({round(v.co.z, 6) for v in me.vertices})
rows = []
for z in zs:
    ring = [v for v in me.vertices if abs(v.co.z - z) < 1e-6]
    rx = max(abs(v.co.x) for v in ring)
    ry = max(abs(v.co.y) for v in ring)
    rows.append((z, round(rx, 4), round(ry, 4), len(ring)))

print('STEPS', len(steps), 'executed', done)
print('VERTS', len(me.vertices), 'expected', expected_vert_count(plan))
print('FACES', len(me.polygons), 'quads', sum(1 for p in me.polygons if len(p.vertices) == 4))
for z, rx, ry, n in rows:
    print('  ring z=%.4f rx=%.4f ry=%.4f n=%d' % (z, rx, ry, n))
bpy.ops.wm.save_as_mainfile(filepath=a.out)
print('WROTE', a.out)