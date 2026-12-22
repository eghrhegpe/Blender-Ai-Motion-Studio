"""Sixth-round continuous clip A/B validation for Semantic Detail Inset (read-only).

Builds three short square 1080x1080 clips from existing ``lesson.mp4`` frames, one per
representative teaching case already inside the round-5 11-step trigger set:

* goblet    step 12 (新增细节): A original video            vs B add_inset
* tshirt-d  step 29 (替换标注): A original built-in circle  vs B replacement_1ring
* skirt     step 73 (连续拓扑): A tight high-magnification   vs B 1-ring context

Each clip contains ``PAD_FRAMES`` frames before the target step, the complete target step,
and ``PAD_FRAMES`` frames after it.  A/B are identical outside the target step.  The tool
also writes a side-by-side combined MP4 with persistent A/B labels and a phase badge so
the continuous playback can be reviewed without splitting the two halves.

This is a minimal post-process prototype: it reuses the already-rendered master frames and
the production share-frame compositor, with **zero extra GPU scene renders**.  Display
magnification is therefore an upscale of existing master pixels; the report records the
panel-to-source-pixel upscale factor so display size is never confused with native render
detail.  It does not touch the production renderer, the trigger set, or the share encoder.
"""

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import semantic_inset_counterfactual as cf  # noqa: E402
import semantic_inset_shadow as si  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402

FPS = 30
CLIP_W, CLIP_H = 1080, 1080
COMBINED_GAP = 16
COMBINED_HEADER_H = 56
PAD_FRAMES = 24                 # 0.8 s before / after the target step
TARGET_COST_RATIO = 0.05        # first-round experiment target, not a hard gate

CASES = (
    {
        "id": "goblet-extrude", "category": "新增细节", "course": "goblet", "step": 12,
        "a": "original", "b": "add_inset", "expected_action": "add_inset",
        "a_label": "A · 原视频（无局部细节）",
        "b_label": "B · 新增 Inset（1-ring 上下文）",
    },
    {
        "id": "tshirt-collar", "category": "替换标注", "course": "tshirt-d", "step": 29,
        "a": "original_builtin", "b": "replacement_1ring", "expected_action": "replace_builtin_detail",
        "a_label": "A · 原圆形标注（×2.88）",
        "b_label": "B · 1-ring 替换标注（同位置 264px）",
    },
    {
        "id": "skirt-hem", "category": "连续拓扑", "course": "skirt", "step": 73,
        "a": "high_mag", "b": "ring_context", "expected_action": "replace_builtin_detail",
        "a_label": "A · 紧裁高倍率（48px 源窗）",
        "b_label": "B · 1-ring 上下文（同面板同位置）",
    },
)

CLEAN_PLATE_VARIANTS = ("replacement_1ring", "ring_context", "high_mag")

PHASE_LABELS = {
    "pre": "操作前 · 上一步过渡",
    "active": "操作中 · 目标步骤",
    "post": "操作后 · 下一步过渡",
}

TEACHING_QUESTIONS = [
    "学习者能否辨认实际需要选中的点、边或面？",
    "能否理解选中元素与周围拓扑的关系？",
    "能否看懂操作前后的几何变化？",
    "细节面板是否造成视线频繁跳转，反而增加理解成本？",
]

# Recorded reference wall clocks from docs/PERFORMANCE-LOG.md.  These are order-of-magnitude
# comparison anchors, not same-machine gates; the target ratio is reported as an experiment
# target and never fails the command.
REFERENCE_WALL_S = {
    "goblet": {"seconds": 66.244, "basis": "R22 同源冻结花器课画面生产墙钟（不同环境，仅量级参考）"},
    "tshirt-d": {"seconds": 70.22, "basis": "已记录 tshirt-d 方形分享全量完成墙钟（仅量级参考，非整课构建）"},
    "skirt": {"seconds": 283.54, "basis": "skirt 完整构建主视频渲染阶段墙钟（仅量级参考）"},
}


# --------------------------------------------------------------------------- timeline / clip spec

