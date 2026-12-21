"""Compose the eight-view B/B2/C/D comparison sheets from render_compare.py output.

Usage:
  python courses/tshirt-d/tools/compose_compare.py <raw_root> <out_dir>

raw_root/<B|B2|C|D>/<view>.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

raw = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
rows = ['B', 'B2', 'C', 'D']
row_titles = {
    'B': 'B 基线 (57步)',
    'B2': 'B2 造型 (64步)',
    'C': 'C 方法 (42步)',
    'D': 'D 正式版 (49步)',
}
view_titles = {
    'front': '正面', 'side': '侧面', 'back': '背面', 'hero': '斜视',
    'neckline': '领口', 'armpit': '腋下', 'cuff': '袖口', 'cage': '控制网格',
}
sheets = [
    ('compare_B_B2_C_D_views.png', ['front', 'side', 'back', 'hero']),
    ('compare_B_B2_C_D_details.png', ['neckline', 'armpit', 'cuff', 'cage']),
]
font_path = '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
title_font = ImageFont.truetype(font_path, 30)
label_font = ImageFont.truetype(font_path, 26)
cell_w, cell_h = 520, 416
label_w = 210
top_h = 54
gap = 14
bg = (18, 21, 27)
fg = (238, 241, 245)
sub = (142, 196, 255)

for filename, views in sheets:
    width = label_w + len(views) * cell_w + (len(views) - 1) * gap + gap
    height = top_h + len(rows) * cell_h + (len(rows) - 1) * gap + gap
    sheet = Image.new('RGB', (width, height), bg)
    draw = ImageDraw.Draw(sheet)
    for j, view in enumerate(views):
        x = label_w + j * (cell_w + gap)
        draw.text((x + 8, 10), view_titles[view], font=title_font, fill=fg)
    for i, tag in enumerate(rows):
        y = top_h + i * (cell_h + gap)
        draw.text((18, y + cell_h // 2 - 24), tag, font=title_font, fill=sub)
        draw.text((18, y + cell_h // 2 + 18), row_titles[tag].split(' ', 1)[1], font=label_font, fill=fg)
        for j, view in enumerate(views):
            img = Image.open(raw / tag / (view + '.png')).convert('RGB')
            img = img.resize((cell_w - 8, cell_h - 8), Image.LANCZOS)
            x = label_w + j * (cell_w + gap) + 4
            sheet.paste(img, (x, y + 4))
    sheet.save(out / filename)
    print('WROTE', out / filename, sheet.size)