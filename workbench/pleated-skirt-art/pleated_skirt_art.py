"""按角色尺度生成一条百褶裙。

模特参照（collar-knowledge-assets.blend）：腰线 z≈0.888 正好是上衣下摆，
裙口必须压在这条线上，否则裙子会把上衣下半截包进去。第 3 版就是这么错的：
裙口落在 1.055，把 Tops 从胸下到腰的部分都吞了。

参数对着身体量：腰围椭圆 0.178×0.128，摆口 0.292×0.230（膝上 A 字），
20 个褶，褶深从腰部 2.2 mm 渐开到下摆 26 mm，下摆有 5 mm 起伏。

用法：
  blender -b --factory-startup -P build/pleated-skirt-art/pleated_skirt_art.py -- \
      --model /path/collar-knowledge-assets.blend --out /path/wear.blend

带 --model 时把原 Skirt 隐藏后叠在这套角色上，用于穿戴比对；不带时只产出裙子。
出图沿用 scripts/form_shots.py。
"""
import argparse
import math
import sys

import bpy

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument('--model', default='')
ap.add_argument('--out', required=True)
a = ap.parse_args(argv)

if a.model:
    bpy.ops.wm.open_mainfile(filepath=a.model)
    if 'Skirt' in bpy.data.objects:
        bpy.data.objects['Skirt'].hide_render = True
    if 'Part_Shoes' in bpy.data.objects:
        bpy.data.objects['Part_Shoes'].hide_render = True

N = 20            # 褶数
RINGS = 14        # 沿裙长的环数
SEG = 4           # 每褶采样点数
COLS = N * SEG

ZTOP, ZBOT = 0.888, 0.636
RX_TOP, RY_TOP = 0.178, 0.128
RX_BOT, RY_BOT = 0.292, 0.230
DEPTH_TOP, DEPTH_BOT = 0.0022, 0.026
HEM_WAVE = 0.005


def tri(a):
    """三角波，-1..1，用于交替外折/内折。"""
    a = a % 1.0
    return 1 - 4 * abs(a - 0.5) if a < 0.5 else -3 + 4 * a


verts, faces = [], []
for r in range(RINGS + 1):
    t = r / RINGS
    z = ZTOP + (ZBOT - ZTOP) * t
    rx = RX_TOP + (RX_BOT - RX_TOP) * t ** 1.9
    ry = RY_TOP + (RY_BOT - RY_TOP) * t ** 1.9
    dep = DEPTH_TOP + (DEPTH_BOT - DEPTH_TOP) * t ** 1.25
    for c in range(COLS):
        u = c / COLS
        ang = 2 * math.pi * u
        off = tri(u * N) * dep
        wob = HEM_WAVE * math.sin(2 * math.pi * u * N + N * 0.5) * t * t
        verts.append((math.cos(ang) * (rx + off),
                      math.sin(ang) * (ry + off * 0.72),
                      z + wob))

for r in range(RINGS):
    for c in range(COLS):
        c2 = (c + 1) % COLS
        faces.append((r * COLS + c, r * COLS + c2,
                      (r + 1) * COLS + c2, (r + 1) * COLS + c))

me = bpy.data.meshes.new('PleatedSkirtArt')
me.from_pydata(verts, [], faces)
me.update()
skirt = bpy.data.objects.new('PleatedSkirtArt', me)
bpy.context.collection.objects.link(skirt)
solid = skirt.modifiers.new('Solidify', 'SOLIDIFY')
solid.thickness = 0.0025
solid.offset = 0

# 腰头：独立环带，比裙口略粗，压在上衣下摆上
wv, wf = [], []
hz = (0.884, 0.888, 0.917, 0.921)
hr = (1.000, 1.006, 1.006, 1.000)
for z, rr in zip(hz, hr):
    for i in range(64):
        ang = 2 * math.pi * i / 64
        wv.append((math.cos(ang) * RX_TOP * rr,
                   math.sin(ang) * RY_TOP * rr, z))
for r in range(3):
    for i in range(64):
        j = (i + 1) % 64
        wf.append((r * 64 + i, r * 64 + j,
                   (r + 1) * 64 + j, (r + 1) * 64 + i))
mw = bpy.data.meshes.new('WaistbandArt')
mw.from_pydata(wv, [], wf)
mw.update()
band = bpy.data.objects.new('WaistbandArt', mw)
bpy.context.collection.objects.link(band)
sband = band.modifiers.new('Solidify', 'SOLIDIFY')
sband.thickness = 0.005

print('SKIRT', len(me.vertices), 'verts', len(me.polygons), 'faces')
print('WAIST', len(mw.vertices), 'verts', len(mw.polygons), 'faces')
bpy.ops.wm.save_as_mainfile(filepath=a.out)
print('WROTE', a.out)