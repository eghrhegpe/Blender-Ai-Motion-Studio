"""Spike: can the V11 (cup) pipeline logic carry over to the JK pleated skirt course?
Renders 6 key states exported from real Blender (see export.py) in the V11 visual language."""
import json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D)); sys.argv = ['x', str(D / 'skirt.json')]
import gpu
L = json.loads((D / 'skirt.json').read_text(encoding='utf8'))
data = json.loads((D / 'output' / 'skirt' / 'mesh.json').read_text(encoding='utf8'))
states, topo = data['states'], data['topo']
OUT = D / 'spike_out'; OUT.mkdir(exist_ok=True)
W, H = 1440, 810
F = lambda n, s: ImageFont.truetype('C:/Windows/Fonts/' + n, s)
f_eyebrow, f_num, f_title, f_chip, f_label, f_small = F('msyh.ttc', 19), F('msyh.ttc', 19), F('msyhbd.ttc', 39), F('msyhbd.ttc', 30), F('msyh.ttc', 23), F('msyh.ttc', 16)
BG, EYE, TIT, DONE, ACT, MUTE, CHIP = '#121d23', '#7d9399', '#f3f8f7', '#79e3d1', '#f2a33c', '#8ea3a8', '#22343c'
WHITE = (0.80, 0.845, 0.90)

def cam(az, el):
    c, s = math.cos(az), math.sin(az); g, h = math.sin(el), math.cos(el)
    return np.array([c, s, 0.]), np.array([-s*h, c*h, g]), np.array([s*g, -c*g, h])

def shot(i, az, el, rows, active=None, title=None, chapter=None, idx=None, base=WHITE, wire=True, tint_wire=None):
    t = topo[str(i)]; st = states[i]
    right, up, eye = cam(az, el)
    pts = np.array(t['v'], dtype='f')
    origin = np.array([480., 405.])
    sx, sy = pts @ right, pts @ up
    zoom = min(430 / max(1e-6, np.abs(sx).max()), 330 / max(1e-6, np.abs(sy).max())) * 0.94
    tri = np.array(st['tris'], dtype='f')
    rws = [np.column_stack([tri, np.ones(len(tri), 'f')])] if len(tri) else []
    im = gpu.render(rws, right, up, eye, origin, zoom, base, 0.0, 0.0, 0.5, []).copy()
    if wire:
        ed = np.array(t['e'], dtype=int).reshape(-1, 2)
        sel = [np.array(x, dtype=int) for x in t['sel']]
        gpu.overlay(im, pts, ed, t['f'], sel, t['mode'] if i >= 2 else 'EDGE')
    canvas = Image.new('RGB', (W, H), BG)
    canvas.paste(im.convert('RGB'), (0, 0))
    d = ImageDraw.Draw(canvas)
    # --- fake blender header (simplified) ---
    d.rectangle((0, 0, 960, 46), fill='#101215')
    d.text((24, 11), 'Blender', font=f_small, fill='#e8ecef')
    edit = i >= 2
    d.text((112, 12), ('编辑模式' if edit else '物体模式') + '  ▾', font=f_small, fill='#c9d1d6')
    for k, lab in enumerate('123'):
        x = 232 + k * 30
        on = edit and k == 0
        d.rounded_rectangle((x, 8, x + 26, 36), radius=5, fill='#2b6f8f' if on else '#1b1e22')
        d.text((x + 8, 11), lab, font=f_small, fill='#fff' if on else '#8d979d')
    # --- right panel ---
    px, py = 1000, 98
    key = json.loads((D / 'skirt.json').read_text(encoding='utf8'))
    chapter = chapter if chapter is not None else 0
    ch = key['chapters'][chapter]
    d.text((px, py), key['title'] + '  /  ' + ch['title'], font=f_eyebrow, fill=EYE)
    num = '%02d / %02d' % (idx + 1, sum(len(c['steps']) for c in key['chapters']))
    d.text((1396 - f_num.getlength(num), py), num, font=f_num, fill=EYE)
    d.rectangle((px, 140, 1396, 143), fill='#2a3d44')
    d.rectangle((px, 140, px + int(396 * (idx + 1) / sum(len(c['steps']) for c in key['chapters'])), 143), fill='#cfd9da')
    d.text((px, 178), title or S_title(i), font=f_title, fill=TIT)
    for j, (chip, label) in enumerate(rows):
        y = 322 + j * 108
        done = active is not None and j < active; isact = j == active
        if done:
            d.line([(973, y - 2), (980, y + 5), (992, y - 10)], fill=DONE, width=3, joint='curve')
        col = ACT if isact else ('#e7efee' if done else '#c6d2d5')
        cy = y - (5 if isact else 0)
        d.rounded_rectangle((px, cy - 35, px + 131, cy + 37), radius=10, fill='#2c4250' if isact else CHIP)
        tw = f_chip.getlength(chip)
        if tw > 112: f2 = F('msyhbd.ttc', max(16, int(30 * 112 / tw)))
        else: f2 = f_chip
        d.text((px + 65.5 - f2.getlength(chip) / 2, cy - f2.size * 0.66), chip, font=f2, fill=ACT if isact else col)
        d.text((1174, cy - 13), label, font=f_label, fill=TIT if isact else MUTE)
    return canvas

