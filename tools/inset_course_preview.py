"""Round-8 opt-in full-course square preview with add_inset on triggered steps.

Reads an already-built course and its round-5 shadow report, admits only ``add_inset``
square plans, validates them before spawning ffmpeg, then encodes the whole square share
batch twice from the existing master video: once plain (production baseline) and once with
``share.encode_square_with_merged_inset``.  Only triggered steps open an extra tiny source-crop
decoder stream; all other steps follow the default path.

The tool records same-run wall-clock delta, per-frame overlay/read costs, frame-level
outside-panel identity, per-step file identity for untouched steps, and output probes.
It does not change the default build/share path, trigger set, or render pipeline, and it
does not claim a teaching-effect score.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

from PIL import ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import detail_inset  # noqa: E402
import inset_production_preview as ipp  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402


def plans_from_report(report, course, steps=None):
    """Return add_inset square plans from a shadow report; reject non-add actions."""
    if steps:
        wanted = [int(s) for s in steps]
    else:
        wanted = [int(r["step"]) for r in report.get("steps_detail", [])
                  if r.get("triggered") and r.get("recommended_action") == "add_inset"]
    if not wanted:
        raise detail_inset.DetailInsetError("no add_inset triggered steps selected")
    return [ipp.plan_from_shadow_report(report, step, course) for step in wanted]


def _sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify_outputs(plain_dir, inset_dir, steps, triggered_steps, full_plain, full_inset,
                    total_frames):
    plain_probe = ipp._probe_video(full_plain)
    inset_probe = ipp._probe_video(full_inset)
    for probe in (plain_probe, inset_probe):
        if probe["frames"] != total_frames:
            raise RuntimeError("full square frames %s != expected %s" % (probe["frames"], total_frames))
        if (probe["width"], probe["height"], probe["pix_fmt"]) != (1080, 1080, "yuv420p"):
            raise RuntimeError("unexpected full square properties: %r" % (probe,))
        if probe["audio_codec"] != "aac":
            raise RuntimeError("missing AAC audio in full square output: %r" % (probe,))
    untouched = []
    touched = []
    for st in steps:
        idx = int(st["index"]) + 1
        name = "step-%02d.mp4" % idx
        same = _sha256(Path(plain_dir) / name) == _sha256(Path(inset_dir) / name)
        if idx in triggered_steps:
            touched.append({"step": idx, "bytes_differ": not same,
                            "plain_bytes": (Path(plain_dir) / name).stat().st_size,
                            "inset_bytes": (Path(inset_dir) / name).stat().st_size})
        else:
            untouched.append({"step": idx, "bytes_identical": same})
    return {
        "full_plain_probe": plain_probe,
        "full_inset_probe": inset_probe,
        "full_plain_bytes": Path(full_plain).stat().st_size,
        "full_inset_bytes": Path(full_inset).stat().st_size,
        "full_bytes_differ": _sha256(full_plain) != _sha256(full_inset),
        "untouched_steps": len(untouched),
        "untouched_bytes_identical": sum(1 for x in untouched if x["bytes_identical"]),
        "untouched_all_bytes_identical": all(x["bytes_identical"] for x in untouched),
        "triggered_files": touched,
        "triggered_files_all_differ": all(x["bytes_differ"] for x in touched),
    }


def run(course_dir, shadow_json, steps, json_path):
    course_dir = Path(course_dir).resolve()
    meta = json.loads((course_dir / "lesson.meta.json").read_text(encoding="utf8"))
    video = course_dir / "lesson.mp4"
    if not video.exists():
        raise FileNotFoundError(video)
    report = json.loads(Path(shadow_json).read_text(encoding="utf8"))
    course_name = meta.get("course") or course_dir.name
    share.set_theme(theme.from_meta(meta.get("theme")))
    steps_meta = meta["steps"]
    total = len(steps_meta)
    selected_plans = plans_from_report(report, course_name, steps)
    triggered_steps = sorted(int(p["step"]) for p in selected_plans)
    if len(set(triggered_steps)) != len(triggered_steps):
        raise detail_inset.DetailInsetError("duplicate inset steps selected")

    t0 = time.perf_counter()
    share.layout_preflight(meta, "square", theme_doc=share.THEME, measure=share._measure,
                           pixel_size=share._pixel_size)
    preflight_ms = (time.perf_counter() - t0) * 1000.0
    t0 = time.perf_counter()
    validated = {}
    for plan in selected_plans:
        if meta["steps"][plan["step"] - 1].get("title") != plan.get("title"):
            raise detail_inset.DetailInsetError(
                "plan title disagrees with lesson.meta.json at step %d" % plan["step"])
        validated[plan["step"]] = detail_inset.validate_add_inset_plan(
            meta, plan, total, share._measure, share._pixel_size)
    validate_ms = (time.perf_counter() - t0) * 1000.0
    plan_by_step = {p["step"]: p for p in selected_plans}

    masks = {}
    for step_no, plan in validated.items():
        px, py, size = (int(round(plan["placement"][k])) for k in ("x", "y", "size"))
        panel = (px, py, px + size, py + size)
        strips = [(0, 0, 1080, py), (0, py + size, 1080, 1080),
                  (0, py, px, py + size), (px + size, py, 1080, py + size)]
        strips = [box for box in strips if box[2] > box[0] and box[3] > box[1]]
        masks[step_no] = (strips, panel)
    equivalence = {"frames": 0, "outside_panel_identical": 0, "panel_changed": 0,
                   "callback_s": 0.0, "per_step": {s: {"frames": 0, "outside": 0, "changed": 0}
                                                    for s in triggered_steps}}

    def on_frame(step_no, local, master_crop, stage, plain_frame, frame):
        t_cb = time.perf_counter()
        strips, panel = masks[step_no]
        rec = equivalence["per_step"][step_no]
        equivalence["frames"] += 1
        rec["frames"] += 1
        if all(ImageChops.difference(plain_frame.crop(box), frame.crop(box)).getbbox() is None
               for box in strips):
            equivalence["outside_panel_identical"] += 1
            rec["outside"] += 1
        if ImageChops.difference(plain_frame.crop(panel), frame.crop(panel)).getbbox() is not None:
            equivalence["panel_changed"] += 1
            rec["changed"] += 1
        equivalence["callback_s"] += time.perf_counter() - t_cb

    fps = meta["fps"]
    plans = [(st, st["start"] / fps, st["length"] / fps) for st in steps_meta]
    total_frames = sum(int(st["length"]) for st in steps_meta)
    with tempfile.TemporaryDirectory(prefix="inset-course-preview-") as tmp:
        tmp = Path(tmp)
        plain_dir, inset_dir = tmp / "plain", tmp / "inset"
        plain_dir.mkdir()
        inset_dir.mkdir()
        plain_paths = [plain_dir / ("step-%02d.mp4" % (st["index"] + 1)) for st in steps_meta]
        inset_paths = [inset_dir / ("step-%02d.mp4" % (st["index"] + 1)) for st in steps_meta]
        plain_full, inset_full = plain_dir / "full.mp4", inset_dir / "full.mp4"

        t_start = time.perf_counter()
        plain_counts, plain_merged = share.encode_square_with_merged(
            video, plans, total, meta, plain_paths, plain_full)
        plain_wall = time.perf_counter() - t_start

        t_start = time.perf_counter()
        inset_counts, inset_merged, stats = share.encode_square_with_merged_inset(
            video, plans, total, meta, inset_paths, inset_full,
            [plan_by_step[s] for s in triggered_steps], on_frame=on_frame)
        inset_wall_with_verify = time.perf_counter() - t_start
        verify_s = equivalence["callback_s"]
        inset_wall = max(0.0, inset_wall_with_verify - verify_s)
        if plain_counts != inset_counts or plain_merged != inset_merged == total_frames:
            raise RuntimeError("plain/inset batch frame counts disagree")
        if sum(inset_counts) != total_frames:
            raise RuntimeError("per-step frame total mismatch")
        output_check = _verify_outputs(
            plain_dir, inset_dir, steps_meta, set(triggered_steps), plain_full, inset_full,
            total_frames)

    delta_s = inset_wall - plain_wall
    delta_pct = 100.0 * delta_s / plain_wall if plain_wall else None
    overlay_summary = ipp._timing_summary(stats["overlay_ms"])
    read_summary = ipp._timing_summary(stats["master_read_ms"])
    payload = {
        "kind": "semantic_inset_course_preview_r8",
        "scope": "opt-in full-course square share encode with add_inset on selected steps; default build_share untouched; zero extra GPU scene renders",
        "course": course_name,
        "steps_total": total,
        "frames_total": total_frames,
        "duration_s": round(total_frames / float(fps), 3),
        "triggered_steps": triggered_steps,
        "triggered_frames": int(stats["target_frames"]),
        "plans": [validated[s] for s in triggered_steps],
        "validation": {
            "passed": True,
            "layout_preflight_ms": round(preflight_ms, 2),
            "inset_validate_ms": round(validate_ms, 2),
            "layout_preflight": "square: passed",
            "inset_validate": "add_inset square plans: passed (real ResolvedPlan HUD regions for every local frame + baked op_hud rect per selected step)",
            "replacement_rejected": "replacement_1ring / replace_builtin_detail refused before ffmpeg",
        },
        "equivalence": {
            "frames": equivalence["frames"],
            "outside_panel_identical_frames": equivalence["outside_panel_identical"],
            "outside_panel_all_match": equivalence["outside_panel_identical"] == equivalence["frames"]
                                       == int(stats["target_frames"]),
            "panel_changed_frames": equivalence["panel_changed"],
            "per_step": {str(k): v for k, v in equivalence["per_step"].items()},
            "note": "outside panel compared against the plain square_frame built from the same stage frame; panel region compared for actual change",
        },
        "outputs": output_check,
        "performance": {
            "plain_square_wall_s": round(plain_wall, 3),
            "inset_wall_s": round(inset_wall, 3),
            "inset_wall_with_verification_s": round(inset_wall_with_verify, 3),
            "verification_callback_s": round(verify_s, 3),
            "wall_delta_s": round(delta_s, 3),
            "wall_delta_percent": round(delta_pct, 3) if delta_pct is not None else None,
            "within_experiment_target_5pct": delta_pct is not None and delta_pct <= 5.0,
            "is_hard_gate": False,
            "target_frames": int(stats["target_frames"]),
            "frame_overlay_ms": overlay_summary,
            "master_read_ms": read_summary,
            "extra_gpu_scene_renders": 0,
            "note": "same-run plain vs opt-in full-course square share encode; verification callback time subtracted from inset wall; 5% is an experiment target, not a production gate",
        },
        "guardrails": {
            "default_production_path_changed": False,
            "only_add_inset_admitted": True,
            "replacement_1ring_deferred": True,
            "gpu_scene_rerender": False,
            "display_vs_native": "reuses 960x810 master crop pixels; no native high-resolution re-render",
            "human_teaching_review": "pending; round-6 clips remain the review instrument; this preview does not claim a learning score",
        },
    }
    json_path = Path(json_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf8")
    return payload


def _print_payload(p):
    print("== course preview: %s steps=%s frames=%s ==" % (
        p["course"], p["triggered_steps"], p["triggered_frames"]))
    print("   validation: layout_preflight=%sms inset_validate=%sms" % (
        p["validation"]["layout_preflight_ms"], p["validation"]["inset_validate_ms"]))
    eq = p["equivalence"]
    print("   invariants: outside panel %s/%s; panel changed %s" % (
        eq["outside_panel_identical_frames"], eq["frames"], eq["panel_changed_frames"]))
    out = p["outputs"]
    print("   outputs: untouched bytes identical %s/%s; triggered files differ %s; full frames=%s audio=%s" % (
        out["untouched_bytes_identical"], out["untouched_steps"],
        out["triggered_files_all_differ"], out["full_inset_probe"]["frames"],
        out["full_inset_probe"]["audio_codec"]))
    perf = p["performance"]
    print("   wall: plain=%ss inset=%ss delta=%ss (%s%%) target=%s frames overlay_med=%sms read_med=%sms" % (
        perf["plain_square_wall_s"], perf["inset_wall_s"], perf["wall_delta_s"],
        perf["wall_delta_percent"], perf["target_frames"], perf["frame_overlay_ms"]["median_ms"],
        perf["master_read_ms"]["median_ms"]))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--course-dir", default=str(ROOT / "build" / "goblet" / "output" / "goblet"))
    cli.add_argument("--shadow-json", default=str(ROOT / "docs" / "media" / "evidence" / "semantic-inset-goblet.json"))
    cli.add_argument("--steps", default="", help="comma-separated 1-based steps; default all add_inset triggered")
    cli.add_argument("--json", default=str(ROOT / "docs" / "media" / "evidence" / "inset-course-preview-goblet-square.json"))
    args = cli.parse_args(argv)
    steps = [int(x) for x in args.steps.split(",") if x.strip()] if args.steps else None
    payload = run(args.course_dir, args.shadow_json, steps, args.json)
    _print_payload(payload)
    ok = (payload["equivalence"]["outside_panel_all_match"]
          and payload["outputs"]["untouched_all_bytes_identical"]
          and payload["outputs"]["triggered_files_all_differ"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
