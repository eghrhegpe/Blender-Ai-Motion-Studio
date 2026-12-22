"""V21 share derivatives: per-step forum GIF/WebP strips, 1080x1920 vertical and 1080x1080 square clips.

Runs inside a build run directory after page.py, e.g. `python engine/share.py cup.json [--only gif|vertical|square]`.
It only reads the already published artifacts (lesson.mp4, lesson.ir.json, lesson.meta.json) and writes
output/<course>/share/. Needs ffmpeg and Pillow; no Blender, no GL context, so it can also be pointed at
any built lesson directory.

Layouts are composed natively at the target pixel size: the 960x810 viewport region of the master video
(crop 0,0,960,810 - pointer, callouts and frame chrome are already baked in) becomes the stage, and the
title / key caps / hint strip is drawn at target resolution so forum GIFs stay readable without the
480px sidebar.
"""
import argparse, json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw
import theme
import render_plan

GIF_WIDTH = 480
GIF_FPS = 12
WEBP_QUALITY = 72
VERT_W, VERT_H = 1080, 1920
SQUARE_W, SQUARE_H = 1080, 1080
SQUARE_STAGE_H = 880

THEME = theme.active()


def set_theme(theme_doc):
    """Rebind layout colors/fonts to the same Theme consumed by cut.py and page.py."""
    global THEME, INK, PANEL, AQUA, DIM, PAPER, AMBER, CAP_DONE, CAP_NEXT, RULE, KEY_RADIUS
    THEME = theme_doc
    c = theme_doc['colors']
    INK, PANEL, AQUA, DIM, PAPER, AMBER = (
        c['background'], c['panel'], c['primary'], c['secondary'], c['text'], c['accent'])
    CAP_DONE, CAP_NEXT, RULE = c['cap_done'], c['cap_next'], c['rule']
    KEY_RADIUS = theme_doc['shape']['key_radius']


set_theme(THEME)


def font(size, bold=True):
    return theme.font(THEME, size, bold)


def display_keys(step):
    """Key row exactly as cut.shot renders it in the movie (shared Content helper)."""
    return render_plan.display_keys(step)


def key_states(step, local):
    """[(cap text, 'active'|'past'|'next', hint)] for the frame `local` inside the step."""
    return render_plan.key_states(step, local)


# ---------------------------------------------------------------- compact (forum GIF / WebP)

def compact_geometry(width=GIF_WIDTH):
    """Geometry for the compact strip; canonical formula lives in render_plan."""
    return render_plan.compact_geometry(width)


def _measure(text, size, bold=True):
    return font(size, bold).getlength(text)


def _pixel_size(size, bold=True):
    return font(size, bold).size


def _cap_width(draw, key, f, cap_h, k):
    return max(cap_h * 0.95, draw.textlength(key, font=f) + 16 * k)


def compact_frame(stage, step, local, total, meta, geo):
    layout = render_plan.compact_layout(
        step, local, total, width=stage.width, geo=geo,
        measure=_measure, pixel_size=_pixel_size)
    img = Image.new('RGB', (layout.width, layout.height), PANEL)
    img.paste(stage, (0, 0))
    d = ImageDraw.Draw(img)
    rx, ry, rw, rh = layout.plan.region("stage_rule").rect
    d.rectangle((rx, ry, rx + rw, ry + rh), fill=RULE)
    t = layout.title
    d.text((t.x, t.y), t.text, font=font(t.font_size), fill=PAPER, anchor=t.anchor)
    c = layout.counter
    d.text((c.x, c.y), c.text, font=font(c.font_size, c.bold), fill=DIM, anchor=c.anchor)
    for kb in layout.keys:
        if kb.separator:
            sp = kb.separator
            d.text((sp.x, sp.y), sp.text, font=font(sp.font_size, sp.bold), fill=DIM, anchor=sp.anchor)
        fill, fg = (AMBER, INK) if kb.state == 'active' else (CAP_DONE, AQUA) if kb.state == 'past' else (CAP_NEXT, DIM)
        d.rounded_rectangle((kb.x, kb.y, kb.x + kb.width, kb.y + kb.height),
                            radius=round(KEY_RADIUS * layout.key_radius_factor), fill=fill)
        d.text((kb.x + kb.width / 2, kb.y + kb.height / 2), kb.key,
               font=font(kb.font_size), fill=fg, anchor='mm')
    hint = layout.hint
    if hint:
        d.text((hint.x, hint.y), hint.text, font=font(hint.font_size, hint.bold),
               fill=AQUA, anchor=hint.anchor)
    return img


