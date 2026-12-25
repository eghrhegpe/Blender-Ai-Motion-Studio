"""把「一次 loft 生成裙身」拆成一串键盘步骤，验证两步事：

1. 同一条 Arachne loft 的拓扑（N 边环 × M 环的锥台）完全可以用
   逐环挤出 + 缩放做出来，每步都是保持顶点数的变形；
2. 因为每步保持顶点数，engine/film.py 的 _evaluate 能在步内插值，
   不需要 NO_MORPH 那条静帧分支。

这里不跑课程播放器，只把几何做出来并报出步数与顶点数，
用来判断「翻译成多按键」是否值得继续。

  blender -b --factory-startup -P build/skirt-steps/skirt_steps.py -- --out /tmp/skirt-steps.blend
"""
import argparse
import math
import sys

import bmesh
import bpy

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument('--out', required=True)
a = ap.parse_args(argv)

N = 80                 # 圆环边数，对应 loft 的 segments
RINGS = 9              # 环数，含顶口
Z_TOP, Z_BOT = 0.0, -0.252
R_TOP, R_BOT = 0.178, 0.292
SQUEEZE = 0.72         # ry/rx
DEPTH_BOT = 0.026      # 下摆褶深

bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new('SkirtSteps')
ob = bpy.data.objects.new('SkirtSteps', me)
bpy.context.collection.objects.link(ob)

bm = bmesh.new()
top = [bm.verts.new((math.cos(2 * math.pi * i / N) * R_TOP,
                     math.sin(2 * math.pi * i / N) * R_TOP * SQUEEZE,
                     Z_TOP)) for i in range(N)]
face = bm.faces.new(top)
bm.faces.ensure_lookup_table()

steps = ['CYL %d' % N]
prev_z = Z_TOP
for r in range(1, RINGS):
    t = r / (RINGS - 1)
    z = Z_TOP + (Z_BOT - Z_TOP) * t
    rad = R_TOP + (R_BOT - R_TOP) * t ** 1.9
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    new_verts = [e for e in res['geom'] if isinstance(e, bmesh.types.BMVert)]
    new_face = [e for e in res['geom'] if isinstance(e, bmesh.types.BMFace)][0]
    # 挤出后这一环还停在上一个环的位置，所以移动量是增量，不是绝对高度
    bmesh.ops.translate(bm, verts=new_verts, vec=(0, 0, z - prev_z))
    prev_z = z
    cur = sum((v.co.xy.length for v in new_verts)) / len(new_verts)
    k = rad / cur
    for v in new_verts:
        v.co.x *= k
        v.co.y *= k
    face = new_face
    steps.append('E Z %.3f' % (z - (Z_TOP if r == 1 else 0)))
    steps.append('S %.3f' % k)

bm.verts.index_update()
# 褶：等价于「选交替顶点 + G」，一次选择一次移动
for v in bm.verts:
    ang = math.atan2(v.co.y / SQUEEZE, v.co.x)
    u = (ang / (2 * math.pi)) % 1.0
    t = (v.co.z - Z_TOP) / (Z_BOT - Z_TOP)
    a_ = (u * 20) % 1.0
    tri = 1 - 4 * abs(a_ - 0.5) if a_ < 0.5 else -3 + 4 * a_
    off = tri * DEPTH_BOT * t ** 1.25
    cur = v.co.xy.length
    if cur > 1e-9:
        v.co.x += v.co.x / cur * off
        v.co.y += v.co.y / cur * off
steps.append('VERT 选 20 组交替顶点')
steps.append('G 法向 +-褶深')

bm.to_mesh(me)
bm.free()
me.update()
solid = ob.modifiers.new('Solidify', 'SOLIDIFY')
solid.thickness = 0.0025
solid.offset = 0

print('STEPS', len(steps))
for s in steps:
    print('  ', s)
print('VERTS', len(me.vertices), 'FACES', len(me.polygons))
bpy.ops.wm.save_as_mainfile(filepath=a.out)
print('WROTE', a.out)