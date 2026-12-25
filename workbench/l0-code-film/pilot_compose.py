"""Composite the code panel, title and counters onto the rendered frames."""

import hashlib
import json
import l0_incremental
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "frames_raw")
OUT = os.path.join(ROOT, "frames")
MANIFEST = os.path.join(ROOT, "compose_manifest.json")
os.makedirs(OUT, exist_ok=True)

W, H = 1280, 720
BG = (18, 20, 24)
PANEL = (26, 28, 33)
DIM = (120, 126, 136)
TEXT = (206, 210, 216)
HOT = (240, 150, 60)
ACCENT = (232, 92, 56)

CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
MONO = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
MONO_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 12)
TITLE = ImageFont.truetype(CJK_BOLD, 30, index=2)
SUB = ImageFont.truetype(CJK, 14, index=2)
TAG = ImageFont.truetype(CJK_BOLD, 15, index=2)
STAT = ImageFont.truetype(CJK, 17, index=2)

NAMES = {
    "chassis": "底盘", "wheels": "车轮", "axles": "车轴", "cab": "驾驶室",
    "cab roof": "车顶", "windshield": "风挡", "bed floor": "货箱地板",
    "bed ribs": "货箱横梁", "bed walls": "货箱围板", "headboard": "挡货板",
    "bumper": "保险杠", "headlights": "车灯", "mirrors": "后视镜",
    "exhaust": "排气筒", "fuel tank": "油箱",
}


def zh(label):
    base, sep, tail = label.partition(" · ")
    return NAMES.get(base, base) + (sep + tail if sep else "")

with open(os.path.join(ROOT, "stats.json")) as handle:
    stats = json.load(handle)
with open(os.path.join(ROOT, "truck_build.py")) as handle:
    source = handle.read().splitlines()

CODE_X, CODE_Y, LINE_H = 44, 140, 20
VISIBLE = 26
PANEL_W = 590