def vertical_frame(stage, step, local, total, meta):
    layout = render_plan.vertical_layout(
        step, local, total, meta, stage_width=stage.width, stage_height=stage.height,
        measure=_measure, pixel_size=_pixel_size)
    img = Image.new('RGB', (render_plan.SHARE_VERT_WIDTH, render_plan.SHARE_VERT_HEIGHT), INK)
    d = ImageDraw.Draw(img)
    h = layout.header_title
    d.text((h.x, h.y), h.text, font=font(h.font_size, h.bold), fill=AQUA, anchor=h.anchor)
    c = layout.counter
    d.text((c.x, c.y), c.text, font=font(c.font_size, c.bold), fill=DIM, anchor=c.anchor)
    tx, ty, tw, th = layout.progress_track
    d.rounded_rectangle((tx, ty, tx + tw, ty + th), 3, fill=RULE)
    fx, fy, fw, fh = layout.progress_fill
    d.rounded_rectangle((fx, fy, fx + fw, fy + fh), 3, fill=AQUA)
    sx, sy, _, _ = layout.plan.region("stage").rect
    img.paste(stage, (int(sx), int(sy)))
    t = layout.title
    d.text((t.x, t.y), t.text, font=font(t.font_size, t.bold), fill=PAPER, anchor=t.anchor)
    for kb in layout.keys:
        fill, fg = (AMBER, INK) if kb.state == 'active' else (CAP_DONE, AQUA) if kb.state == 'past' else (CAP_NEXT, DIM)
        d.rounded_rectangle((kb.x, kb.y, kb.x + kb.width, kb.y + kb.height),
                            radius=round(KEY_RADIUS * layout.key_radius_factor), fill=fill)
        d.text((kb.x + kb.width / 2, kb.y + kb.height / 2), kb.key,
               font=font(kb.font_size), fill=fg, anchor='mm')
    hint = layout.hint
    if hint:
        d.text((hint.x, hint.y), hint.text, font=font(hint.font_size, hint.bold),
               fill=AQUA, anchor=hint.anchor)
    f = layout.footer
    d.text((f.x, f.y), f.text, font=font(f.font_size, f.bold), fill=DIM, anchor=f.anchor)
    return img


def square_frame(stage, step, local, total, meta):
    layout = render_plan.square_layout(
        step, local, total, meta, stage_width=stage.width, stage_height=stage.height,
        measure=_measure, pixel_size=_pixel_size)
    img = Image.new('RGB', (layout.width, layout.height), INK)
    d = ImageDraw.Draw(img)
    sx, sy, _, _ = layout.plan.region("stage").rect
    img.paste(stage, (int(sx), int(sy)))
    rx, ry, rw, rh = layout.plan.region("stage_rule").rect
    d.rectangle((rx, ry, rx + rw, ry + rh), fill=RULE)
    tx, ty, tw, th = layout.progress_track
    d.rounded_rectangle((tx, ty, tx + tw, ty + th), 2, fill=RULE)
    fx, fy, fw, fh = layout.progress_fill
    d.rounded_rectangle((fx, fy, fx + fw, fy + fh), 2, fill=AQUA)
    h = layout.header_title
    d.text((h.x, h.y), h.text, font=font(h.font_size, h.bold), fill=AQUA, anchor=h.anchor)
    c = layout.counter
    d.text((c.x, c.y), c.text, font=font(c.font_size, c.bold), fill=DIM, anchor=c.anchor)
    t = layout.title
    d.text((t.x, t.y), t.text, font=font(t.font_size, t.bold), fill=PAPER, anchor=t.anchor)
    for kb in layout.keys:
        if kb.separator:
            sp = kb.separator
            d.text((sp.x, sp.y), sp.text, font=font(sp.font_size, sp.bold), fill=DIM, anchor=sp.anchor)
        fill, fg = (AMBER, INK) if kb.state == 'active' else (CAP_DONE, AQUA) if kb.state == 'past' else (CAP_NEXT, DIM)
        d.rounded_rectangle((kb.x, kb.y, kb.x + kb.width, kb.y + kb.height),
                            radius=round(KEY_RADIUS * layout.key_radius_factor), fill=fill)
        d.text((kb.x + kb.width / 2, kb.y + kb.height / 2), kb.key,
               font=font(kb.font_size), fill=fg, anchor='mm')
    hint = layout.hint
    if hint:
        d.text((hint.x, hint.y), hint.text, font=font(hint.font_size, hint.bold),
               fill=AQUA, anchor=hint.anchor)
    f = layout.footer
    d.text((f.x, f.y), f.text, font=font(f.font_size, f.bold), fill=DIM, anchor=f.anchor)
    return img


