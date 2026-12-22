#!/usr/bin/env python3
"""Compose A/B evidence plates from render_evidence.py output directories."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
BG = (18, 23, 31)
BAR = (28, 39, 56)
TEAL = (23, 74, 70)
FG = (236, 240, 245)
MUTED = (164, 176, 190)
ACCENT = (240, 178, 82)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def fit(im, size):
    im = im.convert("RGB")
    im.thumbnail(size, Image.Resampling.LANCZOS)
    return im


def panel(dst, a_path, b_path, title, a_label, b_label, a_note, b_note):
    w, h = 1500, 782
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 760, 52), fill=BAR)
    d.rectangle((740, 0, w, 52), fill=TEAL)
    d.text((28, 12), a_label, font=font(24, True), fill=FG)
    d.text((772, 12), b_label, font=font(24, True), fill=FG)
    d.text((30, 58), title, font=font(28, True), fill=ACCENT)
    for i, src in enumerate((a_path, b_path)):
        if src and src.exists():
            im = Image.open(src).convert("RGB")
            im = im.resize((750, 600), Image.Resampling.LANCZOS)
            img.paste(im, (i * 750, 96))
    d.rectangle((0, 696, w, h), fill=(24, 31, 41))
    d.multiline_text((28, 710), a_note, font=font(20), fill=MUTED, spacing=6)
    d.multiline_text((772, 710), b_note, font=font(20), fill=FG, spacing=6)
    img.save(dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a_dir", type=Path)
    ap.add_argument("b_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--cover-source", type=Path)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    views = [
        ("01-front.png", "front.png", "正面", "正面 · 轮廓与领口", "正面轮廓：A 的独立袖筒与分离领口", "正面轮廓：B 前领中点下降 4.5 cm、两侧过渡点下降 1.2 cm；2 mm 壁厚"),
        ("02-back.png", "back.png", "背面", "背面 · 后领与中线", "背面轮廓：A 圆环衣身与独立袖筒", "背面轮廓：B 后领保持高位，与正面下挖形成前后领差；中线焊接无接缝"),
        ("03-armpit.png", "armpit.png", "腋下", "腋下 · 袖根过渡", "腋下：A 袖筒与衣身是分件穿插", "腋下：B 袖筒从衣身肩侧两块四边面直接挤出，连续四边面过渡"),
        ("04-interior.png", "interior.png", "内部", "内部视图 · 封闭壳与壁厚", "内部：A 领口独立件 + 衣身，内壁多件重叠", "内部：B 实体化后单壳封闭，四处开口翻边，壁厚 2 mm（中位 1.89 mm）"),
        ("05-wire-cage.png", "wire_cage.png", "线框", "线框拓扑 · 镜像焊接与四处开口", "线框：A 圆环挤出 + 独立袖筒", "线框：B 镜像中线焊接、全四边面；领口 / 双袖口 / 下摆共 4 个开口"),
        ("06-side.png", "side.png", "侧面", "侧面轮廓 · 衣身厚度", "侧面：A 由圆环压扁控制前后厚度", "侧面：B 由半身椭圆截面控制厚度；前领低、后领高，袖筒自然外伸"),
    ]
    for out, src, _, title, a_note, b_note in views:
        panel(args.out_dir / out, args.a_dir / src, args.b_dir / src, title,
              "方案 A：短袖 T 恤（84 步 / 404 暂停点）",
              "方案 B：短袖 T 恤（64 步 / 376 暂停点）", a_note, b_note)
    # Refresh the preview cover's B half from the new hero render; keep the existing A half.
    if args.cover_source and args.cover_source.exists() and (args.b_dir / "hero.png").exists():
        old = Image.open(args.cover_source).convert("RGB")
        cover = old.copy()
        d = ImageDraw.Draw(cover)
        # wipe B panel content below the header bar
        d.rectangle((750, 42, 1500, 500), fill=(13, 34, 35))
        hero = Image.open(args.b_dir / "hero.png").convert("RGB").resize((500, 400), Image.Resampling.LANCZOS)
        cover.paste(hero, (985, 80))
        d.rectangle((750, 42, 1500, 66), fill=TEAL)
        d.text((772, 46), "方案 B：短袖 T 恤（64 步 / 376 暂停点）", font=font(22, True), fill=FG)
        d.text((780, 120), "—", font=font(48, True), fill=(120, 210, 195))
        d.text((780, 150), "BLENDER  /  建模练习  06", font=font(16, True), fill=(120, 210, 195))
        d.text((780, 205), "短袖 T 恤", font=font(52, True), fill=FG)
        d.text((780, 282), "从半身控制网格长出的连续服装拓扑", font=font(27, True), fill=FG)
        d.text((780, 332), "跟着亮起的按键操作", font=font(17), fill=MUTED)
        d.text((780, 448), "64 步  ·  从空场景开始", font=font(16), fill=MUTED)
        d.rectangle((750, 500, 1500, 556), fill=(24, 31, 41))
        d.text((772, 514), "B | 半身平面 → 肩侧袖筒 → 前领下挖 → 镜像焊接 → 细分 → 2 mm 实体化", font=font(19), fill=FG)
        cover.save(args.out_dir / "00-preview-cover.png")
    print("EVIDENCE_OK", args.out_dir)


if __name__ == "__main__":
    main()
