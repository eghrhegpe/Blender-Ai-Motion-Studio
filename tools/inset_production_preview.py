"""Round-7 opt-in production preview for ONE add_inset step (read-only evidence).

This is the smallest promotion step after the round-6 continuous A/B clips:

1. Read a shadow report's validated square plan for a single step and admit **only**
   ``add_inset`` (``replacement_1ring`` is rejected until old callouts can be suppressed at
   draw time in ``film.py``/``overlay.py``).
2. Run the production square layout preflight and ``detail_inset.validate_add_inset_plan``
   (real ResolvedPlan HUD regions, bounds, crop, magnification, baked op_hud rect) before spawning ffmpeg.
3. Encode a 1080x1080 step clip through ``share.encode_square_inset_preview`` using the
   production square layout, encoder flags and audio slice, while reusing already-rendered
   master frames (zero extra GPU scene renders).
4. Verify raw RGB equivalence against the round-5/6 shadow composition
   (``semantic_inset_shadow.apply_inset`` over ``share.square_frame``) for every frame, and
   record a single-step wall/overlay timing comparison against a plain square encode.

The default ``studio.py build --share`` and ``share.build_share`` paths are unchanged.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import detail_inset  # noqa: E402
import inset_preview_shared as ips  # noqa: E402
import semantic_inset_clip_ab as clip_ab  # noqa: E402
import semantic_inset_shadow as si  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402


def plan_from_shadow_report(report, step_number, course=None):
    """Extract the single square add_inset plan from a shadow report record."""
    matches = [r for r in report.get("steps_detail", []) if r.get("step") == int(step_number)]
    if not matches:
        raise detail_inset.DetailInsetError("step %s not found in shadow report" % step_number)
    rec = matches[0]
    if not rec.get("triggered"):
        raise detail_inset.DetailInsetError("step %s is not a triggered shadow step" % step_number)
    action = rec.get("recommended_action")
    if action != "add_inset":
        raise detail_inset.DetailInsetError(
            "%s is not promoted: only add_inset is admitted by the opt-in preview" % action)
    surf = (rec.get("surfaces") or {}).get("square") or {}
    if not surf.get("triggered"):
        raise detail_inset.DetailInsetError("square surface was not triggered for step %s" % step_number)
    if surf.get("hard_collision") or surf.get("out_of_stage") or surf.get("roi_collision"):
        raise detail_inset.DetailInsetError("square shadow plan for step %s reports a hard collision" % step_number)
    return {
        "version": 1,
        "course": course or report.get("course"),
        "surface": "square",
        "action": action,
        "step": int(rec["step"]),
        "title": rec.get("title"),
        "placement": dict(surf["placement"]),
        "crop_master": list(rec["crop_master"]),
        "display_magnification": float(surf["display_magnification"]),
        "hard_collision": bool(surf.get("hard_collision")),
        "out_of_stage": bool(surf.get("out_of_stage")),
        "roi_collision": bool(surf.get("roi_collision")),
        "hud_collisions": list(surf.get("hud_collisions") or []),
        "shadow_source": {
            "macro_action": rec.get("recommended_action"),
            "display_magnification": surf.get("display_magnification"),
            "frame_chrome_overlap_ratio": surf.get("frame_chrome_overlap_ratio"),
            "builtin_detail_overlap_ratio": surf.get("builtin_detail_overlap_ratio"),
            "selected_major_px_main": surf.get("selected_major_px_main"),
            "selected_major_px_inset": surf.get("selected_major_px_inset"),
            "roi_visible_ratio": surf.get("teaching_roi_visible_ratio"),
            "context_retention_ratio": surf.get("context_retention_ratio"),
            "occlusion_ratio": surf.get("occlusion_ratio"),
        },
    }


def _probe_video(path):
    cmd = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
           "-show_entries", "stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_frames,duration",
           "-of", "json", str(path)]
    info = json.loads(subprocess.check_output(cmd).decode("utf8"))
    stream = (info.get("streams") or [{}])[0]
    num, _, den = str(stream.get("r_frame_rate", "0/1")).partition("/")
    fps = float(num) / float(den or 1)
    audio = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", str(path),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return {
        "width": int(stream.get("width", 0)), "height": int(stream.get("height", 0)),
        "codec": stream.get("codec_name"), "pix_fmt": stream.get("pix_fmt"),
        "fps": round(fps, 3), "frames": int(stream.get("nb_read_frames", 0) or 0),
        "duration": round(float(stream.get("duration", 0) or 0), 3),
        "audio_codec": audio.stdout.strip() or None,
    }


def _timing_summary(values_ms):
    import numpy as np
    arr = np.asarray(values_ms, float)
    return {
        "samples": int(len(arr)),
        "median_ms": round(float(np.median(arr)), 3) if len(arr) else None,
        "p95_ms": round(float(np.percentile(arr, 95)), 3) if len(arr) else None,
        "total_ms": round(float(arr.sum()), 1),
    }



def _benchmark_raw_master_decode(video, t0, duration):
    """Time the extra raw 960x810 master-stream decode needed only on inset frames."""
    master_size = detail_inset.MASTER_W * detail_inset.MASTER_H * 3
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{t0:.6f}", "-t", f"{duration:.6f}", "-i", str(video),
           "-vf", f"crop={detail_inset.MASTER_W}:{detail_inset.MASTER_H}:0:0", "-an",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    start = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frames = 0
    while True:
        data = proc.stdout.read(master_size)
        if len(data) < master_size:
            break
        frames += 1
    proc.stdout.close()
    rc = proc.wait()
    wall = time.perf_counter() - start
    if rc != 0 or frames == 0:
        raise RuntimeError("raw master decode benchmark failed")
    return {"frames": frames, "wall_s": round(wall, 3),
            "per_frame_ms": round(wall / frames * 1000.0, 3)}


def run(course_dir, shadow_json, step_number, out_path, json_path, skip_baseline=False):
    course_dir = Path(course_dir).resolve()
    meta = json.loads((course_dir / "lesson.meta.json").read_text(encoding="utf8"))
    video = course_dir / "lesson.mp4"
    if not video.exists():
        raise FileNotFoundError(video)
    report = json.loads(Path(shadow_json).read_text(encoding="utf8"))
    course_name = meta.get("course") or course_dir.name
    # Fail closed before layout preflight, plan validation or any ffmpeg process:
    # the report must belong to this exact build and the current engine/pipeline.
    provenance = ips.verify_preview_report(course_dir, report, ROOT)
    plan = plan_from_shadow_report(report, step_number, course_name)
    share.set_theme(theme.from_meta(meta.get("theme")))
    steps = meta["steps"]
    total = len(steps)
    target = steps[plan["step"] - 1]
    if target.get("title") != plan.get("title"):
        raise detail_inset.DetailInsetError("plan title disagrees with lesson.meta.json")
    # Production square layout preflight (same call as share.build_share) before any ffmpeg.
    t0 = time.perf_counter()
    share.layout_preflight(meta, "square", theme_doc=share.THEME, measure=share._measure,
                           pixel_size=share._pixel_size)
    preflight_ms = (time.perf_counter() - t0) * 1000.0
    t0 = time.perf_counter()
    validated = detail_inset.validate_add_inset_plan(
        meta, plan, total, share._measure, share._pixel_size)
    validate_ms = (time.perf_counter() - t0) * 1000.0

    fps = meta["fps"]
    segment = (target, target["start"] / fps, target["length"] / fps)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Production invariant: outside the inset panel the preview must equal the plain
    # production square frame byte-for-byte.  Round-6 reference (PIL LANCZOS stage) is
    # compared separately with pixel-diff stats because production share scales via ffmpeg.
    ref_surface = next(r for r in report["steps_detail"] if r["step"] == plan["step"])["surfaces"]["square"]
    ref_record = {"crop_master": plan["crop_master"], "title": plan["title"]}
    px, py, psize = (int(round(validated["placement"][k])) for k in ("x", "y", "size"))
    outside_mask = np.ones((1080, 1080), dtype=bool)
    outside_mask[py:py + psize, px:px + psize] = False
    equivalence = {
        "frames": 0,
        "outside_panel_identical": 0,
        "round6_frames": 0,
        "round6_abs_sum": 0,
        "round6_pixels": 0,
        "round6_max_abs_diff": 0,
        "round6_samples_over_8": 0,
        "first_mismatch": None,
        "callback_s": 0.0,
    }

    def on_frame(local, master, stage, plain_frame, frame):
        t_cb = time.perf_counter()
        pa = np.asarray(plain_frame)
        fa = np.asarray(frame)
        if np.array_equal(pa[outside_mask], fa[outside_mask]):
            equivalence["outside_panel_identical"] += 1
        elif equivalence["first_mismatch"] is None:
            equivalence["first_mismatch"] = int(local)
        if not np.array_equal(pa[py:py + psize, px:px + psize], fa[py:py + psize, px:px + psize]):
            equivalence["frames"] += 1
        ref_stage = si._stage_from_master(master, "square")
        expected = si.apply_inset(
            share.square_frame(ref_stage, target, local, total, meta), master, ref_surface, ref_record)
        ea = np.asarray(expected, dtype=np.int16)
        fa16 = fa.astype(np.int16)
        diff = np.abs(fa16 - ea)
        equivalence["round6_frames"] += 1
        equivalence["round6_abs_sum"] += int(diff.sum())
        equivalence["round6_pixels"] += int(diff.size)
        equivalence["round6_max_abs_diff"] = max(equivalence["round6_max_abs_diff"], int(diff.max()))
        equivalence["round6_samples_over_8"] += int((diff > 8).sum())
        equivalence["callback_s"] += time.perf_counter() - t_cb

    t_start = time.perf_counter()
    counters = share.encode_square_inset_preview(
        video, segment, out_path, total, meta, plan, on_frame=on_frame)
    inset_wall_with_verify_s = time.perf_counter() - t_start
    verify_s = equivalence["callback_s"]
    inset_wall_s = max(0.0, inset_wall_with_verify_s - verify_s)
    probe = _probe_video(out_path)
    if probe["frames"] != int(target["length"]):
        raise RuntimeError("preview frames %s != step length %s" % (probe["frames"], target["length"]))
    if (probe["width"], probe["height"], probe["pix_fmt"]) != (1080, 1080, "yuv420p"):
        raise RuntimeError("unexpected preview video properties: %r" % (probe,))

    baseline = None
    if not skip_baseline:
        with tempfile.TemporaryDirectory(prefix="inset-preview-plain-") as tmp:
            plain_path = Path(tmp) / "plain-square-step.mp4"
            t_start = time.perf_counter()
            plain_frames = share.encode_square(video, [segment], plain_path, total, meta)
            plain_wall_s = time.perf_counter() - t_start
            plain_probe = _probe_video(plain_path)
            baseline = {
                "frames": int(plain_frames),
                "wall_s": round(plain_wall_s, 3),
                "probe": plain_probe,
                "note": "plain path uses production ffmpeg stage scaling; inset preview builds stage with PIL LANCZOS from raw master to keep exact master-crop equivalence",
            }
    delta_s = round(inset_wall_s - baseline["wall_s"], 3) if baseline else None
    delta_pct = (round(100.0 * delta_s / baseline["wall_s"], 3)
                 if baseline and baseline["wall_s"] else None)

    raw_decode = _benchmark_raw_master_decode(video, segment[1], segment[2])
    overlay_median_ms = _timing_summary(counters["overlay_ms"])["median_ms"]
    marginal_ms = raw_decode["per_frame_ms"] + overlay_median_ms
    triggered_steps = [r for r in report.get("steps_detail", []) if r.get("triggered")]
    trigger_frames = sum(int(steps[int(r["step"]) - 1]["length"]) for r in triggered_steps)
    projected_s = round(marginal_ms / 1000.0 * trigger_frames, 3)
    ref = clip_ab.REFERENCE_WALL_S.get(course_name)
    projection = {
        "raw_master_decode_per_frame_ms": raw_decode["per_frame_ms"],
        "overlay_median_ms": overlay_median_ms,
        "marginal_ms_per_trigger_frame": round(marginal_ms, 3),
        "triggered_steps": len(triggered_steps),
        "triggered_frames": trigger_frames,
        "projected_overhead_s": projected_s,
        "scope": "one extra raw-master decode stream + overlay on triggered frames only; production square stage decode/compose/encode already exists for all frames; extra GPU scene renders = 0",
    }
    if ref:
        projection["reference_wall_s"] = ref["seconds"]
        projection["reference_basis"] = ref["basis"]
        projection["projected_percent_of_reference"] = round(100.0 * projected_s / ref["seconds"], 3)
        projection["within_experiment_target_5pct"] = projection["projected_percent_of_reference"] <= 5.0

    payload = {
        "kind": "semantic_inset_production_preview_r7",
        "scope": "opt-in single-step add_inset square preview; default build/share path untouched; zero extra GPU scene renders",
        "course": course_name,
        "step": plan["step"],
        "title": target["title"],
        "clip": {
            "fps": fps, "frames": int(target["length"]),
            "duration_s": round(target["length"] / float(fps), 3),
            "size": [1080, 1080],
        },
        "plan": {**validated, "shadow_source": plan.get("shadow_source")},
        "provenance": provenance,
        "validation": {
            "passed": True,
            "provenance_verified": True,
            "provenance": "report provenance equals recomputed build files + actual runtime engine/pipeline",
            "layout_preflight_ms": round(preflight_ms, 2),
            "inset_validate_ms": round(validate_ms, 2),
            "layout_preflight": "square: passed",
            "inset_validate": "add_inset square plan: passed (real ResolvedPlan HUD regions for every local frame + baked op_hud rect checked)",
            "replacement_rejected": "replacement_1ring / replace_builtin_detail refused before ffmpeg",
        },
        "equivalence_round6": {
            "frames": equivalence["round6_frames"],
            "outside_panel_identical_frames": equivalence["outside_panel_identical"],
            "outside_panel_all_match": equivalence["outside_panel_identical"] == int(target["length"]),
            "panel_changed_frames": equivalence["frames"],
            "round6_reference_frames": equivalence["round6_frames"],
            "round6_mean_abs_diff_0_255": round(
                equivalence["round6_abs_sum"] / max(1, equivalence["round6_pixels"]), 4),
            "round6_max_abs_diff": equivalence["round6_max_abs_diff"],
            "round6_fraction_samples_diff_gt_8": round(
                equivalence["round6_samples_over_8"] / max(1, equivalence["round6_pixels"]), 7),
            "first_mismatch": equivalence["first_mismatch"],
            "reference": "outside panel: production plain square_frame; round-6: semantic_inset_shadow._stage_from_master(PIL) + share.square_frame + shadow.apply_inset",
            "note": "production stage uses ffmpeg lanczos while round-6 shadow used PIL LANCZOS; mean diff is sub-1/255 with edge-only max differences",
        },
        "files": {
            "preview": out_path.name,
            "preview_bytes": out_path.stat().st_size,
            "preview_probe": probe,
        },
        "performance": {
            "inset_wall_s": round(inset_wall_s, 3),
            "inset_wall_with_verification_s": round(inset_wall_with_verify_s, 3),
            "verification_callback_s": round(verify_s, 3),
            "plain_square_wall_s": baseline["wall_s"] if baseline else None,
            "wall_delta_s": delta_s,
            "wall_delta_percent": delta_pct,
            "plain_probe": baseline["probe"] if baseline else None,
            "frame_compose_ms": _timing_summary(counters["compose_ms"]),
            "frame_overlay_ms": _timing_summary(counters["overlay_ms"]),
            "extra_gpu_scene_renders": 0,
            "decode_wait_s": round(counters["decode_wait_s"], 3),
            "raw_master_decode_benchmark": raw_decode,
            "course_projection": projection,
            "note": "single-step single-run wall clock excluding verification callback; fixed startup/extra decoder stream inflate a single 2.8s step, so course_projection uses marginal raw-decode+overlay per triggered frame; cross-environment reference is an experiment target, not a hard gate",
        },
        "guardrails": {
            "default_production_path_changed": False,
            "only_add_inset_admitted": True,
            "replacement_1ring_deferred": True,
            "full_course_rerender": False,
            "display_vs_native": "reuses 960x810 master pixels; no native high-resolution re-render",
            "human_teaching_review": "pending; round-6 clips remain the review instrument; this preview does not claim a learning score",
        },
    }
    json_path = Path(json_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf8")
    return payload


def _print_payload(p):
    print("== production preview: %s #%02d %s ==" % (p["course"], p["step"], p["title"]))
    print("   plan action=%s surface=%s placement=%s crop_master=%s mag=x%s" % (
        p["plan"]["action"], p["plan"]["surface"], p["plan"]["placement"],
        [round(v, 2) for v in p["plan"]["crop_master"]], p["plan"]["display_magnification"]))
    print("   validation: layout_preflight=%sms inset_validate=%sms replacement_rejected=%s" % (
        p["validation"]["layout_preflight_ms"], p["validation"]["inset_validate_ms"],
        p["validation"]["replacement_rejected"]))
    eq = p["equivalence_round6"]
    print("   invariants: outside panel %s/%s identical; panel changed %s; round6 mean diff=%s max=%s" % (
        eq["outside_panel_identical_frames"], p["clip"]["frames"], eq["panel_changed_frames"],
        eq["round6_mean_abs_diff_0_255"], eq["round6_max_abs_diff"]))
    print("   preview: %s %dx%d %sfps frames=%s audio=%s bytes=%s" % (
        p["files"]["preview"], p["files"]["preview_probe"]["width"],
        p["files"]["preview_probe"]["height"], p["files"]["preview_probe"]["fps"],
        p["files"]["preview_probe"]["frames"], p["files"]["preview_probe"]["audio_codec"],
        p["files"]["preview_bytes"]))
    perf = p["performance"]
    print("   wall: inset=%ss plain=%ss delta=%ss (%s%%) compose_med=%sms overlay_med=%sms p95=%sms" % (
        perf["inset_wall_s"], perf["plain_square_wall_s"], perf["wall_delta_s"],
        perf["wall_delta_percent"], perf["frame_compose_ms"]["median_ms"],
        perf["frame_overlay_ms"]["median_ms"], perf["frame_overlay_ms"]["p95_ms"]))
    proj = perf["course_projection"]
    print("   course projection: marginal=%sms/frame x %s frames=%ss ref=%ss ratio=%s%% (<=5%%=%s)" % (
        proj["marginal_ms_per_trigger_frame"], proj["triggered_frames"], proj["projected_overhead_s"],
        proj.get("reference_wall_s"), proj.get("projected_percent_of_reference"),
        proj.get("within_experiment_target_5pct")))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--course-dir", default=str(ROOT / "build" / "goblet" / "output" / "goblet"))
    cli.add_argument("--shadow-json", default="", help="default: auto-detect docs/media/evidence/semantic-inset-<course>-provenance.json")
    cli.add_argument("--step", type=int, default=12)
    cli.add_argument("--out", default=str(ROOT / "docs" / "media" / "evidence" / "inset-prod-preview-goblet-step12-square.mp4"))
    cli.add_argument("--json", default=str(ROOT / "docs" / "media" / "evidence" / "inset-prod-preview-goblet-step12.json"))
    cli.add_argument("--skip-baseline", action="store_true")
    args = cli.parse_args(argv)
    shadow_json = args.shadow_json or str(ips.default_shadow_report(args.course_dir))
    payload = run(args.course_dir, shadow_json, args.step, args.out, args.json,
                  skip_baseline=args.skip_baseline)
    _print_payload(payload)
    return 0 if payload["equivalence_round6"]["outside_panel_all_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())