def _stage_frames(video, t0, duration, fps, w, h, crop=(0, 0, 960, 810)):
    cx, cy, cw, ch = crop
    vf = f'fps={fps},crop={cw}:{ch}:{cx}:{cy},scale={w}:{h}:flags=lanczos'
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{t0:.6f}', '-t', f'{duration:.6f}', '-i', str(video),
           '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    try:
        while True:
            data = proc.stdout.read(size)
            if len(data) < size:
                break
            yield data
    finally:
        proc.stdout.close()
        if proc.wait() != 0:
            raise RuntimeError(f'ffmpeg decode failed for {video}')


def _encoder(cmd):
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def _finish(proc):
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError('ffmpeg encode failed: ' + ' '.join(proc.args))


def encode_gif(video, plan, width, geo, total, meta, gif_path, webp_path):
    """Encode one animated GIF + WebP from `plan`, a list of (step, t0, duration) segments.

    A single step gives the per-step strip; the whole course in order gives the merged full-lesson GIF.
    """
    h = geo['height']
    raw = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{h}',
           '-r', str(GIF_FPS), '-i', '-']
    gif = _encoder(raw + ['-filter_complex',
                          'split[a][b];[a]palettegen=stats_mode=diff[p];'
                          '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle',
                          '-loop', '0', str(gif_path)])
    webp = _encoder(raw + ['-c:v', 'libwebp_anim', '-lossless', '0', '-q:v', str(WEBP_QUALITY), '-loop', '0', str(webp_path)])
    frames = 0
    for step, t0, duration in plan:
        for j, data in enumerate(_stage_frames(video, t0, duration, GIF_FPS, width, geo['stage_h'])):
            local = min(step['length'] - 1, round(j * meta['fps'] / GIF_FPS))
            stage = Image.frombytes('RGB', (width, geo['stage_h']), data)
            buf = compact_frame(stage, step, local, total, meta, geo).tobytes()
            gif.stdin.write(buf)
            webp.stdin.write(buf)
            frames += 1
    _finish(gif)
    _finish(webp)
    return frames


def encode_vertical(video, plan, path, total, meta):
    """Encode a 1080x1920 H.264+AAC clip from `plan`, a list of (step, t0, duration) segments.

    The audio slice is taken from the same span of the master video, so one step gives a short clip
    and the whole course gives the merged full-lesson vertical video.
    """
    span0 = plan[0][1]
    span = sum(duration for _, _, duration in plan)
    encoder = _encoder([
        'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{VERT_W}x{VERT_H}',
        '-r', str(meta['fps']), '-i', '-', '-ss', f'{span0:.6f}', '-t', f'{span:.6f}', '-i', str(video),
        '-map', '0:v:0', '-map', '1:a:0?', '-t', f'{span:.6f}',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(path)])
    frames = 0
    # 960x810 viewport scaled 1.125x -> 1080x911 stage (same aspect as the master lesson frame)
    for step, t0, duration in plan:
        for j, data in enumerate(_stage_frames(video, t0, duration, meta['fps'], VERT_W, round(810 * VERT_W / 960))):
            local = min(step['length'] - 1, j)
            stage = Image.frombytes('RGB', (VERT_W, round(810 * VERT_W / 960)), data)
            encoder.stdin.write(vertical_frame(stage, step, local, total, meta).tobytes())
            frames += 1
    _finish(encoder)
    return frames


