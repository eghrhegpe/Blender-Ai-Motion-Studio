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
import argparse, json, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw
import detail_inset
import theme
import render_plan
from layout_preflight import preflight as layout_preflight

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


def _abort(procs):
    """Best-effort cleanup when a decode/compose error interrupts an encoder."""
    for proc in procs:
        if proc is None or proc.poll() is not None:
            continue
        try:
            if proc.stdin:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


def _start_gif_pair(gif_path, webp_path, width, height):
    raw = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{height}',
           '-r', str(GIF_FPS), '-i', '-']
    gif = _encoder(raw + ['-filter_complex',
                          'split[a][b];[a]palettegen=stats_mode=diff[p];'
                          '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle',
                          '-loop', '0', str(gif_path)])
    webp = _encoder(raw + ['-c:v', 'libwebp_anim', '-lossless', '0', '-q:v', str(WEBP_QUALITY), '-loop', '0', str(webp_path)])
    return gif, webp


def _start_mp4(path, video, span0, span, fps, width, height):
    return _encoder([
        'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{height}',
        '-r', str(fps), '-i', '-', '-ss', f'{span0:.6f}', '-t', f'{span:.6f}', '-i', str(video),
        '-map', '0:v:0', '-map', '1:a:0?', '-t', f'{span:.6f}',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(path)])


def encode_gif(video, plan, width, geo, total, meta, gif_path, webp_path):
    """Encode one animated GIF + WebP from `plan`, a list of (step, t0, duration) segments.

    A single step gives the per-step strip; the whole course in order gives the merged full-lesson GIF.
    """
    gif, webp = _start_gif_pair(gif_path, webp_path, width, geo['height'])
    frames = 0
    try:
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
    except BaseException:
        _abort((gif, webp))
        raise
    return frames


def encode_gif_with_merged(video, plans, width, geo, total, meta, step_paths, merged_paths):
    """Decode/compose every frame once while feeding both the per-step and merged GIF/WebP encoders.

    Returns (per_step_frame_counts, merged_frame_count). Encoding work is unchanged (two output
    streams per frame), but source decode and layout composition happen once instead of twice.
    """
    full_gif, full_webp = _start_gif_pair(merged_paths[0], merged_paths[1], width, geo['height'])
    full_frames = 0
    per_step = []
    try:
        for (step, t0, duration), (gif_path, webp_path) in zip(plans, step_paths):
            gif, webp = _start_gif_pair(gif_path, webp_path, width, geo['height'])
            count = 0
            try:
                for j, data in enumerate(_stage_frames(video, t0, duration, GIF_FPS, width, geo['stage_h'])):
                    local = min(step['length'] - 1, round(j * meta['fps'] / GIF_FPS))
                    stage = Image.frombytes('RGB', (width, geo['stage_h']), data)
                    buf = compact_frame(stage, step, local, total, meta, geo).tobytes()
                    gif.stdin.write(buf)
                    webp.stdin.write(buf)
                    full_gif.stdin.write(buf)
                    full_webp.stdin.write(buf)
                    count += 1
                    full_frames += 1
                _finish(gif)
                _finish(webp)
            except BaseException:
                _abort((gif, webp))
                raise
            per_step.append(count)
        _finish(full_gif)
        _finish(full_webp)
    except BaseException:
        _abort((full_gif, full_webp))
        raise
    return per_step, full_frames


