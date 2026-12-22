#!/usr/bin/env python3
"""Closed-loop full-course verification for MOTION_STUDIO_ENCODER_OVERLAP.

For each real course this runs:
  1. one sync build and one overlap build with raw RGB frame hashing enabled,
     then compares raw RGB hashes, cue.wav, container metadata, timestamps,
     decoded per-frame RGB, decoded audio and the silent video;
  2. a balanced multi-round timing batch (default A B B A A B) with raw hashing
     disabled, recording wall time, child CPU time, studio stage timings and the
     renderer/encoder statistics.

It never changes production defaults.  Exit status is non-zero when any
correctness check fails.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STAGE_RE = re.compile(r"^\[studio\] ([a-z0-9-]+): (done|failed) in ([0-9.]+)s$", re.M)
ARMS = ("sync", "overlap")


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def arm_sequence(rounds):
    """Balanced crossing sequence: A/B, then B/A, repeating; e.g. 6 -> A B B A A B."""
    if rounds < 1:
        raise ValueError("rounds must be positive")
    out = []
    block = 0
    while len(out) < rounds:
        out.extend((0, 1) if block % 2 == 0 else (1, 0))
        block += 1
    return [ARMS[i] for i in out[:rounds]]


def percentile(values, fraction):
    ordered = sorted(float(v) for v in values)
    if not ordered:
        return None
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def summarize(values):
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return {
        "n": len(clean),
        "p50": round(percentile(clean, 0.50), 4),
        "p95": round(percentile(clean, 0.95), 4),
        "min": round(min(clean), 4),
        "max": round(max(clean), 4),
        "span": round(max(clean) - min(clean), 4),
        "values": [round(v, 4) for v in clean],
    }


def parse_stages(log):
    stages = {}
    for name, status, seconds in STAGE_RE.findall(log):
        stages[name] = {"seconds": float(seconds), "status": status}
    return stages


def parse_render_stats(log):
    lines = [line.strip() for line in log.splitlines()
             if line.strip().startswith("[render-stats] ")]
    if not lines:
        return None
    return json.loads(lines[-1][len("[render-stats] "):])


def command_json(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(argv)}\n{proc.stderr[-2000:]}")
    return proc.stdout


def probe_media(path):
    info = json.loads(command_json([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_entries",
        "stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,"
        "time_base,duration,nb_frames,sample_rate,channels:format=duration",
        str(path),
    ]))
    streams = []
    for stream in info.get("streams", []):
        streams.append({key: stream.get(key) for key in (
            "index", "codec_type", "codec_name", "width", "height", "r_frame_rate",
            "avg_frame_rate", "time_base", "duration", "nb_frames",
            "sample_rate", "channels") if stream.get(key) is not None})
    timestamps = {}
    for kind, selector in (("video", "v:0"), ("audio", "a:0")):
        if not any(s.get("codec_type") == kind for s in streams):
            timestamps[kind] = []
            continue
        out = command_json([
            "ffprobe", "-v", "error", "-select_streams", selector,
            "-show_entries", "frame=best_effort_timestamp_time",
            "-of", "csv=p=0", str(path),
        ])
        timestamps[kind] = [line.strip().split(",")[0] for line in out.splitlines()
                            if line.strip()]
    framehash_text = command_json([
        "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(path),
        "-map", "0:v:0", "-f", "framehash", "-hash", "sha256", "-",
    ])
    frame_hashes = []
    for line in framehash_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [part.strip() for part in line.split(",")]
        if len(fields) >= 6 and re.fullmatch(r"[0-9a-f]{64}", fields[-1]):
            frame_hashes.append(fields[-1])
        else:
            raise RuntimeError(f"unexpected framehash line for {path}: {line!r}")
    audio_hash = None
    if any(s.get("codec_type") == "audio" for s in streams):
        text = command_json([
            "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(path),
            "-map", "0:a:0", "-f", "hash", "-hash", "sha256", "-",
        ]).strip()
        if text.upper().startswith("SHA256="):
            audio_hash = text.split("=", 1)[1].strip()
        else:
            raise RuntimeError(f"unexpected audio hash output for {path}: {text!r}")
    summary = {
        "file_sha256": sha256_file(path),
        "size_bytes": Path(path).stat().st_size,
        "format_duration": (info.get("format") or {}).get("duration"),
        "streams": streams,
        "video_frame_count": len(frame_hashes),
        "video_timestamps_count": len(timestamps["video"]),
        "audio_timestamps_count": len(timestamps["audio"]),
        "audio_decoded_sha256": audio_hash,
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }
    arrays = {
        "video_frame_hashes": frame_hashes,
        "video_frame_trace_sha256": hashlib.sha256(
            "\n".join(frame_hashes).encode("ascii")).hexdigest(),
        "video_timestamps": timestamps["video"],
        "audio_timestamps": timestamps["audio"],
    }
    return summary, arrays


def compare_media(base_summary, base_arrays, overlap_summary, overlap_arrays):
    first_diff = None
    for index, (left, right) in enumerate(zip(
            base_arrays["video_frame_hashes"], overlap_arrays["video_frame_hashes"])):
        if left != right:
            first_diff = index
            break
    durations_equal = True
    duration_delta = None
    if base_summary.get("format_duration") is not None and overlap_summary.get("format_duration") is not None:
        duration_delta = abs(float(base_summary["format_duration"]) - float(overlap_summary["format_duration"]))
        durations_equal = duration_delta <= 0.001
    # Compare audio/video stream descriptors except container/size fields.
    streams_equal = base_summary["streams"] == overlap_summary["streams"]
    return {
        "video_frames_equal": base_arrays["video_frame_hashes"] == overlap_arrays["video_frame_hashes"],
        "video_frame_count": len(base_arrays["video_frame_hashes"]),
        "video_frame_trace_sha256": {
            "sync": base_arrays["video_frame_trace_sha256"],
            "overlap": overlap_arrays["video_frame_trace_sha256"],
        },
        "first_decoded_frame_difference": first_diff,
        "video_timestamps_equal": base_arrays["video_timestamps"] == overlap_arrays["video_timestamps"],
        "video_timestamp_count": len(base_arrays["video_timestamps"]),
        "audio_timestamps_equal": base_arrays["audio_timestamps"] == overlap_arrays["audio_timestamps"],
        "audio_timestamp_count": len(base_arrays["audio_timestamps"]),
        "streams_equal": streams_equal,
        "durations_equal": durations_equal,
        "duration_delta_s": None if duration_delta is None else round(duration_delta, 6),
        "audio_decoded_equal": base_summary["audio_decoded_sha256"] == overlap_summary["audio_decoded_sha256"],
        "audio_decoded_sha256": {
            "sync": base_summary["audio_decoded_sha256"],
            "overlap": overlap_summary["audio_decoded_sha256"],
        },
        "silent_has_audio": overlap_summary["has_audio"],
        "container_equal": base_summary["file_sha256"] == overlap_summary["file_sha256"],
        "container_sha256": {
            "sync": base_summary["file_sha256"],
            "overlap": overlap_summary["file_sha256"],
        },
    }


def read_frame_hashes(path):
    hashes = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2:
            hashes.append(parts[1])
    return hashes


def run_build(course, arm, run_dir, *, blender, frame_hashes_file=None, copy_outputs=False):
    run_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["MOTION_STUDIO_ENCODER_OVERLAP"] = "1" if arm == "overlap" else "0"
    env["MOTION_STUDIO_TERMINAL_FRAME"] = "0"
    env["MOTION_STUDIO_RENDER_STATS"] = "1"
    if frame_hashes_file is not None:
        env["MOTION_STUDIO_FRAME_HASHES"] = str(Path(frame_hashes_file).resolve())
    else:
        env.pop("MOTION_STUDIO_FRAME_HASHES", None)
    cmd = [sys.executable, str(ROOT / "studio.py"), "build", course]
    if blender:
        cmd += ["--blender", str(blender)]
    before = time.perf_counter()
    usage_before = os.times()
    proc = subprocess.run(cmd, cwd=ROOT, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    wall = time.perf_counter() - before
    usage_after = os.times()
    log = proc.stdout or ""
    (run_dir / "build.log").write_text(log, encoding="utf-8", errors="replace")
    child_cpu = (usage_after.children_user - usage_before.children_user
                 + usage_after.children_system - usage_before.children_system)
    if proc.returncode != 0:
        raise RuntimeError(f"studio.py build {course} ({arm}) failed rc={proc.returncode}\n{log[-4000:]}")
    stats = parse_render_stats(log)
    if stats is None:
        raise RuntimeError(f"missing [render-stats] for {course} {arm}\n{log[-2000:]}")
    stages = parse_stages(log)
    record = {
        "arm": arm,
        "wall_s": round(wall, 4),
        "child_cpu_s": round(child_cpu, 4),
        "stages": stages,
        "render_stats": stats,
        "overlap_requested": arm == "overlap",
    }
    if copy_outputs:
        published = ROOT / "build" / course / "output" / course
        base = ROOT / "build" / course
        copied = {}
        for name in ("lesson.mp4", "silent.mp4", "index.html", "cover.jpg", "lesson.meta.json"):
            source = base / name if name == "silent.mp4" else published / name
            if source.is_file():
                dest = run_dir / name
                shutil.copy2(source, dest)
                copied[name] = sha256_file(dest)
        record["output_sha256"] = copied
    return record


def collect_timing_metrics(records):
    metrics = ("wall_s", "child_cpu_s", "stage_render_s", "frame_s", "rgb_bytes_s",
               "pipe_write_s", "pipe_wait_s", "encoder_drain_s", "raw_hash_s")
    table = {arm: {name: [] for name in metrics} for arm in ARMS}
    for record in records:
        values = {
            "wall_s": record["wall_s"],
            "child_cpu_s": record["child_cpu_s"],
            "stage_render_s": (record.get("stages", {}).get("render") or {}).get("seconds"),
            "frame_s": record["render_stats"].get("frame_s"),
            "rgb_bytes_s": record["render_stats"].get("rgb_bytes_s"),
            "pipe_write_s": record["render_stats"].get("pipe_write_s"),
            "pipe_wait_s": record["render_stats"].get("pipe_wait_s"),
            "encoder_drain_s": record["render_stats"].get("encoder_drain_s"),
            "raw_hash_s": record["render_stats"].get("raw_hash_s"),
        }
        for name in metrics:
            if values[name] is not None:
                table[record["arm"]][name].append(values[name])
    summary = {name: {arm: summarize(table[arm][name]) for arm in ARMS}
               for name in metrics}
    # High-level decision signals for this course.
    wall_sync = summary["wall_s"]["sync"]
    wall_overlap = summary["wall_s"]["overlap"]
    render_sync = summary["stage_render_s"]["sync"]
    render_overlap = summary["stage_render_s"]["overlap"]
    aa_span = wall_sync["span"] if wall_sync else None
    gain = None
    if wall_sync and wall_overlap:
        gain = round(wall_sync["p50"] - wall_overlap["p50"], 4)
    render_gain = None
    if render_sync and render_overlap:
        render_gain = round(render_sync["p50"] - render_overlap["p50"], 4)
    return {
        "metrics": summary,
        "wall_p50_gain_s": gain,
        "render_p50_gain_s": render_gain,
        "sync_wall_p50_span_s": aa_span,
        "overlap_gain_exceeds_sync_span": bool(
            gain is not None and aa_span is not None and gain > aa_span),
    }


def execute_course(course, out_dir, *, rounds, blender, correctness_only=False):
    course_dir = out_dir / course
    correctness = {}
    for arm in ARMS:
        run_dir = course_dir / "correctness" / arm
        run_dir.mkdir(parents=True, exist_ok=True)
        hash_path = run_dir / "raw-frames.sha256"
        record = run_build(course, arm, run_dir, blender=blender,
                           frame_hashes_file=hash_path, copy_outputs=True)
        record["raw_frames_file"] = str(hash_path.relative_to(out_dir))
        correctness[arm] = record
    base_hashes = read_frame_hashes(out_dir / correctness["sync"]["raw_frames_file"])
    overlap_hashes = read_frame_hashes(out_dir / correctness["overlap"]["raw_frames_file"])
    raw_frame_equal = base_hashes == overlap_hashes
    raw_first_diff = None
    for index, (left, right) in enumerate(zip(base_hashes, overlap_hashes)):
        if left != right:
            raw_first_diff = index
            break
    network_checks = {}
    media_arrays = {}
    for arm in ARMS:
        for media in ("lesson.mp4", "silent.mp4"):
            path = course_dir / "correctness" / arm / media
            summary, arrays = probe_media(path)
            network_checks.setdefault(arm, {})[media] = summary
            media_arrays.setdefault(arm, {})[media] = arrays
    lesson_compare = compare_media(
        network_checks["sync"]["lesson.mp4"], media_arrays["sync"]["lesson.mp4"],
        network_checks["overlap"]["lesson.mp4"], media_arrays["overlap"]["lesson.mp4"])
    silent_compare = compare_media(
        network_checks["sync"]["silent.mp4"], media_arrays["sync"]["silent.mp4"],
        network_checks["overlap"]["silent.mp4"], media_arrays["overlap"]["silent.mp4"])
    raw_trace_sync = hashlib.sha256("\n".join(base_hashes).encode("ascii")).hexdigest()
    raw_trace_overlap = hashlib.sha256("\n".join(overlap_hashes).encode("ascii")).hexdigest()
    cue_sync = correctness["sync"]["render_stats"].get("cue_sha256")
    cue_overlap = correctness["overlap"]["render_stats"].get("cue_sha256")
    silent_frame_trace_equal = (
        media_arrays["overlap"]["silent.mp4"]["video_frame_trace_sha256"]
        == media_arrays["overlap"]["lesson.mp4"]["video_frame_trace_sha256"])
    checks = {
        "raw_rgb_frame_count_equal": len(base_hashes) == len(overlap_hashes),
        "raw_rgb_frame_count": len(base_hashes),
        "raw_rgb_frames_identical": raw_frame_equal,
        "raw_rgb_trace_sha256": {"sync": raw_trace_sync, "overlap": raw_trace_overlap},
        "raw_rgb_first_difference": raw_first_diff,
        "cue_wav_identical": bool(cue_sync and cue_sync == cue_overlap),
        "cue_wav_sha256": {"sync": cue_sync, "overlap": cue_overlap},
        "lesson": lesson_compare,
        "silent": silent_compare,
        "silent_video_matches_lesson_video_in_overlap": silent_frame_trace_equal,
    }
    raw_matches_encoded = len(base_hashes) == lesson_compare["video_frame_count"]
    checks["raw_rgb_count_matches_encoded_video"] = raw_matches_encoded
    checks["raw_render_trace_sha256_matches_stats"] = (
        correctness["sync"]["render_stats"].get("raw_trace_sha256") == raw_trace_sync
        and correctness["overlap"]["render_stats"].get("raw_trace_sha256") == raw_trace_overlap)
    equivalent = bool(
        raw_frame_equal and len(base_hashes) == len(overlap_hashes)
        and raw_matches_encoded
        and checks["raw_render_trace_sha256_matches_stats"]
        and cue_sync and cue_sync == cue_overlap
        and lesson_compare["video_frames_equal"]
        and lesson_compare["video_timestamps_equal"]
        and lesson_compare["audio_timestamps_equal"]
        and lesson_compare["streams_equal"]
        and lesson_compare["durations_equal"]
        and lesson_compare["audio_decoded_equal"]
        and not silent_compare["silent_has_audio"]
        and silent_compare["video_frames_equal"]
        and silent_compare["video_timestamps_equal"]
        and silent_compare["streams_equal"]
        and silent_compare["durations_equal"]
        and silent_frame_trace_equal
    )
    timing_records = []
    sequence = [] if correctness_only else arm_sequence(rounds)
    for index, arm in enumerate(sequence):
        run_dir = course_dir / "timing" / f"{index + 1:02d}-{arm}"
        record = run_build(course, arm, run_dir, blender=blender)
        record["sequence_index"] = index + 1
        timing_records.append(record)
    timing = collect_timing_metrics(timing_records)
    return {
        "course": course,
        "correctness": {
            "equivalent": equivalent,
            "checks": checks,
            "runs": correctness,
        },
        "timing": {
            "sequence": sequence,
            "runs": timing_records,
            **timing,
        },
    }


def environment_identity(blender):
    import platform
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "engine"))
    def version(command, pattern):
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=20).stdout
            match = re.search(pattern, out)
            return match.group(1) if match else out.splitlines()[0] if out.splitlines() else None
        except Exception:
            return None
    try:
        from build_identity import digest, engine_hashes
        engine_sha = hashlib.sha256(json.dumps(engine_hashes(ROOT / "engine"),
                                               sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    except Exception:
        engine_sha = None
    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        commit = None
    return {
        "git_commit": commit,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "blender": version([str(blender or shutil.which("blender")), "--version"], r"Blender\s+([^\s]+)"),
        "ffmpeg": version(["ffmpeg", "-version"], r"ffmpeg version\s+(\S+)"),
        "engine_sha256": engine_sha,
        "env": {key: os.environ.get(key) for key in (
            "LP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS",
            "MOTION_STUDIO_GL_BACKEND", "EGL_PLATFORM", "LIBGL_ALWAYS_SOFTWARE")},
    }


def markdown_summary(report):
    lines = [
        "## Encoder Overlap 完整课程验证",
        "",
        "| 课程 | 完整等价 | 原始 RGB 帧 | 解码视频帧 | 同步 p50 | 重叠 p50 | 收益 | A/A 跨度 | 收益>A/A |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for course in report["courses"]:
        c = course["correctness"]
        t = course["timing"]
        wall = t["metrics"]["wall_s"]
        sync_p50 = wall["sync"]["p50"] if wall["sync"] else None
        overlap_p50 = wall["overlap"]["p50"] if wall["overlap"] else None
        def fmt(value):
            return "—" if value is None else f"{value:.2f}s"
        lines.append(
            f"| {course['course']} | {'PASS' if c['equivalent'] else 'FAIL'} | "
            f"{c['checks']['raw_rgb_frame_count']} | "
            f"{c['checks']['lesson']['video_frame_count']} | "
            f"{fmt(sync_p50)} | {fmt(overlap_p50)} | "
            f"{fmt(t['wall_p50_gain_s'])} | {fmt(t['sync_wall_p50_span_s'])} | "
            f"{'是' if t['overlap_gain_exceeds_sync_span'] else '否'} |")
    lines.append("")
    lines.append(f"Overall correctness: {'PASS' if report['all_equivalent'] else 'FAIL'}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("courses", nargs="*", default=None,
                        help="course ids (default: goblet cup skirt)")
    parser.add_argument("--rounds", type=int, default=6,
                        help="timing runs per course in balanced A/B order (default: 6)")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "build" / "overlap-experiment")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--blender", default=None)
    parser.add_argument("--allow-existing", action="store_true",
                        help="write into an existing non-empty out-dir")
    parser.add_argument("--correctness-only", action="store_true",
                        help="run only the two hashed correctness builds (no timing batch)")
    args = parser.parse_args(argv)
    courses = args.courses or ["goblet", "cup", "skirt"]
    for course in courses:
        if not (ROOT / "courses" / course / f"{course}.json").is_file():
            parser.error(f"course source not found: {course}")
    out_dir = args.out_dir.resolve()
    if out_dir.exists() and any(out_dir.iterdir()) and not args.allow_existing:
        parser.error(f"output directory is not empty: {out_dir} (pass --allow-existing to reuse)")
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "schema": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "rounds": args.rounds,
        "environment": environment_identity(args.blender),
        "courses": [],
    }
    for course in courses:
        print(f"[overlap-verify] {course}: correctness + {args.rounds} timing runs", flush=True)
        result = execute_course(course, out_dir, rounds=args.rounds, blender=args.blender,
                                correctness_only=args.correctness_only)
        report["courses"].append(result)
        print(f"[overlap-verify] {course}: equivalent={result['correctness']['equivalent']} "
              f"wall_gain_s={result['timing']['wall_p50_gain_s']} "
              f"aa_span_s={result['timing']['sync_wall_p50_span_s']}", flush=True)
    report["all_equivalent"] = all(c["correctness"]["equivalent"] for c in report["courses"])
    report["all_overlap_gain_exceeds_aa_span"] = all(
        c["timing"]["overlap_gain_exceeds_sync_span"] for c in report["courses"])
    report_path = args.report or (out_dir / "report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    print(markdown_summary(report))
    print(f"report: {report_path}")
    return 0 if report["all_equivalent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