def encode_square(video, plan, path, total, meta):
    """Encode a 1080x1080 H.264+AAC clip from `plan` (same segment contract as vertical)."""
    span0 = plan[0][1]
    span = sum(duration for _, _, duration in plan)
    encoder = _encoder([
        'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{SQUARE_W}x{SQUARE_H}',
        '-r', str(meta['fps']), '-i', '-', '-ss', f'{span0:.6f}', '-t', f'{span:.6f}', '-i', str(video),
        '-map', '0:v:0', '-map', '1:a:0?', '-t', f'{span:.6f}',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(path)])
    frames = 0
    for step, t0, duration in plan:
        for j, data in enumerate(_stage_frames(video, t0, duration, meta['fps'], SQUARE_W, SQUARE_STAGE_H,
                                               crop=render_plan.SHARE_SQUARE_CROP)):
            local = min(step['length'] - 1, j)
            stage = Image.frombytes('RGB', (SQUARE_W, SQUARE_STAGE_H), data)
            encoder.stdin.write(square_frame(stage, step, local, total, meta).tobytes())
            frames += 1
    _finish(encoder)
    return frames


USAGE = """分享格式说明（由 python studio.py build <课程> --share 生成）

step-NN.gif    论坛/IM 内嵌用：480 宽、12fps、无限循环，视口 + 标题 + 按键条 + 当前提示
step-NN.webp   同版式的动画 WebP，体积约为 GIF 的 1/5，适合支持 WebP 的现代论坛
vertical/step-NN.mp4   竖屏短片 1080x1920、30fps、H.264 + AAC，每步一条（2-6 秒），
                       可直接投 YouTube Shorts / 抖音 / 视频号 / B 站竖屏
full.gif       合并版：把整门课的步骤按顺序连成一条 480 宽、12fps 的 GIF（版式同单步版，
               带步骤计数与按键条），适合整段展示完整建模流程；体积较大（杯子 21 步约 11-14 MB）
full.webp      合并版的动画 WebP，画质与 full.gif 相同，体积约 1/10，体积敏感时优先用它
vertical/full.mp4      合并版竖屏课：整门课全部步骤连成一条 1080x1920、30fps、H.264 + AAC 的完整教学视频，
                       时长等于各步之和（不含片头片尾），适合作为竖屏平台的正片投稿
square/step-NN.mp4     方形短片 1080x1080、30fps、H.264 + AAC，每步一条，适合小红书/朋友圈/信息流方图视频
square/full.mp4        合并版方形课：整门课全部步骤连成一条 1080x1080 的完整教学视频
manifest.json  每步与合并版的时长、帧数、字节数与文件名，便于批量发帖或上传
横屏完整课仍是上一级目录的 lesson.mp4（1440x810，30fps，H.264 + AAC，含片头片尾），直接上传 B 站/YouTube。
平台单图限制较小（如 5 MB）时：合并版请用 full.webp，或改用单步 GIF 分楼/分段发布。
"""