def timeline_spec(meta, step_number, pad_frames=PAD_FRAMES):
    """Frame-by-frame (step, local, phase) plan for pre + full target + post clip."""
    steps = meta["steps"]
    idx = int(step_number) - 1
    if not (0 < idx < len(steps) - 1):
        raise ValueError("clip A/B needs a target step with both neighbours: %s" % step_number)
    target = steps[idx]
    start = int(target["start"]) - int(pad_frames)
    end = int(target["start"]) + int(target["length"]) + int(pad_frames)
    if start < 0:
        raise ValueError("clip starts before frame 0")
    rows = []
    for global_frame in range(start, end):
        if global_frame < target["start"]:
            step_index, phase = idx - 1, "pre"
            step = steps[step_index]
            local = global_frame - int(step["start"])
        elif global_frame < target["start"] + target["length"]:
            step_index, phase = idx, "active"
            step = target
            local = global_frame - int(step["start"])
        else:
            step_index, phase = idx + 1, "post"
            step = steps[step_index]
            local = global_frame - int(step["start"])
        if not (0 <= local < step["length"]):
            raise ValueError("frame %s falls outside neighbour step %s" % (global_frame, step_index + 1))
        rows.append({
            "global": global_frame, "step_index": step_index, "local": int(local),
            "phase": phase, "step": step,
        })
    return rows


def step_snapshot_indices(ir, start, length):
    """Distinct geometry snapshot indices sampled inside a step (static-step guard)."""
    return sorted({int(row[2]) for row in ir["track"]
                   if int(start) <= int(row[0]) < int(start) + int(length)})


def _phase_counts(spec):
    out = {"pre": 0, "active": 0, "post": 0}
    for row in spec:
        out[row["phase"]] += 1
    return out


# --------------------------------------------------------------------------- frame decode / encode