_T = {i: s['title'] for i, s in enumerate(__import__('scene').S)}
def S_title(i): return _T[i]

frames = []
frames.append(('A_间隔式弃选', shot(4, 0.0, 0.0, [('F3', '打开搜索'), ('间隔式弃选', '隔一个选一个'), ('回车', '确认 · 16 / 32')], 2, '间隔式弃选', 1, 4)))
frames.append(('B_内收15%', shot(5, 0.0, 0.0, [('S', '等比缩放'), ('0.85', '选中 16 点内收'), ('回车', '确认褶皱')], 1, '选中的 16 点内收', 1, 5)))
frames.append(('C_向下挤出', shot(7, 0.42, 0.58, [('E', '挤出边环'), ('Z', '沿竖直方向'), ('-0.4', '向下 0.4 米'), ('回车', '确认')], 2, '沿 Z 向下挤出', 2, 7)))
frames.append(('D_放大下摆', shot(8, 0.42, 0.58, [('S', '等比缩放'), ('1.65', '放大下摆'), ('回车', '确认')], 1, '放大下摆', 2, 8)))
frames.append(('E_正视图', shot(9, 0.0, 1.02, [('小键盘 1', '切到正视图检查 A 字轮廓')], 0, '正视图检查', 2, 9)))
frames.append(('F_阶段结果', shot(9, 0.55, 0.66, [], None, '阶段结果 · 16 褶 A 字裙', 2, 9, base=tuple(L['color']), wire=False)))
for name, im in frames: im.save(OUT / (name + '.png'))
cols, tw, th, gap = 2, 720, 405, 8
sheet = Image.new('RGB', (cols * tw + (cols - 1) * gap, 3 * th + 2 * gap), 'white')
for k, (name, im) in enumerate(frames):
    t = im.resize((tw, th), Image.LANCZOS)
    sheet.paste(t, ((k % cols) * (tw + gap), (k // cols) * (th + gap)))
sheet.save(OUT / 'spike.jpg', quality=92)
# close-up strip of the viewport only (no panel) for topology reading
strip = Image.new('RGB', (3 * 480 + 16, 405), 'white')
for k, idx in enumerate([0, 1, 3]):
    t = Image.open(OUT / (['A_间隔式弃选', 'B_内收15%', 'C_向下挤出', 'D_放大下摆'][idx] + '.png')).crop((0, 0, 960, 810)).resize((480, 405), Image.LANCZOS)
    strip.paste(t, (k * (480 + 8), 0))
strip.save(OUT / 'strip.jpg', quality=92)
print('wrote', OUT / 'spike.jpg', sheet.size)