# Everything drawn on top of the render that is not the render itself. Changing any of it
# invalidates every composited frame, which is the honest cost of a title edit.
CONFIG = dict(
    size=[W, H], bg=BG, panel=PANEL, dim=DIM, text=TEXT, hot=HOT, accent=ACCENT,
    fonts=[CJK_BOLD, CJK, "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
    sizes=[30, 14, 15, 17, 15, 12],
    layout=[CODE_X, CODE_Y, LINE_H, VISIBLE, PANEL_W], shot=[606, 341], shot_at=[664, 160],
    title="代码 → 模型", subtitle="皮卡 · 每个零件都由一行代码生成",
)
SIGNATURE = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()


def digest_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


# Bump when digest_pixels changes meaning: the memo table stores digests, so a new algorithm
# reading old entries would keep reporting the old answer, and every frame would look reused.
PIXEL_SCHEMA = 2

previous = {}
# byte digest -> pixel digest. Decompressing 336 frames costs about 3 s; hashing them costs
# 0.4 s, so an untouched rerun should not pay for the decompression again.
pixels = {}
if os.path.isfile(MANIFEST):
    try:
        with open(MANIFEST) as handle:
            old = json.load(handle)
        if old.get("signature") == SIGNATURE and old.get("pixelSchema") == PIXEL_SCHEMA:
            previous = old.get("frames", {})
            pixels = old.get("pixels", {})
    except (ValueError, KeyError):
        previous = {}


def pixel_digest(path):
    """Pixel digest, memoised on the file bytes: a rerender changes the bytes, not the picture."""
    raw = digest_file(path)
    known = pixels.get(raw)
    if known:
        return raw, known
    picture = l0_incremental.digest_pixels(path)
    pixels[raw] = picture
    return raw, picture


def code_window(line):
    half = VISIBLE // 2
    start = max(1, line - half)
    end = min(len(source), start + VISIBLE - 1)
    start = max(1, end - VISIBLE + 1)
    return start, end


def frame_key(entry, raw_sha):
    """A frame changes if its render changed, if anything printed about it changed, or if
    the code window around its line changed.

    The label goes in already translated, so renaming one part in NAMES invalidates only the
    frames that show it, instead of the whole film."""
    start, end = code_window(entry["line"])
    return hashlib.sha256(json.dumps(dict(
        signature=SIGNATURE, raw=raw_sha, line=entry["line"], label=zh(entry["label"]),
        parts=entry["parts"], triangles=entry["triangles"],
        totalParts=entry["totalParts"], totalTriangles=entry["totalTriangles"],
        window=source[start - 1:end]), sort_keys=True).encode()).hexdigest()


rendered = skipped = 0
manifest = {}
for entry in stats["perFrame"]:
    frame = entry["frame"]
    name = "%04d.png" % frame
    raw_path = os.path.join(RAW, name)
    target = os.path.join(OUT, name)
    # Key on the picture, not on the file: a rerender of the same frame differs in its
    # tEXt Time chunk, and rebuilding the overlay for an identical picture is pure waste.
    raw_bytes, picture = pixel_digest(raw_path)
    key = frame_key(entry, picture)
    old = previous.get(name)
    if old and old.get("key") == key and os.path.isfile(target):
        if digest_file(target) == old.get("sha256"):
            manifest[name] = old
            skipped += 1
            continue

    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    # title block, mirrors the reference film's "
    draw.rectangle([40, 32, 46, 88], fill=ACCENT)
    draw.text((60, 30), "代码 → 模型", font=TITLE, fill=(238, 240, 244))
    draw.text((60, 76), "皮卡 · 每个零件都由一行代码生成", font=SUB, fill=DIM)

    # code panel
    draw.rectangle([CODE_X - 16, CODE_Y - 34, CODE_X + PANEL_W, CODE_Y + VISIBLE * LINE_H + 8], fill=PANEL)
    draw.text((CODE_X, CODE_Y - 28), "truck_build.py", font=MONO_SMALL, fill=DIM)
    start, end = code_window(entry["line"])
    for offset, number in enumerate(range(start, end + 1)):
        y = CODE_Y + offset * LINE_H
        text = source[number - 1]
        current = number == entry["line"]
        if current:
            draw.rectangle([CODE_X - 10, y - 2, CODE_X + PANEL_W - 6, y + LINE_H - 4], fill=(70, 40, 16))
        draw.text((CODE_X + 6, y), f"{number:>3}", font=MONO, fill=(88, 92, 100) if not current else HOT)
        draw.text((CODE_X + 46, y), text[:60], font=MONO, fill=HOT if current else TEXT)

    # viewport
    shot = Image.open(os.path.join(RAW, f"{frame:04d}.png")).convert("RGB")
    shot = shot.resize((606, 341), Image.LANCZOS)
    canvas.paste(shot, (664, 160))

    # counter block; numbers come from the scene, not from the script's own text
    parts = f'{entry["parts"]:,} / {entry["totalParts"]:,}'
    tris = f'{entry["triangles"]:,} / {entry["totalTriangles"]:,}'
    for text, y, color in ((f"零件 {parts}", 632, TEXT), (f"三角面 {tris}", 660, DIM)):
        draw.text((1252 - draw.textlength(text, font=STAT), y), text, font=STAT, fill=color)
    label = zh(entry["label"])
    draw.text((664, 518), label, font=TAG, fill=ACCENT)

    canvas.save(target)
    manifest[name] = dict(key=key, sha256=digest_file(target), raw=raw_bytes)
    rendered += 1

with open(MANIFEST, "w") as handle:
    json.dump({"schema": 1, "signature": SIGNATURE, "pixelSchema": PIXEL_SCHEMA,
               "frames": manifest, "pixels": dict(sorted(pixels.items())[-2000:])},
              handle, ensure_ascii=False, indent=1)
print(f"composited {rendered} frames, reused {skipped} of {len(stats['perFrame'])}")