def decode_master_frames(video, start_frame, count, fps=FPS):
    """Yield (Image 960x810, decode_wait_s) for an exact frame range of lesson.mp4."""
    cmd = [
        "ffmpeg", "-v", "error", "-ss", "%.6f" % (start_frame / float(fps)), "-i", str(video),
        "-frames:v", str(int(count)), "-vf", "crop=960:810:0:0", "-an",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size = 960 * 810 * 3
    produced = 0
    try:
        for _ in range(int(count)):
            t0 = time.perf_counter()
            raw = proc.stdout.read(size)
            decode_s = time.perf_counter() - t0
            if len(raw) != size:
                break
            produced += 1
            yield Image.frombytes("RGB", (960, 810), raw), decode_s
        if produced == int(count):
            extra = proc.stdout.read(1)
            if extra:
                raise RuntimeError("decoder produced more frames than requested for %s" % video)
        stderr = proc.stderr.read().decode("utf8", "replace")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError("ffmpeg decode failed for %s: %s" % (video, stderr))
        if produced != int(count):
            raise RuntimeError("expected %d frames from %s, got %d" % (count, video, produced))
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        try:
            proc.stderr.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


class _VideoEncoder:
    def __init__(self, path, audio_video, start_s, duration_s, width, height, fps=FPS):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (width, height),
            "-r", str(int(fps)), "-i", "-",
            "-ss", "%.6f" % start_s, "-t", "%.6f" % duration_s, "-i", str(audio_video),
            "-map", "0:v:0", "-map", "1:a:0?", "-t", "%.6f" % duration_s,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-map_metadata", "-1",
            str(self.path),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        self.write_s = 0.0

    def write(self, frame):
        t0 = time.perf_counter()
        self.proc.stdin.write(frame.tobytes())
        self.write_s += time.perf_counter() - t0

    def close(self):
        self.proc.stdin.close()
        stderr = self.proc.stderr.read().decode("utf8", "replace")
        rc = self.proc.wait()
        if rc != 0:
            raise RuntimeError("ffmpeg encode failed for %s: %s" % (self.path, stderr))

    def abort(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except Exception:
                pass
            self.proc.kill()
            self.proc.wait(timeout=5)


def probe_video(path, expected_frames=None):
    cmd = [
        "ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_frames,duration",
        "-of", "json", str(path),
    ]
    info = json.loads(subprocess.check_output(cmd).decode("utf8"))
    stream = (info.get("streams") or [{}])[0]
    fps_text = stream.get("r_frame_rate", "0/1")
    num, _, den = fps_text.partition("/")
    fps = (float(num) / float(den or 1)) if den else float(num)
    out = {
        "width": int(stream.get("width", 0)),
        "height": int(stream.get("height", 0)),
        "codec": stream.get("codec_name"),
        "pix_fmt": stream.get("pix_fmt"),
        "fps": round(fps, 3),
        "frames": int(stream.get("nb_read_frames", 0) or 0),
        "duration": round(float(stream.get("duration", 0) or 0), 3),
    }
    audio = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", str(path),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out["audio_codec"] = audio.stdout.strip() or None
    if expected_frames is not None and out["frames"] != int(expected_frames):
        raise RuntimeError("%s has %d frames, expected %d" % (path, out["frames"], expected_frames))
    return out


# --------------------------------------------------------------------------- analysis helpers

def orange_highlight_bbox(master_img, exclude_rects=()):
    """Bounding box of saturated orange operation highlights in a 960x810 master frame."""
    arr = np.asarray(master_img, dtype=np.int16)
    red, green, blue = arr[..., 0], arr[..., 1], arr[..., 2]
    mask = (red > 210) & (green > 115) & (green < 205) & (blue < 115) & ((red - green) > 45)
    h, w = mask.shape
    for x, y, rw, rh in exclude_rects:
        x0 = max(0, int(math.floor(x)))
        y0 = max(0, int(math.floor(y)))
        x1 = min(w, int(math.ceil(x + rw)))
        y1 = min(h, int(math.ceil(y + rh)))
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = False
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]


def _bbox_inside(bbox, crop, pad=1.0):
    if bbox is None:
        return False
    x0, y0, side = crop
    return (bbox[0] >= x0 - pad and bbox[1] >= y0 - pad
            and bbox[2] <= x0 + side + pad and bbox[3] <= y0 + side + pad)


def _fit_font(draw, text, max_width, size, bold=True, min_size=11):
    while size > min_size and draw.textlength(text, font=share.font(size, bold)) > max_width:
        size -= 1
    return share.font(size, bold)


def combined_frame(frame_a, frame_b, label_a, label_b, phase):
    """One 2176x1136 side-by-side frame with persistent headers and a phase badge."""
    width = CLIP_W * 2 + COMBINED_GAP
    height = CLIP_H + COMBINED_HEADER_H
    canvas = Image.new("RGB", (width, height), share.INK)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, COMBINED_HEADER_H - 2, width, COMBINED_HEADER_H), fill=share.RULE)
    left_font = _fit_font(draw, label_a, CLIP_W - 360, 24, True)
    right_font = _fit_font(draw, label_b, CLIP_W - 40, 24, True)
    draw.text((18, COMBINED_HEADER_H / 2), label_a, font=left_font, fill=share.AQUA, anchor="lm")
    draw.text((CLIP_W + COMBINED_GAP + 18, COMBINED_HEADER_H / 2), label_b,
              font=right_font, fill=share.AQUA, anchor="lm")
    phase_text = PHASE_LABELS.get(phase, phase)
    phase_font = share.font(17, True)
    tw = draw.textlength(phase_text, font=phase_font)
    cx = CLIP_W - 18
    fill = share.AMBER if phase == "active" else share.PANEL
    fg = share.INK if phase == "active" else share.DIM
    draw.rounded_rectangle((cx - tw - 20, 11, cx, COMBINED_HEADER_H - 11),
                           radius=10, fill=fill)
    draw.text((cx - 10, COMBINED_HEADER_H / 2), phase_text, font=phase_font, fill=fg, anchor="rm")
    canvas.paste(frame_a, (0, COMBINED_HEADER_H))
    canvas.paste(frame_b, (CLIP_W + COMBINED_GAP, COMBINED_HEADER_H))
    return canvas


