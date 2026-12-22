"""Dissect share encoding cost into decode / layout compose / pipe I/O / encoder compute.

Uses one real lesson step from a built course directory (default: build/goblet/output/goblet) and a
synthetic stage frame for compose, so it runs in seconds without Blender or a full course rebuild.
Measurements are single-sample wall clock for diagnosis, not a statistical performance gate.
"""
import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import share  # noqa: E402
import theme  # noqa: E402


def _timed(fn):
    t0 = time.perf_counter()
    result = fn()
    return time.perf_counter() - t0, result


def _pipe_io(buf, count):
    """Write the same composed frames to a draining process: measures Python pipe write cost."""
    proc = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    try:
        t0 = time.perf_counter()
        for _ in range(count):
            proc.stdin.write(buf)
        proc.stdin.close()
        proc.wait()
        return time.perf_counter() - t0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def _encode_compact_buffers(buf, count, width, out_height, gif_path, webp_path):
    raw = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{out_height}", "-r", str(share.GIF_FPS), "-i", "-"]
    gif = share._encoder(raw + ["-filter_complex",
                                "split[a][b];[a]palettegen=stats_mode=diff[p];"
                                "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                                "-loop", "0", str(gif_path)])
    webp = share._encoder(raw + ["-c:v", "libwebp_anim", "-lossless", "0",
                                 "-q:v", str(share.WEBP_QUALITY), "-loop", "0", str(webp_path)])
    t0 = time.perf_counter()
    for _ in range(count):
        gif.stdin.write(buf)
        webp.stdin.write(buf)
    share._finish(gif)
    share._finish(webp)
    return time.perf_counter() - t0


def _encode_mp4_buffers(buf, count, width, height, fps, video, step, path):
    span0 = step["start"] / fps
    span = step["length"] / fps
    enc = share._encoder([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
        "-r", str(fps), "-i", "-", "-ss", f"{span0:.6f}", "-t", f"{span:.6f}", "-i", str(video),
        "-map", "0:v:0", "-map", "1:a:0?", "-t", f"{span:.6f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(path)])
    t0 = time.perf_counter()
    for _ in range(count):
        enc.stdin.write(buf)
    share._finish(enc)
    return time.perf_counter() - t0


def _frames(timing, counts):
    return {"seconds": round(timing, 4), "per_frame_ms": round(1000 * timing / max(1, counts), 3)}


def profile_surface(surface, video, step, total, meta, tmp):
    fps = meta["fps"]
    t0 = step["start"] / fps
    duration = step["length"] / fps
    geo = share.compact_geometry(share.GIF_WIDTH)
    if surface == "compact":
        width, stage_h, out_h = share.GIF_WIDTH, geo["stage_h"], geo["height"]
        dec_fps, crop = share.GIF_FPS, (0, 0, 960, 810)
        stage_w, stage_hh = width, stage_h
        compose = lambda stage, local: share.compact_frame(stage, step, local, total, meta, geo)
    elif surface == "vertical":
        width, stage_h, out_h = share.VERT_W, round(810 * share.VERT_W / 960), share.VERT_H
        stage_w, stage_hh = width, stage_h
        dec_fps, crop = fps, (0, 0, 960, 810)
        compose = lambda stage, local: share.vertical_frame(stage, step, local, total, meta)
    else:
        width, stage_h, out_h = share.SQUARE_W, share.SQUARE_STAGE_H, share.SQUARE_H
        stage_w, stage_hh = width, stage_h
        dec_fps, crop = fps, share.render_plan.SHARE_SQUARE_CROP
        compose = lambda stage, local: share.square_frame(stage, step, local, total, meta)

    first = [None]
    def consume_decode():
        n = 0
        for data in share._stage_frames(video, t0, duration, dec_fps, stage_w, stage_hh, crop=crop):
            if first[0] is None:
                first[0] = data
            n += 1
        return n

    t_decode, count = _timed(consume_decode)
    stage = Image.frombytes("RGB", (stage_w, stage_hh), first[0])
    # warm fonts/caches once, then measure compose + tobytes only
    warm = compose(stage, 0).tobytes()
    t_compose, _ = _timed(lambda: [compose(stage, min(step["length"] - 1, round(j * fps / dec_fps)))
                                   .tobytes() for j in range(count)])
    buf_len = len(warm)
    t_pipe = _pipe_io(warm, count)

    if surface == "compact":
        # compact frame rate is 12fps; total output frames equal decode count (for same segment).
        def encode_segment():
            return _encode_compact_buffers(warm, count, width, out_h,
                                           tmp / "enc.gif", tmp / "enc.webp")
        def full_pipeline():
            return share.encode_gif(video, [(step, t0, duration)], share.GIF_WIDTH, geo,
                                    total, meta, tmp / "full.gif", tmp / "full.webp")
        output_bytes = lambda: (tmp / "enc.gif").stat().st_size + (tmp / "enc.webp").stat().st_size
    else:
        def encode_segment():
            path = tmp / f"enc-{surface}.mp4"
            return _encode_mp4_buffers(warm, count, width, out_h, fps, video, step, path)
        def full_pipeline():
            fn = share.encode_vertical if surface == "vertical" else share.encode_square
            return fn(video, [(step, t0, duration)], tmp / f"full-{surface}.mp4", total, meta)
        output_bytes = lambda: (tmp / f"enc-{surface}.mp4").stat().st_size

    t_encode, _ = _timed(encode_segment)
    enc_bytes = output_bytes()
    t_full, frames = _timed(full_pipeline)
    return {
        "stage": f"{stage_w}x{stage_hh}",
        "output": f"{width}x{out_h}",
        "decoded_frames": count,
        "raw_frame_bytes": buf_len,
        "output_bytes": enc_bytes,
        "decode": _frames(t_decode, count),
        "compose": _frames(t_compose, count),
        "pipe_io": _frames(t_pipe, count),
        "encode_total": _frames(t_encode, count),
        "encode_compute_estimate": _frames(max(0.0, t_encode - t_pipe), count),
        "single_output_pipeline": {"seconds": round(t_full, 4),
                                   "per_frame_ms": round(1000 * t_full / max(1, count), 3),
                                   "frames": frames},
        "unexplained_overhead_ms": round(1000 * (t_full - t_decode - t_compose - t_encode) / max(1, count), 3),
    }



def benchmark_batch(surface, video, steps, total, meta, tmp):
    """Old per-step + merged two-pass flow vs single-decode batch flow on the same 2 steps."""
    fps = meta["fps"]
    plans = [(st, st["start"] / fps, st["length"] / fps) for st in steps]
    n = len(steps)
    if surface == "compact":
        geo = share.compact_geometry(share.GIF_WIDTH)
        def old():
            for i, (st, t0, duration) in enumerate(plans):
                share.encode_gif(video, [(st, t0, duration)], share.GIF_WIDTH, geo, total, meta,
                                 tmp / f"old-{i}.gif", tmp / f"old-{i}.webp")
            share.encode_gif(video, plans, share.GIF_WIDTH, geo, total, meta,
                             tmp / "old-full.gif", tmp / "old-full.webp")
        def new():
            paths = [(tmp / f"new-{i}.gif", tmp / f"new-{i}.webp") for i in range(n)]
            share.encode_gif_with_merged(video, plans, share.GIF_WIDTH, geo, total, meta, paths,
                                         (tmp / "new-full.gif", tmp / "new-full.webp"))
    else:
        fn = share.encode_vertical if surface == "vertical" else share.encode_square
        fn_batch = share.encode_vertical_with_merged if surface == "vertical" else share.encode_square_with_merged
        def old():
            for i, (st, t0, duration) in enumerate(plans):
                fn(video, [(st, t0, duration)], tmp / f"old-{i}.mp4", total, meta)
            fn(video, plans, tmp / "old-full.mp4", total, meta)
        def new():
            paths = [tmp / f"new-{i}.mp4" for i in range(n)]
            fn_batch(video, plans, total, meta, paths, tmp / "new-full.mp4")
    t_old, _ = _timed(old)
    t_new, _ = _timed(new)
    return {
        "step_indices": [st["index"] for st in steps],
        "step_frames": sum(st["length"] for st in steps),
        "old_two_pass_seconds": round(t_old, 4),
        "new_single_decode_seconds": round(t_new, 4),
        "wall_reduction_pct": round(100 * (t_old - t_new) / max(t_old, 1e-9), 1),
        "speedup": round(t_old / max(t_new, 1e-9), 2),
    }

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--course-dir", default=str(ROOT / "build/goblet/output/goblet"))
    cli.add_argument("--step", type=int, default=None, help="step index (default: step 6 when present)")
    cli.add_argument("--json", help="write report to this path")
    cli.add_argument("--no-batch", action="store_true", help="skip 2-step old-vs-new batch benchmark")
    args = cli.parse_args(argv)
    course_dir = Path(args.course_dir).resolve()
    meta = json.loads((course_dir / "lesson.meta.json").read_text(encoding="utf8"))
    video = course_dir / "lesson.mp4"
    share.set_theme(theme.from_meta(meta.get("theme")))
    steps = meta["steps"]
    index = args.step if args.step is not None else min(6, len(steps) - 1)
    step = steps[index]
    total = len(steps)
    manifest_path = course_dir / "share/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf8")) if manifest_path.exists() else None
    if manifest and manifest.get("steps") and all("frames" in e for e in manifest["steps"]):
        gif_frames_course = sum(e["frames"] for e in manifest["steps"])
    else:
        gif_frames_course = sum(round(s["length"] * share.GIF_FPS / meta["fps"]) for s in steps)
    mp4_frames_course = sum(st["length"] for st in steps)

    report = {
        "kind": "share_profile_components",
        "course": course_dir.name,
        "title": meta.get("title"),
        "step": {"index": step["index"], "title": step["title"], "frames": step["length"]},
        "surfaces": {},
        "course_frames": {"compact": gif_frames_course, "vertical": mp4_frames_course,
                          "square": mp4_frames_course},
    }
    with tempfile.TemporaryDirectory(prefix="share-profile-") as tmp:
        tmp = Path(tmp)
        batch_steps = steps[index:index + 2] if index + 2 <= len(steps) else steps[max(0, len(steps) - 2):]
        for surface in ("compact", "vertical", "square"):
            entry = profile_surface(surface, video, step, total, meta, tmp)
            # Extrapolate duplicated decode+compose in the pre-batch build_share design:
            # each format ran per-step + merged passes, so every frame was decoded/composed twice.
            n = report["course_frames"][surface]
            dc = entry["decode"]["per_frame_ms"] + entry["compose"]["per_frame_ms"]
            entry["course_estimate_duplicated_decode_compose_seconds"] = round(n * dc / 1000, 2)
            if not args.no_batch:
                entry["batch_benchmark"] = benchmark_batch(surface, video, batch_steps, total, meta, tmp)
            report["surfaces"][surface] = entry
            print(f"{surface}: frames={entry['decoded_frames']} decode={entry['decode']['seconds']:.3f}s "
                  f"compose={entry['compose']['seconds']:.3f}s pipe={entry['pipe_io']['seconds']:.3f}s "
                  f"encode={entry['encode_total']['seconds']:.3f}s full={entry['single_output_pipeline']['seconds']:.3f}s "
                  f"dup_db_course_est={entry['course_estimate_duplicated_decode_compose_seconds']:.1f}s"
                  + (f" batch_wall={entry['batch_benchmark']['speedup']}x (-{entry['batch_benchmark']['wall_reduction_pct']}%)"
                     if not args.no_batch else ""), flush=True)
    print("estimated decode+compose time removed by single-pass/frame-reuse per goblet course: "
          f"{sum(e['course_estimate_duplicated_decode_compose_seconds'] for e in report['surfaces'].values()):.1f}s",
          flush=True)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    return report


if __name__ == "__main__":
    main()
