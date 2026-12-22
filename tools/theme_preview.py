#!/usr/bin/env python3
"""Offline preview for a preset or custom Presentation System theme.

Usage:
    python3 tools/theme_preview.py studio
    python3 tools/theme_preview.py path/to/my-theme.json --out build/theme-preview/my-theme

The preview uses the real Pillow share adapters (compact 480x537, square 1080x1080,
vertical 1080x1920) on a neutral sample stage, so custom themes can be judged before a
course build.  Themes only change visual tokens; layout stays owned by RenderPlan.
"""
import argparse
from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / "engine", ROOT / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import presentation  # noqa: E402
import render_plan  # noqa: E402
import share  # noqa: E402
import theme as theme_mod  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

SAMPLE_META = {"title": "方块", "chapters": ["形状", "细节"], "fps": 30}
SAMPLE_STEP = dict(
    index=1, chapter=0, title="拉长方块并压薄", op="S",
    keys="S → X → 1.4 → Enter",
    hints=["缩放", "沿 X 轴", "目标比例 1.4", "确认缩放"],
    start=0, length=60,
    cues=[[0, 0, "缩放"], [10, 1, "沿 X 轴"], [20, 2, "目标比例 1.4"], [30, 3, "确认缩放"]],
)
SAMPLE_LOCAL = 24
SAMPLE_TOTAL = 3


def demo_stage():
    """Neutral 960x810 sample viewport (grid + isometric cube), independent of any theme."""
    stage = Image.new("RGB", (960, 810), "#24323a")
    d = ImageDraw.Draw(stage)
    for x in range(0, 961, 80):
        d.line((x, 0, x, 810), fill="#30414a", width=1)
    for y in range(0, 811, 80):
        d.line((0, y, 960, y), fill="#30414a", width=1)
    # Soft ground shadow + isometric cube, deliberately not a Blender screenshot.
    d.ellipse((300, 600, 700, 690), fill="#1b272e")
    top = [(480, 250), (640, 330), (480, 410), (320, 330)]
    left = [(320, 330), (480, 410), (480, 610), (320, 530)]
    right = [(480, 410), (640, 330), (640, 530), (480, 610)]
    d.polygon(left, fill="#6d8794")
    d.polygon(right, fill="#516874")
    d.polygon(top, fill="#9db3bd")
    for poly in (top, left, right):
        d.line(poly + [poly[0]], fill="#dce8ee", width=4)
    # Simple axis cue.
    d.line((120, 700, 210, 700), fill="#e98b86", width=3)
    d.line((120, 700, 120, 610), fill="#7ddfa8", width=3)
    d.line((120, 700, 175, 735), fill="#8bb8e8", width=3)
    return stage