def detail_resolution_metrics(metrics):
    """Separate display magnification from native-master upscaling."""
    panel = metrics.get("panel_px_square")
    crop = metrics.get("crop_side_master")
    panel = float(panel) if panel else None
    crop = float(crop) if crop else None
    upscale = round(panel / crop, 3) if panel and crop else None
    return {
        "window_kind": metrics.get("window_kind"),
        "source_crop_master_px": crop,
        "panel_px_square": panel,
        "display_magnification_square": metrics.get("display_magnification_square"),
        "panel_to_master_crop_upscale": upscale,
        "native_detail_limited_to_master_pixels": bool(crop is not None),
    }


def _median(values):
    return float(np.median(values)) if values else None


def _timing_summary(samples_ms):
    if not samples_ms:
        return None
    arr = np.asarray(samples_ms, float)
    return {
        "samples": int(len(arr)),
        "median_ms": round(float(np.median(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "total_ms": round(float(arr.sum()), 2),
    }


# --------------------------------------------------------------------------- frame composition

def _square_frame(geo, master, step_meta, local):
    stage = si._stage_from_master(master, "square")
    return si.compose_share_frame("square", stage, step_meta, local, geo["total"], geo["meta"])


def render_variant_frame(geo, rec, variant, master, clean_master, step_meta, local,
                         active, crop_master, high_crop):
    """Return (square frame, timing dict in milliseconds, old-builtin-removed flag)."""
    surf = rec["surfaces"]["square"]
    if not active or variant in ("original", "original_builtin"):
        t0 = time.perf_counter()
        frame = _square_frame(geo, master, step_meta, local)
        return frame, {"base_ms": (time.perf_counter() - t0) * 1000.0}, False
    if variant == "add_inset":
        t0 = time.perf_counter()
        base = _square_frame(geo, master, step_meta, local)
        t_base = (time.perf_counter() - t0) * 1000.0
        t0 = time.perf_counter()
        frame = si.apply_inset(base, master, surf, {"crop_master": crop_master})
        t_overlay = (time.perf_counter() - t0) * 1000.0
        return frame, {"base_ms": t_base, "overlay_ms": t_overlay}, False
    if variant in ("replacement_1ring", "ring_context", "high_mag"):
        if clean_master is None:
            raise RuntimeError("variant %s needs an offline clean plate" % variant)
        t0 = time.perf_counter()
        base = _square_frame(geo, clean_master, step_meta, local)
        t_clean = (time.perf_counter() - t0) * 1000.0
        target_surface = surf
        use_crop = crop_master
        if variant == "high_mag":
            target_surface = dict(surf)
            kx, _ky = cf._square_scale(surf["stage_canvas"])
            target_surface["display_magnification"] = round(
                float(surf["placement"]["size"]) / (float(high_crop[2]) * kx), 3)
            use_crop = list(high_crop)
        t0 = time.perf_counter()
        frame = si.apply_inset(base, clean_master, target_surface, {"crop_master": use_crop})
        t_overlay = (time.perf_counter() - t0) * 1000.0
        return frame, {"clean_base_ms": t_clean, "overlay_ms": t_overlay}, True
    raise ValueError("unknown clip variant: %r" % variant)


# --------------------------------------------------------------------------- runner

def _prepare_case(course_dir, case, report):
    record = next(r for r in report["steps_detail"] if r["step"] == int(case["step"]))
    cf._trigger_guard(None, record, {
        "course": case["course"], "step": case["step"], "expected_action": case["expected_action"],
    })
    geo = cf._course_geometry(course_dir, case["step"])
    course_dir, ir, meta, _meshes, _snaps, _topology = si._load_course(course_dir)
    snap_indices = step_snapshot_indices(ir, geo["step"]["start"], geo["step"]["length"])
    needs_clean = case["a"] in CLEAN_PLATE_VARIANTS or case["b"] in CLEAN_PLATE_VARIANTS
    if needs_clean and len(snap_indices) > 1:
        raise RuntimeError(
            "%s step %s changes geometry across %d snapshots; offline clean-plate clip is unsafe"
            % (case["course"], case["step"], len(snap_indices)))
    get_frame = cf._master_frame_cache()
    clean_master = cf._clean_master_without_builtin(geo, get_frame) if needs_clean else None
    crop_master = list(record["crop_master"])
    high_crop = cf._high_mag_crop(geo["sel_bbox"], geo["reg_bbox"])
    variant_a = cf._apply_variant(geo, record, case["a"], get_frame)[1]
    variant_b = cf._apply_variant(geo, record, case["b"], get_frame)[1]
    return {
        "geo": geo, "record": record, "snap_indices": snap_indices,
        "clean_master": clean_master, "crop_master": crop_master, "high_crop": high_crop,
        "variant_metrics": {case["a"]: variant_a, case["b"]: variant_b},
    }


def _render_case(case, prepared, course_dir, out_dir, individuals_dir=None, pad_frames=PAD_FRAMES):
    geo = prepared["geo"]
    record = prepared["record"]
    meta = geo["meta"]
    spec = timeline_spec(meta, case["step"], pad_frames=pad_frames)
    counts = _phase_counts(spec)
    start_frame = spec[0]["global"]
    frame_count = len(spec)
    duration_s = frame_count / float(FPS)
    start_s = start_frame / float(FPS)
    video = Path(course_dir) / "lesson.mp4"
    if not video.exists():
        raise FileNotFoundError(video)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ab_path = out_dir / ("clip-ab-r6-%s-square-ab.mp4" % case["id"])
    a_path = b_path = None
    if individuals_dir is not None:
        idir = Path(individuals_dir)
        idir.mkdir(parents=True, exist_ok=True)
        a_path = idir / ("clip-ab-r6-%s-square-A.mp4" % case["id"])
        b_path = idir / ("clip-ab-r6-%s-square-B.mp4" % case["id"])

    combined_w = CLIP_W * 2 + COMBINED_GAP
    combined_h = CLIP_H + COMBINED_HEADER_H
    encoders = [_VideoEncoder(ab_path, video, start_s, duration_s, combined_w, combined_h)]
    if individuals_dir is not None:
        encoders.append(_VideoEncoder(a_path, video, start_s, duration_s, CLIP_W, CLIP_H))
        encoders.append(_VideoEncoder(b_path, video, start_s, duration_s, CLIP_W, CLIP_H))

    timings = {"a": {"base_ms": [], "clean_base_ms": [], "overlay_ms": []},
               "b": {"base_ms": [], "clean_base_ms": [], "overlay_ms": []}}
    shared_base_ms = []
    decode_s = 0.0
    combined_ms_total = 0.0
    write_s_total = 0.0
    pixels = {"pre_identical": 0, "pre_total": 0, "post_identical": 0, "post_total": 0,
              "active_diff": 0, "active_total": 0}
    track = {"frames": 0, "inside_frames": 0, "missing_highlight_frames": 0,
             "bbox_min": None, "bbox_max": None}
    exclusions = tuple(si.CHROME_ZONES_MASTER) + tuple(si._op_hud_zones(geo["step"]))
    track_highlights = case["id"] == "goblet-extrude"
    wall_start = time.perf_counter()

    decoder = decode_master_frames(video, start_frame, frame_count)
    try:
        for row in spec:
            try:
                master, decode_wait = next(decoder)
            except StopIteration:
                raise RuntimeError("decoder ended before all clip frames were read")
            decode_s += decode_wait
            phase = row["phase"]
            step_meta = row["step"]
            local = row["local"]
            active = phase == "active"
            if active:
                frame_a, ta, _ = render_variant_frame(
                    geo, record, case["a"], master, prepared["clean_master"], step_meta, local,
                    True, prepared["crop_master"], prepared["high_crop"])
                frame_b, tb, _ = render_variant_frame(
                    geo, record, case["b"], master, prepared["clean_master"], step_meta, local,
                    True, prepared["crop_master"], prepared["high_crop"])
                for timing, bucket in ((ta, timings["a"]), (tb, timings["b"])):
                    for key in ("base_ms", "clean_base_ms", "overlay_ms"):
                        if key in timing:
                            bucket[key].append(timing[key])
                pixels["active_total"] += 1
                if frame_a.tobytes() != frame_b.tobytes():
                    pixels["active_diff"] += 1
                if track_highlights:
                    track["frames"] += 1
                    bbox = orange_highlight_bbox(master, exclusions)
                    if bbox is None:
                        track["missing_highlight_frames"] += 1
                    else:
                        if _bbox_inside(bbox, prepared["crop_master"]):
                            track["inside_frames"] += 1
                        if track["bbox_min"] is None:
                            track["bbox_min"] = list(bbox)
                            track["bbox_max"] = list(bbox)
                        else:
                            track["bbox_min"] = [min(a, b) for a, b in zip(track["bbox_min"], bbox)]
                            track["bbox_max"] = [max(a, b) for a, b in zip(track["bbox_max"], bbox)]
            else:
                t0 = time.perf_counter()
                base = _square_frame(geo, master, step_meta, local)
                shared_base_ms.append((time.perf_counter() - t0) * 1000.0)
                frame_a = frame_b = base
                key = phase + "_total"
                pixels[key] += 1
                if frame_a.tobytes() == frame_b.tobytes():
                    pixels[phase + "_identical"] += 1

            t0 = time.perf_counter()
            combined = combined_frame(frame_a, frame_b, case["a_label"], case["b_label"], phase)
            combined_ms_total += (time.perf_counter() - t0) * 1000.0
            for enc in encoders:
                before = enc.write_s
                enc.write(combined if enc is encoders[0] else (frame_a if enc is encoders[1] else frame_b))
                write_s_total += enc.write_s - before
        try:
            next(decoder)
            raise RuntimeError("decoder produced more frames than clip spec")
        except StopIteration:
            pass
        for enc in encoders:
            enc.close()
    except BaseException:
        for enc in encoders:
            enc.abort()
        raise
    finally:
        decoder.close()
    wall_s = time.perf_counter() - wall_start

    if pixels["pre_identical"] != pixels["pre_total"] or pixels["post_identical"] != pixels["post_total"]:
        raise RuntimeError("A/B neighbour frames diverged for %s" % case["id"])
    if pixels["active_diff"] == 0:
        raise RuntimeError("A/B active frames are identical for %s" % case["id"])
    if track_highlights and track["inside_frames"] != track["frames"]:
        raise RuntimeError("orange operation highlight left the inset crop during playback for %s"
                           % case["id"])

    ab_probe = probe_video(ab_path, expected_frames=frame_count)
    if (ab_probe["width"], ab_probe["height"]) != (combined_w, combined_h):
        raise RuntimeError("unexpected combined video dimensions: %r" % (ab_probe,))
    individuals = {}
    if a_path is not None:
        for tag, path, frame in (("a", a_path, None), ("b", b_path, None)):
            info = probe_video(path, expected_frames=frame_count)
            if (info["width"], info["height"]) != (CLIP_W, CLIP_H):
                raise RuntimeError("unexpected individual video dimensions: %r" % (info,))
            individuals[tag] = {"file": path.name, **info}

    metrics_a = prepared["variant_metrics"][case["a"]]
    metrics_b = prepared["variant_metrics"][case["b"]]
    result = {
        "id": case["id"], "category": case["category"], "course": case["course"],
        "step": case["step"], "title": record["title"], "op": record["op"],
        "expected_action": case["expected_action"],
        "clip": {
            "fps": FPS, "width": CLIP_W, "height": CLIP_H,
            "combined_width": combined_w, "combined_height": combined_h,
            "pad_frames_each_side": int(pad_frames), "frame_count": frame_count,
            "duration_s": round(duration_s, 3), "start_frame": start_frame,
            "phases": counts,
            "geometry_snapshot_indices": prepared["snap_indices"],
            "geometry_static_during_step": len(prepared["snap_indices"]) <= 1,
        },
        "variants": {
            "a": {"variant": case["a"], "label": case["a_label"],
                  "metrics": metrics_a, "detail_resolution": detail_resolution_metrics(metrics_a)},
            "b": {"variant": case["b"], "label": case["b_label"],
                  "metrics": metrics_b, "detail_resolution": detail_resolution_metrics(metrics_b)},
        },
        "files": {"combined": ab_path.name, "combined_probe": ab_probe,
                  "individuals": individuals},
        "pixel_equivalence": pixels,
        "continuous_track": (track if track_highlights else None),
        "performance": {
            "wall_s": round(wall_s, 3),
            "decode_wait_s": round(decode_s, 3),
            "shared_neighbour_base_compose_ms": _timing_summary(shared_base_ms),
            "a": {key: _timing_summary(val) for key, val in timings["a"].items() if val},
            "b": {key: _timing_summary(val) for key, val in timings["b"].items() if val},
            "combined_canvas_total_ms": round(combined_ms_total, 1),
            "encoder_write_s": round(write_s_total, 3),
        },
        "manual_review": {
            "questions": TEACHING_QUESTIONS,
            "scale": "1-5；第4题 1=不需要重看，5=必须重看",
            "status": "pending_human_review",
            "auto_learning_score": None,
        },
    }
    return result


def _course_trigger_frames(report, meta):
    frames = 0
    steps = 0
    for rec in report["steps_detail"]:
        if rec.get("triggered"):
            steps += 1
            frames += int(meta["steps"][rec["index"]]["length"])
    return {"triggered_steps": steps, "triggered_frames": frames}


def run(out_dir, json_path, course_dirs=None, pad_frames=PAD_FRAMES,
        individuals_dir=None, cases=CASES):
    courses = dict(cf.DEFAULT_COURSES)
    if course_dirs:
        courses.update({k: Path(v) for k, v in course_dirs.items()})
    for name, path in courses.items():
        if not path.exists():
            raise FileNotFoundError("course directory missing for %s: %s" % (name, path))
    share.set_theme(theme.load("studio"))
    reports = {}
    trigger_frames = {}
    for name in sorted({c["course"] for c in cases}):
        report = si.analyze_course(courses[name])
        reports[name] = report
        meta = json.loads((Path(courses[name]) / "lesson.meta.json").read_text(encoding="utf8"))
        trigger_frames[name] = _course_trigger_frames(report, meta)

    results = []
    for case in cases:
        course_dir = Path(courses[case["course"]])
        prepared = _prepare_case(course_dir, case, reports[case["course"]])
        results.append(_render_case(case, prepared, course_dir, out_dir, individuals_dir, pad_frames))

    projection = {}
    for row in results:
        course = row["course"]
        overlay = row["performance"]["b"].get("overlay_ms")
        if not overlay:
            continue
        frames = trigger_frames[course]["triggered_frames"]
        projected_s = overlay["median_ms"] / 1000.0 * frames
        ref = REFERENCE_WALL_S.get(course)
        prot = {
            "overlay_median_ms_per_active_frame": overlay["median_ms"],
            "triggered_steps": trigger_frames[course]["triggered_steps"],
            "triggered_frames": frames,
            "projected_overlay_s": round(projected_s, 3),
            "scope": "display-only overlay post-process on already rendered master frames; extra GPU scene renders = 0",
        }
        if ref:
            prot["reference_wall_s"] = ref["seconds"]
            prot["reference_basis"] = ref["basis"]
            prot["projected_percent_of_reference"] = round(100.0 * projected_s / ref["seconds"], 3)
            prot["within_experiment_target_5pct"] = prot["projected_percent_of_reference"] <= TARGET_COST_RATIO * 100.0
        projection[course] = prot

    payload = {
        "kind": "semantic_inset_clip_ab_r6",
        "scope": "three representative steps inside existing 11-step trigger set; continuous square A/B clips; offline frame-reuse post-process only",
        "clip_spec": {
            "fps": FPS, "square_size": [CLIP_W, CLIP_H],
            "combined_size": [CLIP_W * 2 + COMBINED_GAP, CLIP_H + COMBINED_HEADER_H],
            "pad_frames_each_side": int(pad_frames),
            "clip_formula": "pre pad + full target step + post pad; A/B identical outside target step",
        },
        "courses": {k: str(v) for k, v in courses.items()},
        "cases": results,
        "trigger_frames_by_course": trigger_frames,
        "performance_projection": {
            "extra_gpu_scene_renders": 0,
            "target_max_ratio": TARGET_COST_RATIO,
            "is_hard_gate": False,
            "note": "experiment target only; reference wall clocks are recorded anchors from docs/PERFORMANCE-LOG.md, not same-machine gates",
            "by_course": projection,
        },
        "guardrails": {
            "trigger_set_unchanged": True,
            "production_renderer_changed": False,
            "no_full_course_rerender": True,
            "old_callout_removal": "same-step q=0.30 clean plate masked over circle+leader; requires static geometry; offline illustration only, not production matting",
            "display_vs_native": "all insets reuse existing master pixels; panel_to_master_crop_upscale records how much display upscaling is used; no native high-resolution re-render in this round",
            "no_training_or_auto_scoring": True,
            "note": "four teaching questions require human review of the clips; geometric/native metrics are not learning scores",
        },
    }
    json_path = Path(json_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf8")
    return payload


def _print_payload(payload):
    for row in payload["cases"]:
        clip = row["clip"]
        a = row["variants"]["a"]["detail_resolution"]
        b = row["variants"]["b"]["detail_resolution"]
        print("== %s | %s #%02d %s (%s)" % (
            row["id"], row["course"], row["step"], row["title"], row["category"]))
        probe = row["files"]["combined_probe"]
        print("   clip %df (%.2fs) phases=%s static=%s combined=%s %dx%d@%s audio=%s" % (
            clip["frame_count"], clip["duration_s"], clip["phases"],
            clip["geometry_static_during_step"], row["files"]["combined"],
            probe["width"], probe["height"], probe["fps"], probe["audio_codec"]))
        print("   A %-17s display x%s upsample=%s overlay_med=%sms" % (
            row["variants"]["a"]["variant"], a["display_magnification_square"],
            a["panel_to_master_crop_upscale"],
            (row["performance"]["a"].get("overlay_ms") or {}).get("median_ms")))
        print("   B %-17s display x%s upsample=%s overlay_med=%sms" % (
            row["variants"]["b"]["variant"], b["display_magnification_square"],
            b["panel_to_master_crop_upscale"],
            (row["performance"]["b"].get("overlay_ms") or {}).get("median_ms")))
        print("   pixels=%s track=%s" % (row["pixel_equivalence"], row["continuous_track"]))
    for course, row in payload["performance_projection"]["by_course"].items():
        print("   projection %-8s overlay_med=%sms triggered_frames=%s projected=%ss ref=%ss ratio=%s%%" % (
            course, row["overlay_median_ms_per_active_frame"], row["triggered_frames"],
            row["projected_overlay_s"], row.get("reference_wall_s"),
            row.get("projected_percent_of_reference")))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out-dir", default=str(ROOT / "docs" / "media" / "evidence"))
    cli.add_argument("--json", default=str(ROOT / "docs" / "media" / "evidence" / "clip-ab-r6.json"))
    cli.add_argument("--pad-frames", type=int, default=PAD_FRAMES)
    cli.add_argument("--individuals-dir", default=None,
                     help="optional directory for separate A/B 1080x1080 MP4s (not needed for combined review)")
    cli.add_argument("--course", action="append", default=[],
                     help="override course dir as name=path (repeatable: goblet, tshirt-d, skirt)")
    args = cli.parse_args(argv)
    overrides = {}
    for item in args.course:
        name, sep, path = item.partition("=")
        if not sep:
            cli.error("--course expects name=path")
        overrides[name] = path
    payload = run(args.out_dir, args.json, overrides, pad_frames=args.pad_frames,
                  individuals_dir=args.individuals_dir)
    _print_payload(payload)
    ok = all(row["pixel_equivalence"]["active_diff"] > 0
             and row["pixel_equivalence"]["pre_identical"] == row["pixel_equivalence"]["pre_total"]
             and row["pixel_equivalence"]["post_identical"] == row["pixel_equivalence"]["post_total"]
             for row in payload["cases"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())