def _encode_mp4_groups(video, groups, total, meta, group_paths, merged_path, merged_plan,
                       width, height, stage_h, crop, frame_fn, inset_plans=None,
                       on_frame=None, stats=None):
    """Decode/scale/crop each group once, feed its own encoder and optionally a merged encoder.

    `groups` is a list of segment lists; each group produces one output file (`group_paths[g]`).
    `merged_path` receives every frame of every group in order, with audio sliced from
    `merged_plan`. Returns (per_group_frame_counts, merged_frame_count).

    Optional `inset_plans` maps 1-based step numbers to already-validated add_inset plans for
    square output.  Only those steps open a tiny source-crop decoder stream; all other steps
    follow the exact default path.  `on_frame(step_no, local, master_crop, stage, plain_frame,
    frame)` is an optional verification hook, and `stats` optionally receives per-frame timings.
    """
    fps = meta['fps']
    inset_style = None
    if inset_plans:
        if (width, height, stage_h) != (detail_inset.SQUARE_WIDTH, detail_inset.SQUARE_HEIGHT,
                                        detail_inset.STAGE_HEIGHT) or crop != render_plan.SHARE_SQUARE_CROP:
            raise detail_inset.DetailInsetError("inset plans are only supported for square share output")
        inset_plans = {int(k): v for k, v in inset_plans.items()}
        inset_style = {'font': font, 'ink': INK, 'paper': PAPER, 'aqua': AQUA}
        if stats is not None:
            stats.update(overlay_ms=[], master_read_ms=[], triggered_steps=sorted(inset_plans),
                         target_frames=0)
    full = None
    if merged_path is not None and merged_plan:
        full = _start_mp4(merged_path, video, merged_plan[0][1],
                          sum(duration for _, _, duration in merged_plan), fps, width, height)
    merged_frames = 0
    group_counts = []
    try:
        for group, path in zip(groups, group_paths):
            span0 = group[0][1]
            span = sum(duration for _, _, duration in group)
            encoder = _start_mp4(path, video, span0, span, fps, width, height)
            decoder = None
            count = 0
            try:
                for step, t0, duration in group:
                    step_no = int(step['index']) + 1
                    inset = inset_plans.get(step_no) if inset_plans else None
                    decoder = None
                    master_size = 0
                    source_side = 0
                    decoded = 0
                    if inset is not None:
                        source_x, source_y, source_side = detail_inset.crop_window(inset['crop_master'])
                        master_size = source_side * source_side * 3
                        decoder = subprocess.Popen([
                            'ffmpeg', '-v', 'error', '-ss', f'{t0:.6f}', '-t', f'{duration:.6f}',
                            '-i', str(video), '-vf',
                            f'format=rgb24,crop={source_side}:{source_side}:{source_x}:{source_y}',
                            '-an', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    for j, data in enumerate(_stage_frames(video, t0, duration, fps, width, stage_h, crop=crop)):
                        local = min(step['length'] - 1, j)
                        stage = Image.frombytes('RGB', (width, stage_h), data)
                        plain_frame = frame_fn(stage, step, local, total, meta)
                        frame = plain_frame
                        master_crop = None
                        if inset is not None:
                            t_read = time.perf_counter()
                            master_data = decoder.stdout.read(master_size)
                            if len(master_data) < master_size:
                                raise RuntimeError(
                                    'source crop decoder produced too few frames for step %d' % step_no)
                            if stats is not None:
                                stats['master_read_ms'].append((time.perf_counter() - t_read) * 1000.0)
                            t_overlay = time.perf_counter()
                            master_crop = Image.frombytes('RGB', (source_side, source_side), master_data)
                            frame = detail_inset.apply_inset(
                                plain_frame, master_crop, [0.0, 0.0, float(source_side)],
                                inset['placement'], inset['display_magnification'], inset_style)
                            if stats is not None:
                                stats['overlay_ms'].append((time.perf_counter() - t_overlay) * 1000.0)
                            decoded += 1
                        if on_frame is not None and inset is not None:
                            on_frame(step_no, local, master_crop, stage, plain_frame, frame)
                        buf = frame.tobytes()
                        encoder.stdin.write(buf)
                        if full is not None:
                            full.stdin.write(buf)
                            merged_frames += 1
                        count += 1
                    if inset is not None:
                        extra = decoder.stdout.read(1)
                        decoder.stdout.close()
                        rc = decoder.wait()
                        decoder = None
                        if rc != 0 or extra:
                            raise RuntimeError(
                                'source crop decoder frame count mismatch for step %d' % step_no)
                        if decoded != int(step['length']):
                            raise RuntimeError(
                                'expected %d inset frames for step %d, got %d'
                                % (int(step['length']), step_no, decoded))
                        if stats is not None:
                            stats['target_frames'] += decoded
                _finish(encoder)
            except BaseException:
                _abort((encoder, decoder))
                raise
            group_counts.append(count)
        if full is not None:
            _finish(full)
    except BaseException:
        _abort((full,))
        raise
    return group_counts, merged_frames


_VERT_STAGE_H = round(810 * VERT_W / 960)


def encode_vertical(video, plan, path, total, meta):
    """Encode a 1080x1920 H.264+AAC clip from `plan` (one step or the whole course)."""
    counts, _ = _encode_mp4_groups(video, [plan], total, meta, [path], None, None,
                                   VERT_W, VERT_H, _VERT_STAGE_H, (0, 0, 960, 810), vertical_frame)
    return sum(counts)


def encode_vertical_with_merged(video, plans, total, meta, step_paths, merged_path):
    """Per-step vertical clips + merged full lesson from one decode/compose pass."""
    return _encode_mp4_groups(video, [[seg] for seg in plans], total, meta, step_paths,
                              merged_path, plans, VERT_W, VERT_H, _VERT_STAGE_H,
                              (0, 0, 960, 810), vertical_frame)


def encode_square(video, plan, path, total, meta):
    """Encode a 1080x1080 H.264+AAC clip from `plan` (same segment contract as vertical)."""
    counts, _ = _encode_mp4_groups(video, [plan], total, meta, [path], None, None,
                                   width=SQUARE_W, height=SQUARE_H, stage_h=SQUARE_STAGE_H,
                                   crop=render_plan.SHARE_SQUARE_CROP, frame_fn=square_frame)
    return sum(counts)


def encode_square_with_merged(video, plans, total, meta, step_paths, merged_path):
    """Per-step square clips + merged full lesson from one decode/compose pass."""
    return _encode_mp4_groups(video, [[seg] for seg in plans], total, meta, step_paths,
                              merged_path, plans, width=SQUARE_W, height=SQUARE_H,
                              stage_h=SQUARE_STAGE_H, crop=render_plan.SHARE_SQUARE_CROP,
                              frame_fn=square_frame)


def encode_square_with_merged_inset(video, plans, total, meta, step_paths, merged_path,
                                    inset_plans, on_frame=None):
    """Opt-in full-course square batch with validated per-step add_inset plans.

    Validates every inset plan before spawning any encoder, then delegates to the same
    single-decode square batch path as ``encode_square_with_merged``; only triggered steps open
    an extra tiny master-crop decoder stream.  Default build_share does not call this.  Returns
    ``(per_step_frame_counts, merged_frame_count, stats)``.
    """
    if not isinstance(inset_plans, (list, tuple)) or not inset_plans:
        raise detail_inset.DetailInsetError(
            "inset_plans must be a non-empty list of add_inset square plans")
    encoded_steps = {int(seg[0]['index']) + 1: seg for seg in plans}
    validated = {}
    for raw in inset_plans:
        plan = detail_inset.validate_add_inset_plan(meta, raw, total, _measure, _pixel_size)
        step_no = plan['step']
        if step_no not in encoded_steps:
            raise detail_inset.DetailInsetError(
                "inset plan step %d is not present in the encoded plans" % step_no)
        if int(encoded_steps[step_no][0]['index']) + 1 != step_no:
            raise detail_inset.DetailInsetError(
                "inset plan step %d disagrees with its encoded segment" % step_no)
        if step_no in validated:
            raise detail_inset.DetailInsetError("duplicate inset plan for step %d" % step_no)
        validated[step_no] = plan
    stats = {}
    counts, merged = _encode_mp4_groups(
        video, [[seg] for seg in plans], total, meta, step_paths,
        merged_path, plans, width=SQUARE_W, height=SQUARE_H,
        stage_h=SQUARE_STAGE_H, crop=render_plan.SHARE_SQUARE_CROP,
        frame_fn=square_frame, inset_plans=validated, on_frame=on_frame, stats=stats)
    return counts, merged, stats


def encode_square_inset_preview(video, plan, path, total, meta, inset_plan, on_frame=None):
    """Opt-in one-step square preview with a validated ``add_inset`` plan.

    Uses the production ffmpeg stage stream (same crop/scale as ``encode_square``) and reads
    raw 960x810 master frames for that one step to feed the inset master crop.  Applies
    ``detail_inset.apply_inset`` after drawing the normal production square frame, reuses the
    production MP4 encoder/audio slice, and fails closed on
    ``detail_inset.validate_add_inset_plan`` before spawning ffmpeg.  Returns counters and
    per-frame timing samples.  ``on_frame(local, master, stage, plain_frame, frame)`` is an
    optional verification hook (its time is not included in the returned timings).  The
    default build_share path is unchanged and replacement plans are refused.
    """
    step, t0, duration = plan
    validated = detail_inset.validate_add_inset_plan(meta, inset_plan, total, _measure, _pixel_size)
    if int(step['index']) + 1 != validated['step']:
        raise detail_inset.DetailInsetError(
            'inset plan step %s does not match the encoded step %s'
            % (validated['step'], int(step['index']) + 1))
    target_frames = int(step['length'])
    fps = meta['fps']
    style = {'font': font, 'ink': INK, 'paper': PAPER, 'aqua': AQUA}
    crop = validated['crop_master']
    placement = validated['placement']
    display_magnification = validated['display_magnification']
    encoder = _start_mp4(path, video, t0, duration, fps, SQUARE_W, SQUARE_H)
    master_size = detail_inset.MASTER_W * detail_inset.MASTER_H * 3
    decoder_cmd = [
        'ffmpeg', '-v', 'error', '-ss', f'{t0:.6f}', '-t', f'{duration:.6f}', '-i', str(video),
        '-vf', f'crop={detail_inset.MASTER_W}:{detail_inset.MASTER_H}:0:0', '-an',
        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    decoder = subprocess.Popen(decoder_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    stage_iter = _stage_frames(video, t0, duration, fps, SQUARE_W, SQUARE_STAGE_H,
                               crop=render_plan.SHARE_SQUARE_CROP)
    count = 0
    decode_wait_s = 0.0
    compose_ms, overlay_ms = [], []
    callback_s = 0.0
    try:
        while True:
            t_wait = time.perf_counter()
            stage_data = next(stage_iter, None)
            master_data = decoder.stdout.read(master_size) if stage_data is not None else b''
            decode_wait_s += time.perf_counter() - t_wait
            if stage_data is None and not master_data:
                break
            if stage_data is None or len(master_data) < master_size:
                raise RuntimeError('stage/master frame streams disagree for %s' % video)
            stage = Image.frombytes('RGB', (SQUARE_W, SQUARE_STAGE_H), stage_data)
            master = Image.frombytes('RGB', (detail_inset.MASTER_W, detail_inset.MASTER_H), master_data)
            local = min(target_frames - 1, count)
            t_start = time.perf_counter()
            plain_frame = square_frame(stage, step, local, total, meta)
            compose_ms.append((time.perf_counter() - t_start) * 1000.0)
            t_start = time.perf_counter()
            frame = detail_inset.apply_inset(plain_frame, master, crop, placement,
                                             display_magnification, style)
            overlay_ms.append((time.perf_counter() - t_start) * 1000.0)
            if on_frame is not None:
                t_cb = time.perf_counter()
                on_frame(local, master, stage, plain_frame, frame)
                callback_s += time.perf_counter() - t_cb
            encoder.stdin.write(frame.tobytes())
            count += 1
        if decoder.wait() != 0:
            raise RuntimeError(f'ffmpeg raw master decode failed for {video}')
        if count != target_frames:
            raise RuntimeError(f'expected {target_frames} master frames for step preview, got {count}')
        _finish(encoder)
    except BaseException:
        _abort((encoder, decoder))
        try:
            stage_iter.close()
        except Exception:
            pass
        raise
    finally:
        try:
            decoder.stdout.close()
        except OSError:
            pass
    return {
        'frames': count,
        'decode_wait_s': decode_wait_s,
        'compose_ms': compose_ms,
        'overlay_ms': overlay_ms,
        'callback_s': callback_s,
        'plan': validated,
    }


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
    # Catch every layout overflow/collision before starting any ffmpeg encoder.
    layout_preflight(meta, only, theme_doc=THEME, measure=_measure, pixel_size=_pixel_size)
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
        paths = [(share / f"step-{st['index'] + 1:02d}.gif", share / f"step-{st['index'] + 1:02d}.webp")
                 for st in steps]
        gif_path, webp_path = share / 'full.gif', share / 'full.webp'
        counts, merged_frames = encode_gif_with_merged(
            video, plans, GIF_WIDTH, geo, total, meta, paths, (gif_path, webp_path)) if steps else ([], 0)
        for (st, t0, duration), (step_gif, step_webp), frames in zip(plans, paths, counts):
            report['steps'].append(dict(index=st['index'], title=st['title'],
                                        gif=step_gif.name, webp=step_webp.name,
                                        gif_bytes=step_gif.stat().st_size, webp_bytes=step_webp.stat().st_size,
                                        frames=frames, duration=round(duration, 3)))
        if steps:
            report['merged'].update(gif=gif_path.name, gif_bytes=gif_path.stat().st_size,
                                    webp=webp_path.name, webp_bytes=webp_path.stat().st_size,
                                    frames=merged_frames, duration=round(whole, 3))
    else:
        for st in steps:
            report['steps'].append(dict(index=st['index'], title=st['title']))

    if only in ('all', 'vertical'):
        folder = share / 'vertical'
        folder.mkdir(exist_ok=True)
        paths = [folder / f"step-{st['index'] + 1:02d}.mp4" for st in steps]
        full_path = folder / 'full.mp4'
        counts, merged_frames = encode_vertical_with_merged(
            video, plans, total, meta, paths, full_path) if steps else ([], 0)
        for entry, path, frames in zip(report['steps'], paths, counts):
            entry['vertical'] = f'vertical/{path.name}'
            entry['vertical_bytes'] = path.stat().st_size
            entry['vertical_frames'] = frames
        if steps:
            report['merged'].update(vertical=f'vertical/{full_path.name}', vertical_bytes=full_path.stat().st_size,
                                    vertical_frames=merged_frames)

    if only in ('all', 'square'):
        folder = share / 'square'
        folder.mkdir(exist_ok=True)
        paths = [folder / f"step-{st['index'] + 1:02d}.mp4" for st in steps]
        full_path = folder / 'full.mp4'
        counts, merged_frames = encode_square_with_merged(
            video, plans, total, meta, paths, full_path) if steps else ([], 0)
        for entry, path, frames in zip(report['steps'], paths, counts):
            entry['square'] = f'square/{path.name}'
            entry['square_bytes'] = path.stat().st_size
            entry['square_frames'] = frames
        if steps:
            report['merged'].update(square=f'square/{full_path.name}', square_bytes=full_path.stat().st_size,
                                    square_frames=merged_frames)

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