def build_preview(spec="studio", out_dir=None):
    """Render PNG frames, a contact sheet, normalized JSON and a standalone HTML preview."""
    doc = theme_mod.load(spec)
    out = Path(out_dir) if out_dir else ROOT / "build" / "theme-preview" / doc["id"]
    out = out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    share.set_theme(doc)
    stage = demo_stage()
    geo = share.compact_geometry(share.GIF_WIDTH)
    compact_stage = stage.resize((share.GIF_WIDTH, geo["stage_h"]), Image.LANCZOS)
    compact = share.compact_frame(compact_stage, SAMPLE_STEP, SAMPLE_LOCAL, SAMPLE_TOTAL, SAMPLE_META, geo)
    vertical_stage = stage.resize((share.VERT_W, round(810 * share.VERT_W / 960)), Image.LANCZOS)
    vertical = share.vertical_frame(vertical_stage, SAMPLE_STEP, SAMPLE_LOCAL, SAMPLE_TOTAL, SAMPLE_META)
    cx, cy, cw, ch = render_plan.SHARE_SQUARE_CROP
    square_stage = stage.crop((cx, cy, cx + cw, cy + ch)).resize(
        (share.SQUARE_W, share.SQUARE_STAGE_H), Image.LANCZOS)
    square = share.square_frame(square_stage, SAMPLE_STEP, SAMPLE_LOCAL, SAMPLE_TOTAL, SAMPLE_META)
    frames = {"compact": compact, "vertical": vertical, "square": square}
    for name, image in frames.items():
        image.save(out / f"{name}.png", optimize=True)

    sheet = _contact_sheet(doc, frames)
    sheet.save(out / "contact-sheet.png", optimize=True)
    (out / "theme.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    (out / "preview.html").write_text(_preview_html(doc), encoding="utf8")
    return {"theme": doc["id"], "label": doc["label"], "out": out,
            "files": ["preview.html", "contact-sheet.png", "compact.png", "vertical.png",
                      "square.png", "theme.json"]}


def _contact_sheet(doc, frames):
    colors = doc["colors"]
    sheet = Image.new("RGB", (1640, 760), colors["background"])
    d = ImageDraw.Draw(sheet)
    d.text((48, 30), f"{doc['label']} · 主题预览", font=share.font(30, True), fill=colors["text"])
    base = f" · base {doc['base']}" if doc.get("base") else ""
    d.text((48, 74), f"id {doc['id']}{base} · 同一份内容，布局不变，只替换视觉 Token",
           font=share.font(16, False), fill=colors["secondary"])
    target_h, gap = 520, 36
    thumbs = []
    for name, image in (("compact", frames["compact"]), ("square", frames["square"]),
                        ("vertical", frames["vertical"])):
        w = round(image.width * target_h / image.height)
        thumbs.append((name, image.resize((w, target_h), Image.LANCZOS)))
    total_w = sum(image.width for _, image in thumbs) + gap * (len(thumbs) - 1)
    x = (sheet.width - total_w) // 2
    captions = {"compact": "紧凑分享 480×537", "square": "方形分享 1080×1080",
                "vertical": "竖屏分享 1080×1920"}
    for name, image in thumbs:
        frame = Image.new("RGB", (image.width + 4, target_h + 4), colors["rule"])
        frame.paste(image, (2, 2))
        sheet.paste(frame, (x, 118))
        d.text((x + image.width / 2, 672), captions[name], font=share.font(18, True),
               fill=colors["text"], anchor="mm")
        x += image.width + gap
    d.text((sheet.width / 2, 720), "由 engine/share.py + engine/render_plan.py 生成 · 示意舞台，非课程视频截图",
           font=share.font(14, False), fill=colors["secondary"], anchor="mm")
    return sheet


def _preview_html(doc):
    colors = doc["colors"]
    vars_css = ";".join(f"{k}:{v}" for k, v in presentation.color_css_vars(colors, "--").items())
    vars_css += f";--radius:{doc['shape']['radius']}px;--key-radius:{doc['shape']['key_radius']}px"
    swatches = "".join(
        f'<div class="sw"><span style="background:{colors[key]}"></span>'
        f'<div><code>{escape(key)}</code><small>{escape(colors[key])}</small></div></div>'
        for key in presentation.COLOR_KEYS)
    typo = doc["typography"]
    fonts = doc["fonts"]
    base = f" · base <code>{escape(str(doc['base']))}</code>" if doc.get("base") else ""
    frames = "".join(
        f'<figure><img src="{name}.png" alt="{label}">'
        f'<figcaption><b>{label}</b><span>{width}×{height}</span></figcaption></figure>'
        for name, label, width, height in (
            ("compact", "紧凑分享", 480, 537), ("square", "方形分享", 1080, 1080),
            ("vertical", "竖屏分享", 1080, 1920)))
    pretty = escape(json.dumps(doc, ensure_ascii=False, indent=2))
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(doc['label'])} · 主题预览</title>
<style>
:root{{{vars_css}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,"Noto Sans CJK SC",sans-serif;line-height:1.6}}
main{{max-width:1180px;margin:0 auto;padding:32px 24px 64px}}
header{{border-bottom:1px solid var(--rule);padding-bottom:20px;margin-bottom:28px}}
.eyebrow{{color:var(--primary);font-weight:700;letter-spacing:.08em;font-size:.8rem;text-transform:uppercase}}
h1{{margin:.2rem 0 .4rem;font-size:2rem}}
.lede{{color:var(--secondary);max-width:760px}}
.meta{{color:var(--secondary);font-size:.9rem}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;align-items:end}}
figure{{margin:0;background:var(--panel);border:1px solid var(--rule);border-radius:var(--radius);padding:12px}}
figure img{{display:block;width:100%;height:auto;border-radius:calc(var(--radius) - 4px)}}
figcaption{{display:flex;justify-content:space-between;gap:8px;margin-top:10px;font-size:.86rem;color:var(--secondary)}}
figcaption b{{color:var(--text)}}
h2{{margin:36px 0 12px;font-size:1.25rem}}
.swatches{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}}
.sw{{display:flex;align-items:center;gap:10px;background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:8px 10px}}
.sw span{{width:34px;height:34px;flex:0 0 34px;border-radius:8px;border:1px solid var(--rule)}}
.sw code{{display:block;font-size:.82rem}}
.sw small{{display:block;color:var(--secondary);font-size:.78rem}}
.tokens{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:12px}}
.token{{background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:10px 12px;font-size:.88rem}}
.token b{{color:var(--primary)}}
.note{{margin-top:28px;padding:12px 14px;border-left:4px solid var(--primary);background:var(--surface);border-radius:0 10px 10px 0;color:var(--secondary)}}
a{{color:var(--primary)}}
details{{margin-top:16px;background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:10px 14px}}
pre{{overflow:auto;font-size:.8rem;background:var(--surface);padding:12px;border-radius:8px}}
</style></head>
<body><main>
<header>
<div class="eyebrow">Motion Studio · 自定义主题预览</div>
<h1>{escape(doc['label'])}</h1>
<p class="lede">{escape(doc['description'])}</p>
<p class="meta">id <code>{escape(doc['id'])}</code>{base} · 布局由 RenderPlan 固定，主题只提供颜色、字体与形状 Token · <a href="theme.json">theme.json</a></p>
</header>
<h2>三端真实渲染（同一份样例步骤）</h2>
<div class="grid">{frames}</div>
<p class="meta"><a href="contact-sheet.png">打开合并对照图 contact-sheet.png</a> · 样例舞台为示意几何体，不是课程视频截图。</p>
<h2>颜色 Token</h2>
<div class="swatches">{swatches}</div>
<h2>字体与形状 Token</h2>
<div class="tokens">
<div class="token"><b>typography</b><br>scale {typo['scale']} · title {typo['title']} · body {typo['body']} · caption {typo['caption']}</div>
<div class="token"><b>shape</b><br>radius {doc['shape']['radius']} px · key_radius {doc['shape']['key_radius']} px</div>
<div class="token"><b>fonts</b><br>body {escape(fonts['body'])} · bold {escape(fonts['bold'])} · mono {escape(fonts['mono'])}</div>
</div>
<p class="note">要做自定义主题：复制 <code>{escape(doc['id'])}</code> 的 JSON，修改 <code>id</code> 与需要的字段（可只写 <code>base</code> 加覆盖项），再运行 <code>python3 tools/theme_preview.py 你的主题.json</code>。确认满意后 <code>python3 studio.py build &lt;课程&gt; --theme 你的主题.json</code> 导出。</p>
<details><summary>规范化主题 JSON（可复制）</summary><pre>{pretty}</pre></details>
</main></body></html>
"""


def main(argv=None):
    cli = argparse.ArgumentParser(description="Preview a built-in or custom presentation theme offline.")
    cli.add_argument("theme", nargs="?", default="studio", help="preset name (studio|classroom|minimal) or theme JSON path")
    cli.add_argument("--out", type=Path, help="output directory (default build/theme-preview/<id>)")
    args = cli.parse_args(argv)
    try:
        result = build_preview(args.theme, args.out)
    except theme_mod.ThemeError as exc:
        cli.error(str(exc))
    print(f"theme preview OK: {result['theme']} ({result['label']}) -> {result['out']}")
    for name in result["files"]:
        print(f"  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
