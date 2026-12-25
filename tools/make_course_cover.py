"""Compose a course cover (1200×675 WebP) from a real film still plus typography.

课程封面是仓库资产 `docs/media/covers/<课程>.webp`，由建站脚本按名字取用；没有这张图，
卡片只能落到渐变占位壳上，看起来像"这节课没有作品图"。这个工具把成片里的一帧当底图，
压一层左侧暗渐变，再叠课程标题，产出与既有封面同一尺寸的封面。

用法：

    python3 tools/make_course_cover.py \
        --film lesson.mp4 --expect-sha256 <artifacts.index.json 里的 lesson.mp4 摘要> \
        --eyebrow "ARACHNE / N29 · 原生程序化" \
        --title "原生折返百褶裙" \
        --subtitle "16 个单向折返 · 真实面组双色 · 独立腰头与黄铜双扣" \
        --note "程序化几何 · 无面板成片截帧" \
        --out docs/media/covers/n29-native-pleated-skirt.webp

底图不足 16:9 会居中裁切；文字超宽会按词换行，最多三行。
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1200, 675
MARGIN_X = 64
SHADE_W = 780
TEXT_BOX = (MARGIN_X - 24, 60, 820, 380)
FONT_DIR = Path("/usr/share/fonts/opentype/noto")
FONTS = {
    "bold": FONT_DIR / "NotoSansCJK-Bold.ttc",
    "medium": FONT_DIR / "NotoSansCJK-Medium.ttc",
    "regular": FONT_DIR / "NotoSansCJK-Regular.ttc",
}
ACCENT = (140, 228, 219)
TITLE_FG = (240, 246, 247)
SUB_FG = (207, 224, 226)
NOTE_FG = (150, 172, 178)


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS[kind]
    if not path.is_file():
        raise SystemExit(f"缺少字体 {path}；封面文字依赖 Noto Sans CJK")
    return ImageFont.truetype(str(path), size)


def _cover_crop(img: Image.Image) -> Image.Image:
    """居中裁成 16:9 再缩放到封面尺寸，避免拉伸。"""
    src_ratio = img.width / img.height
    dst_ratio = W / H
    if src_ratio > dst_ratio:
        new_w = int(img.height * dst_ratio)
        left = (img.width - new_w) // 2
        img = img.crop((left, 0, left + new_w, img.height))
    elif src_ratio < dst_ratio:
        new_h = int(img.width / dst_ratio)
        top = (img.height - new_h) // 2
        img = img.crop((0, top, img.width, top + new_h))
    return img.resize((W, H), Image.LANCZOS).convert("RGB")


def _shade_mask(width: int = SHADE_W, peak: int = 232, gamma: float = 1.25) -> Image.Image:
    """Left-to-right alpha ramp: 232 at x=0, fading to 0 at x=SHADE_W.

    A plain linear_gradient() ends at 255, which leaves a hard vertical seam where the
    shaded strip meets the untouched still.
    """
    mask = Image.new("L", (width, H), 0)
    draw = ImageDraw.Draw(mask)
    for x in range(width):
        alpha = int(peak * max(0.0, 1.0 - x / width) ** gamma)
        draw.line([(x, 0), (x, H)], fill=alpha)
    return mask


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int, limit: int = 3) -> list[str]:
    lines, line = [], ""
    for ch in text:
        if draw.textlength(line + ch, font=font) <= max_w or not line:
            line += ch
        else:
            lines.append(line)
            line = ch
            if len(lines) == limit - 1:
                break
    if line:
        lines.append(line)
    return lines[:limit]


def compose_image(crop: Image.Image, eyebrow: str, title: str, subtitle: str, note: str) -> Image.Image:
    # 亮底成片（浅色背景的鞋子、白衬衫）上压字读不清：先按未加阴影的原始亮度判断，
    # 决定阴影强度，必要时再补一层文字底板。
    block = crop.crop(TEXT_BOX).convert("L").resize((1, 1), Image.BOX).getpixel((0, 0))
    left_mean = crop.crop((0, 0, SHADE_W, H)).convert("L").resize((1, 1), Image.BOX).getpixel((0, 0))
    base = crop.copy()
    width = SHADE_W + 220 if left_mean > 110 else SHADE_W
    peak = 250 if left_mean > 110 else 232
    gamma = 0.85 if left_mean > 110 else 1.25
    base.paste(Image.new("RGB", (width, H), (6, 14, 18)), (0, 0), _shade_mask(width, peak, gamma))
    if block > 100:
        # 羽化暗斑：硬边圆角矩形会在白衬衫上切出一条假边框，模糊过的椭圆更像自然压暗。
        soft = Image.new("L", (W, H), 0)
        ImageDraw.Draw(soft).ellipse([-160, -40, 900, 430], fill=min(190, int((block - 90) * 1.6) + 60))
        soft = soft.filter(ImageFilter.GaussianBlur(70))
        base = Image.composite(Image.new("RGB", (W, H), (6, 12, 16)), base, soft)
    draw = ImageDraw.Draw(base)
    draw.rectangle([MARGIN_X, 92, MARGIN_X + 44, 95], fill=ACCENT)
    draw.text((MARGIN_X, 112), eyebrow, font=_font("medium", 19), fill=ACCENT)
    y = 156
    title_font = _font("bold", 64)
    for line in _wrap(draw, title, title_font, 640):
        draw.text((MARGIN_X, y), line, font=title_font, fill=TITLE_FG)
        y += 76
    y += 26
    sub_font = _font("medium", 27)
    for line in _wrap(draw, subtitle, sub_font, 620):
        draw.text((MARGIN_X, y), line, font=sub_font, fill=SUB_FG)
        y += 38
    if note:
        draw.text((MARGIN_X, H - 74), note, font=_font("regular", 18), fill=NOTE_FG)
    return base


def last_still(film: Path) -> Image.Image:
    """取成片 95% 处的一帧：构件已经长全，又避开正片末帧偶尔取不到的问题。"""
    duration = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(film)],
        capture_output=True, text=True, check=True).stdout.strip())
    tmp = Path(tempfile.mkdtemp(prefix="cover-")) / "still.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{duration * 0.95:.2f}",
                    "-i", str(film), "-frames:v", "1", str(tmp)], check=True)
    return _cover_crop(Image.open(tmp))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--still", type=Path, help="成片截帧（PNG/JPG）")
    src.add_argument("--film", type=Path, help="成片 MP4；自动取 95% 处的一帧")
    ap.add_argument("--expect-sha256", help="成片的 SHA-256；必须等于 artifacts.index.json 登记的摘要，"
                                            "不能用未经校验的成片副本取帧")
    ap.add_argument("--eyebrow", required=True, help="顶部一行小字，例如 ARACHNE / N29 · 原生程序化")
    ap.add_argument("--title", required=True, help="课程标题")
    ap.add_argument("--subtitle", default="", help="一句作品说明，按 · 分段更易读")
    ap.add_argument("--note", default="", help="左下角小字，写清素材来源")
    ap.add_argument("--out", required=True, type=Path, help="输出，推荐 docs/media/covers/<课程>.webp")
    args = ap.parse_args()
    still = args.still if args.still else None
    if args.film:
        if not args.expect_sha256:
            raise SystemExit("--film 需要 --expect-sha256：封面必须来自登记过摘要的成片")
        digest = hashlib.sha256(args.film.read_bytes()).hexdigest()
        if digest != args.expect_sha256:
            raise SystemExit(f"{args.film} 摘要不符：{digest} != {args.expect_sha256}")
    crop = _cover_crop(Image.open(still)) if still else last_still(args.film)
    img = compose_image(crop, args.eyebrow, args.title, args.subtitle, args.note)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(args.out, "WEBP", quality=86, method=6)
    print(f"{args.out} {img.width}×{img.height} {args.out.stat().st_size} bytes")


if __name__ == "__main__":
    main()