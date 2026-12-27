"""Extract a verified film frame, or explicitly create a separate editorial cover.

课程封面是仓库资产 `docs/media/covers/<课程>.webp`，由建站脚本按名字取用；没有这张图，
卡片只能落到渐变占位壳上，看起来像"这节课没有作品图"。这个工具把成片里的一帧当底图，
压一层左侧暗渐变，再叠课程标题，产出与既有封面同一尺寸的封面。

用法：

    python3 tools/make_course_cover.py \
        --composite --film lesson.mp4 --expect-sha256 <artifacts.index.json 里的 lesson.mp4 摘要> \
        --eyebrow "ARACHNE / N29 · 原生程序化" \
        --title "原生折返百褶裙" \
        --subtitle "16 个单向折返 · 真实面组双色 · 独立腰头与黄铜双扣" \
        --note "程序化几何 · 无面板成片截帧" \
        --out docs/media/covers/n29-native-pleated-skirt.webp

精确影片封面默认使用 --film --course --release --source-video-sha256 --out（可选 --frame/--check），不重排文字。只有明确选择 --composite 或提供 --still 才生成宣传合成图；这类图不拥有精确帧来源记录。底图不足 16:9 的宣传合成会居中裁切。
"""
from __future__ import annotations

import argparse
import hashlib
import json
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


RESIZE='Pillow LANCZOS, RGB, 16:9 full-frame'
CONTAIN='Pillow LANCZOS, RGB, full-frame contain 16:9, pad RGB 14,20,24'
CONTAIN_RGB=(14,20,24)


def digest(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def decode_frame(film, frame, *, resize=RESIZE):
    if resize not in (RESIZE,CONTAIN): raise ValueError("unsupported film cover resize")
    rows=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(film)],timeout=30))['streams']
    if len(rows)!=1: raise ValueError('film has no video stream')
    w,h=rows[0]['width'],rows[0]['height']
    if resize==RESIZE and w*9!=h*16: raise ValueError('course cover requires full 16:9 title frame; no silent crop')
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(film),'-map','0:v:0',
                                 '-vf',f'select=eq(n\\,{frame})','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'],timeout=120)
    if len(raw)!=w*h*3: raise ValueError('requested frame absent or malformed')
    image=Image.frombytes('RGB',(w,h),raw)
    if resize==RESIZE:
        return image.resize((W,H),Image.Resampling.LANCZOS)
    # Explicitly preserve the entire decoded frame. Fit with integer floor
    # on the constrained axis; a one-pixel odd remainder goes right/bottom.
    nw,nh=(W,max(1,h*W//w)) if w*H>=h*W else (max(1,w*H//h),H)
    fitted=Image.new('RGB',(W,H),CONTAIN_RGB)
    fitted.paste(image.resize((nw,nh),Image.Resampling.LANCZOS),((W-nw)//2,(H-nh)//2))
    return fitted


def make_cover(film,out,*,course,release,source_video_sha256,frame=0,check=False,resize=RESIZE):
    film,out=Path(film),Path(out)
    if type(frame) is not int or frame<0: raise ValueError('frame must be a zero-based non-negative integer')
    if digest(film)!=source_video_sha256: raise ValueError('source video SHA-256 mismatch')
    image=decode_frame(film,frame,resize=resize);expected=image.tobytes();sidecar=out.with_suffix(out.suffix+'.json')
    if not check:
        out.parent.mkdir(parents=True,exist_ok=True)
        image.save(out,'WEBP',lossless=True,method=6)
    with Image.open(out) as loaded:
        if loaded.size!=(W,H) or loaded.convert('RGB').tobytes()!=expected:
            raise ValueError('cover pixels differ from selected resized film frame')
    data={'schema':'bams-film-frame-cover-v1','course':course,'release':release,'sourceVideoSha256':source_video_sha256,
          'frame':frame,'width':W,'height':H,'resize':resize,'coverSha256':digest(out),
          'pixelSha256':hashlib.sha256(expected).hexdigest()}
    if check:
        if json.loads(sidecar.read_text())!=data: raise ValueError('cover provenance sidecar mismatch')
    else: sidecar.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--still", type=Path, help="成片截帧（PNG/JPG）")
    src.add_argument("--film", type=Path, help="成片 MP4；默认提取精确标题帧")
    ap.add_argument("--composite", action="store_true", help="明确制作宣传排版图，不声明真实首帧")
    ap.add_argument("--course", help="精确帧模式：课程 ID")
    ap.add_argument("--release", help="精确帧模式：发布版本")
    ap.add_argument("--source-video-sha256", help="精确帧模式：原影片摘要")
    ap.add_argument("--frame", type=int, default=0, help="精确帧模式：零基帧号")
    ap.add_argument("--check", action="store_true", help="校验已存精确帧与来源记录")
    ap.add_argument("--contain", action="store_true", help="精确帧模式：完整画面适配16:9并补深灰边，不裁剪")
    ap.add_argument("--expect-sha256", help="成片的 SHA-256；必须等于 artifacts.index.json 登记的摘要，"
                                            "不能用未经校验的成片副本取帧")
    ap.add_argument("--eyebrow", help="顶部一行小字，例如 ARACHNE / N29 · 原生程序化")
    ap.add_argument("--title", help="课程标题")
    ap.add_argument("--subtitle", default="", help="一句作品说明，按 · 分段更易读")
    ap.add_argument("--note", default="", help="左下角小字，写清素材来源")
    ap.add_argument("--out", required=True, type=Path, help="输出，推荐 docs/media/covers/<课程>.webp")
    args = ap.parse_args()
    if args.film and not args.composite:
        if not (args.course and args.release and args.source_video_sha256):
            ap.error("精确影片封面需要 --course、--release、--source-video-sha256；宣传合成另用 --composite")
        if args.eyebrow or args.title or args.subtitle or args.note or args.expect_sha256:
            ap.error("精确影片封面不能再次叠字或使用合成模式参数")
        record = make_cover(args.film, args.out, course=args.course, release=args.release,
                            source_video_sha256=args.source_video_sha256, frame=args.frame, check=args.check,
                            resize=CONTAIN if args.contain else RESIZE)
        print(json.dumps(record, ensure_ascii=False))
        return
    if args.check or args.contain or args.course or args.release or args.source_video_sha256 or args.frame != 0:
        ap.error("精确帧校验参数不能用于宣传合成")
    if not (args.eyebrow and args.title):
        ap.error("宣传合成需要 --eyebrow 与 --title")
    # Never overwrite a provenance-bound image with an unrelated composite.
    if args.out.with_suffix(args.out.suffix + ".json").exists():
        ap.error("该路径已有精确帧来源记录；请另存宣传合成图")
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