def build_share(source, only='all'):
    source = Path(source).resolve()
    out = source.parent / 'output' / source.stem
    meta = json.loads((out / 'lesson.meta.json').read_text(encoding='utf8'))
    set_theme(theme.from_meta(meta.get('theme')))
    video = out / 'lesson.mp4'
    if not video.exists():
        raise FileNotFoundError(video)
    share = out / 'share'
    share.mkdir(exist_ok=True)
    steps = meta['steps']
    total = len(steps)
    fps = meta['fps']
    report = dict(version=1, theme=THEME['id'], gif_width=GIF_WIDTH, gif_fps=GIF_FPS,
                  vertical=dict(width=VERT_W, height=VERT_H, fps=fps),
                  square=dict(width=SQUARE_W, height=SQUARE_H, fps=fps), steps=[], merged={})
    geo = compact_geometry(GIF_WIDTH)
    plans = [(st, st['start'] / fps, st['length'] / fps) for st in steps]
    whole = (sum(st['length'] for st in steps) / fps) if steps else 0.0

    if only in ('all', 'gif'):
        for st, t0, duration in plans:
            name = f"step-{st['index'] + 1:02d}"
            gif_path, webp_path = share / f'{name}.gif', share / f'{name}.webp'
            frames = encode_gif(video, [(st, t0, duration)], GIF_WIDTH, geo, total, meta, gif_path, webp_path)
            report['steps'].append(dict(index=st['index'], title=st['title'], gif=gif_path.name, webp=webp_path.name,
                                        gif_bytes=gif_path.stat().st_size, webp_bytes=webp_path.stat().st_size,
                                        frames=frames, duration=round(duration, 3)))
        if steps:
            gif_path, webp_path = share / 'full.gif', share / 'full.webp'
            frames = encode_gif(video, plans, GIF_WIDTH, geo, total, meta, gif_path, webp_path)
            report['merged'].update(gif=gif_path.name, gif_bytes=gif_path.stat().st_size,
                                    webp=webp_path.name, webp_bytes=webp_path.stat().st_size,
                                    frames=frames, duration=round(whole, 3))
    else:
        for st in steps:
            report['steps'].append(dict(index=st['index'], title=st['title']))

    if only in ('all', 'vertical'):
        folder = share / 'vertical'
        folder.mkdir(exist_ok=True)
        for entry, (st, t0, duration) in zip(report['steps'], plans):
            path = folder / f"step-{st['index'] + 1:02d}.mp4"
            frames = encode_vertical(video, [(st, t0, duration)], path, total, meta)
            entry['vertical'] = f'vertical/{path.name}'
            entry['vertical_bytes'] = path.stat().st_size
            entry['vertical_frames'] = frames
        if steps:
            path = folder / 'full.mp4'
            frames = encode_vertical(video, plans, path, total, meta)
            report['merged'].update(vertical=f'vertical/{path.name}', vertical_bytes=path.stat().st_size,
                                    vertical_frames=frames)

    if only in ('all', 'square'):
        folder = share / 'square'
        folder.mkdir(exist_ok=True)
        for entry, (st, t0, duration) in zip(report['steps'], plans):
            path = folder / f"step-{st['index'] + 1:02d}.mp4"
            frames = encode_square(video, [(st, t0, duration)], path, total, meta)
            entry['square'] = f'square/{path.name}'
            entry['square_bytes'] = path.stat().st_size
            entry['square_frames'] = frames
        if steps:
            path = folder / 'full.mp4'
            frames = encode_square(video, plans, path, total, meta)
            report['merged'].update(square=f'square/{path.name}', square_bytes=path.stat().st_size,
                                    square_frames=frames)

    (share / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
    (share / '使用说明.txt').write_text(USAGE, encoding='utf-8-sig')
    return report


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument('course', help='course json inside the build run directory, e.g. cup.json')
    cli.add_argument('--only', choices=['gif', 'vertical', 'square'], default='all')
    args = cli.parse_args(argv)
    report = build_share(args.course, args.only)
    for e in report['steps']:
        bits = []
        if 'gif' in e:
            bits.append(f"gif {e['gif_bytes'] / 1024:.0f} KB")
            bits.append(f"webp {e['webp_bytes'] / 1024:.0f} KB")
        if 'vertical' in e:
            bits.append(f"vertical {e['vertical_bytes'] / 1024:.0f} KB / {e['vertical_frames']}f")
        if 'square' in e:
            bits.append(f"square {e['square_bytes'] / 1024:.0f} KB / {e['square_frames']}f")
        print(f"share step {e['index'] + 1:02d}: " + ', '.join(bits), flush=True)
    m = report['merged']
    if m:
        bits = []
        if 'gif_bytes' in m:
            bits.append(f"full gif {m['gif_bytes'] / 1048576:.1f} MB")
            bits.append(f"full webp {m['webp_bytes'] / 1024:.0f} KB")
        if 'vertical_bytes' in m:
            bits.append(f"full vertical {m['vertical_bytes'] / 1048576:.1f} MB / {m['vertical_frames']}f")
        if 'square_bytes' in m:
            bits.append(f"full square {m['square_bytes'] / 1048576:.1f} MB / {m['square_frames']}f")
        print(f"share merged ({m.get('duration', 0):.1f}s): " + ', '.join(bits), flush=True)


if __name__ == '__main__':
    main()