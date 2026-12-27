#!/usr/bin/env python3
"""Inspect archived native Arachne lessons; explicitly render a bounded scratch sample.

Default/--plan checks original source, native registration and archived teaching
via arachne_full. It creates no persistent files unless --out is explicitly given,
and never starts Node, Chromium, the Arachne service, or a renderer. Sample indices
are 1-based inclusive native reveal states, not fabricated individual GUI events.
Repeat --chapter for independent read-only plans from one validated derivation.
Render a range at a time so disjoint chapters are never concatenated as a continuous recording.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import struct
import sys
import tempfile

import arachne_full as full

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "arachne-preview-plan-v1"
SAMPLE_DEFAULT = 5
SAMPLE_MAX = 24
FPS = 24


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gui_kind(step):
    """Describe only the archived menu evidence; no guessed shortcuts."""
    gui = step["gui"]
    require(gui["status"] == "candidate-not-executed" and gui["material"]["status"] == "not-verified"
            and "keys" not in gui, "unexpected/verified GUI status; preview cannot promote it")
    menu = gui.get("menu")
    require(menu is None or (isinstance(menu, list) and all(isinstance(x, str) for x in menu)),
            "invalid archived GUI menu candidate")
    return "direct-menu-candidate" if menu else "direct-entry-unsupported"


def range_suggestions(first, last):
    """Independent ranges in a chapter, each at most five actual states."""
    if first is None:
        return {}
    width = min(SAMPLE_DEFAULT, last - first + 1)
    # e.g. one-stage chapter: all three suggest the same single actual state.
    mid = first + (last - first) // 2
    middle_start = max(first, min(last - width + 1, mid - (width - 1) // 2))
    return {
        "beginning": [first, first + width - 1],
        "middle": [middle_start, middle_start + width - 1],
        "end": [last - width + 1, last],
    }


def steps_and_index(data):
    records = []
    chapters = []
    previous = 0
    for c in data["chapters"]:
        last = c["endPartCount"]
        count = c["partCount"]
        require(last == previous + count, "invalid native chapter sequence")
        first = previous + 1 if count else None
        end = last if count else None
        members = data["steps"][previous:last]
        require(len(members) == count and all(x["chapter"] == c["index"] for x in members),
                "native chapter membership mismatch")
        statuses = [gui_kind(x) for x in members]
        chapters.append({
            "chapter": c["index"], "title": c["title"],
            "kind": "archived-native-batch" if count else "native-empty-project",
            "revision": c["revision"], "firstStep": first, "lastStep": end,
            "states": count, "endPartCount": last,
            "guiCounts": dict(Counter(statuses)), "chapterCue": c.get("chapterCue", ""),
            "suggestedRanges": range_suggestions(first, end)
        })
        for i, (s, status) in enumerate(zip(members, statuses, strict=True), previous + 1):
            records.append({
                "step": i, "chapter": c["index"], "chapterTitle": s["chapterTitle"],
                "kind": "derived-native-part-reveal", "name": s["name"], "node": s["node"],
                "params": s["params"], "provenance": s["provenance"],
                "guiStatus": status, "guiMenuCandidate": s["gui"].get("menu"),
                "archivedGuiStatus": s["gui"]["status"], "guiVerified": False,
                "guiTransformCandidates": {k: s["gui"][k] for k in ("positionXYZ_Zup_m", "dimensionsXYZ_Zup_m", "rotationXYZ_Zup_deg") if k in s["gui"]},
                "archivedStandaloneCLI": s.get("teaching", {}).get("singlePartCLI"),
                "perPartReplayVerified": s.get("teaching", {}).get("perPartReplayVerified", False),
                "visualScope": s["status"]
            })
        previous = last
    require(previous == len(data["steps"]) == len(records), "native chapter index incomplete")
    annex = data.get("glassAnnex")
    if annex:
        i = len(records) + 1
        ch = annex["chapter"]
        require(ch == chapters[-1]["chapter"] + 1, "glass annex chapter index mismatch")
        chapters.append({
            "chapter": ch, "title": annex["chapterTitle"],
            "kind": annex["kind"], "revision": None, "firstStep": i, "lastStep": i,
            "states": 1, "endPartCount": previous, "guiCounts": {"direct-material-edit-unsupported": 1},
            "chapterCue": "单一材质派生后导入；几何数量不变，不是 GUI 材质操作录屏。",
            "suggestedRanges": range_suggestions(i, i)
        })
        records.append({
            "step": i, "chapter": ch, "chapterTitle": annex["chapterTitle"],
            "kind": annex["kind"], "name": annex["derivedMaterial"]["name"], "node": None,
            "affectedNodes": len(annex["nodeIndices"]), "guiStatus": "direct-material-edit-unsupported",
            "guiMenuCandidate": None, "guiVerified": False, "visualScope": annex["status"]
        })
    return records, chapters


def resolve_range(total, chapters, chapter=None, start=None, end=None):
    require(total > 0, "no native states available")
    first, last = 1, total
    if chapter is not None:
        matching = [c for c in chapters if c["chapter"] == chapter]
        require(len(matching) == 1, f"unknown chapter: {chapter}")
        first, last = matching[0]["firstStep"], matching[0]["lastStep"]
        require(first is not None, "empty-project chapter has no reveal states")
    if start is None:
        require(end is None, "--end requires --start to avoid unexpectedly large sampling")
        start = first
    if end is None:
        end = min(last, start + SAMPLE_DEFAULT - 1)
    require(first <= start <= end <= last, f"invalid 1-based inclusive range {start}..{end}; allowed {first}..{last}")
    require(end - start + 1 <= SAMPLE_MAX, f"preview range exceeds {SAMPLE_MAX} states; choose a shorter contiguous sample")
    require(not (start == 1 and end == total), "preview must be a subset, not full-scene rendering")
    return start, end


def validate_settings(width, height, seconds, startup, per_state):
    require(all(isinstance(n, int) and n >= 240 and n % 2 == 0 for n in (width, height)),
            "sample width/height must be even integers >= 240")
    require(math.isfinite(seconds) and seconds > 0 and float(seconds * FPS).is_integer(),
            "--seconds-per-part must be a positive multiple of 1/24 s")
    require(all(math.isfinite(x) and x >= 0 for x in (startup, per_state)),
            "budget seconds must be finite and non-negative")


def _scene_index(data):
    records, chapters = steps_and_index(data)
    return records, chapters, dict(Counter(r["guiStatus"] for r in records))


def build_plan(data, proof, **selection):
    return _select_plan(data, proof, _scene_index(data), **selection)


def _select_plan(data, proof, index, *, chapter=None, start=None, end=None, width=960, height=540,
                 seconds=1.0, startup=60.0, per_state=10.0):
    validate_settings(width, height, seconds, startup, per_state)
    records, chapters, gui_counts = index
    total = len(records)
    start, end = resolve_range(total, chapters, chapter, start, end)
    selected = records[start - 1:end]
    count = len(selected)
    return {
        "schema": SCHEMA, "mode": "inspect-plan", "noRenderingPerformed": True,
        "scene": data["scene"], "title": data["title"], "parts": len(data["steps"]),
        "chapters": chapters, "totalRevealStates": total,
        "sourceProof": proof,
        "selection": {
            "firstStep": start, "lastStep": end, "states": count, "chapterFilter": chapter,
            "steps": selected, "guiCounts": dict(Counter(r["guiStatus"] for r in selected)),
            "allSceneGuiCounts": gui_counts,
        },
        "renderBudget": {
            "width": width, "height": height, "fps": FPS, "secondsPerState": seconds,
            "encodedFrameCount": count * round(seconds * FPS),
            "exactSamplePlaybackSeconds": count * seconds,
            "illustrativeStartupSeconds": startup,
            "illustrativeCaptureSecondsPerState": per_state,
            "estimatedSampleSecondsBeforeEncoding": startup + per_state * count,
            "estimatedFullSceneSecondsBeforeEncoding": startup + per_state * total,
            "basis": "Adjustable planning assumptions only (default 60s startup + 10s/state); not a measured V8 speed guarantee. Actual GPU, scene coverage, encoding and native load costs vary."
        },
        "limits": {
            "historicalIndividualRecording": False, "guiVerified": False,
            "guiStatusDefinitions": {
                "direct-menu-candidate": "The archived tutorial names a possible menu path, not executed or verified.",
                "direct-entry-unsupported": "No direct archived GUI menu mapping; this does not prove GUI impossibility. Candidate transforms are still unverified.",
                "direct-material-edit-unsupported": "The annex records a material derivation and native import, not a verified GUI edit."
            },
            "nativeRenderingRequiresExplicitSample": True, "maxContiguousSampleStates": SAMPLE_MAX,
            "glassAnnexPresent": bool(data.get("glassAnnex")),
            "glassScope": "Native renderer must verify appropriate opaque/derived state; no false prior transparency." if data.get("glassAnnex") else None
        }
    }


def derive_plans(root, scene, temp_output, *, chapters, **selection):
    """One fresh validated derivation, multiple independent plans; no persistent cache."""
    chapters = tuple(chapters)
    require(bool(chapters), "at least one chapter selection is required")
    require(len(chapters) == 1 or (selection.get("start") is None and selection.get("end") is None),
            "multiple chapter plans cannot be combined with --start/--end")
    catalog = Path(root) / full.BASE / "catalog.json"
    catalog_sha = full.sha(catalog.read_bytes())
    proof = full.derive(root, scene, temp_output)
    require(full.sha(catalog.read_bytes()) == catalog_sha, "original gallery catalog changed during inspection")
    data = json.loads((Path(temp_output) / "steps.json").read_bytes())
    proof = {**proof, "catalogSha256": catalog_sha}
    index = _scene_index(data)
    # Copy only the small selected plans, never the entire scene for each chapter.
    plans = [_select_plan(data, proof, index, chapter=chapter, **selection) for chapter in chapters]
    return [deepcopy(plan) for plan in plans] if len(plans) > 1 else plans


def derive_plan(root, scene, temp_output, **selection):
    chapter = selection.pop("chapter", None)
    return derive_plans(root, scene, temp_output, chapters=(chapter,), **selection)[0]


def inspect_plan(root, scene, **selection):
    # A throw-away validated derivation, never a persistent repository write.
    with tempfile.TemporaryDirectory(prefix="arachne-preview-") as tmp:
        return derive_plan(root, scene, Path(tmp) / "verified", **selection)


def fresh_scratch(root, out):
    raw = Path(out)
    require(not raw.is_symlink(), "--out must not be a symbolic link")
    root, out = Path(root).resolve(), raw.resolve()
    for protected in {root, ROOT.resolve()}:
        require(not out.is_relative_to(protected) and not protected.is_relative_to(out),
                "--out must be a fresh scratch path outside the repository (not an ancestor)")
    require(not out.exists() and not out.is_symlink(), "--out already exists; choose a fresh scratch path")
    return out


def renderer_command(root, scene, derived, render_out, runtime_descriptor, descriptor_file, v8_dir, plan):
    """Construct one bounded call to the shared native renderer (no separate renderer)."""
    settings = plan["renderBudget"]
    select = plan["selection"]
    renderer = ROOT / "scripts" / "arachne_native_render.mjs"
    archive = Path(root).resolve() / full.BASE / full.safe_scene_id(scene) / "scene.arcd"
    return [
        runtime_descriptor["node"], str(renderer), "--mode", "legacy-fixed",
        "--input", str(Path(derived).resolve()), "--archive", str(archive),
        "--out", str(Path(render_out).resolve()), "--runtime", runtime_descriptor["resources"],
        "--runtime-descriptor", str(Path(descriptor_file).resolve()),
        "--v8-dir", str(Path(v8_dir).resolve()),
        "--start", str(select["firstStep"]), "--end", str(select["lastStep"]),
        "--width", str(settings["width"]), "--height", str(settings["height"]),
        "--seconds-per-part", str(settings["secondsPerState"]),
    ]


def verify_sample_manifest(render_out, plan):
    manifest = json.loads((Path(render_out) / "frame-manifest.json").read_bytes())
    select = plan["selection"]
    bounds = list(range(select["firstStep"], select["lastStep"] + 1))
    require(manifest.get("status") == "passed", "native sample manifest did not pass")
    require(manifest.get("range") == {"start": bounds[0], "end": bounds[-1]}, "native sample manifest range mismatch")
    require(manifest.get("complete") is False, "bounded preview cannot be marked full-scene complete")
    require([x["step"] for x in manifest["frames"]] == bounds,
            "native sample frame indices do not match the planned inclusive range")
    require(all(manifest.get(k) == len(bounds) for k in ("renderedDistinctStates", "renderedSteps", "frameCount")),
            "native sample state count mismatch")
    require(manifest.get("encodedFrameCount") == plan["renderBudget"]["encodedFrameCount"],
            "native sample frame count mismatch")
    require(all(manifest.get(key) == plan["renderBudget"][key] for key in ("width", "height", "fps")),
            "native sample output resolution/FPS mismatch")
    require(manifest.get("source", {}).get("stepsSha256") == plan["sourceProof"]["stepsSha256"],
            "native sample source step hash mismatch")
    require(manifest.get("source", {}).get("glbSha256") == plan["sourceProof"]["glbSha256"],
            "native sample source GLB hash mismatch")
    require(manifest.get("source", {}).get("archiveSha256") == plan["sourceProof"]["catalogInputs"]["scene.arcd"]["sha256"],
            "native sample source archive hash mismatch")
    # Verify actual emitted file bytes, not only a claimed manifest.
    output = Path(render_out).resolve()
    for frame in manifest["frames"]:
        expected_file = f"frames/{frame['step']:06d}.png"
        require(frame.get("file") == expected_file, "native sample frame filename mismatch")
        file = (output / expected_file).resolve()
        require(file.is_relative_to(output), "native sample PNG escapes output")
        png = file.read_bytes()
        require(full.sha(png) == frame.get("sha256"), "native sample PNG hash mismatch")
        # Verify actual dimensions without pulling in Pillow or launching FFprobe.
        require(len(png) >= 33 and png[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                and struct.unpack_from(">II", png, 16) == (plan["renderBudget"]["width"], plan["renderBudget"]["height"]),
                "native sample PNG extent mismatch")
    video = manifest.get("video", {})
    require(video.get("file") == "lesson.mp4", "native sample video filename mismatch")
    video_file = (output / "lesson.mp4").resolve()
    require(video_file.is_relative_to(output), "native sample video escapes output")
    video_bytes = video_file.read_bytes()
    require(bool(video_bytes), "native sample video is empty")
    require(len(video_bytes) == video.get("bytes") and full.sha(video_bytes) == video.get("sha256"),
            "native sample MP4 hash/size mismatch")
    return manifest


def verify_original_inputs(root, scene, proof):
    """Check catalog-pinned archives again immediately before and after sampling."""
    gallery = Path(root) / full.BASE
    if "catalogSha256" in proof:
        require(full.sha((gallery / "catalog.json").read_bytes()) == proof["catalogSha256"],
                "original gallery catalog changed during sampling")
    base = (gallery / full.safe_scene_id(scene)).resolve()
    for name, pin in proof["catalogInputs"].items():
        require(name in {"source.zip", "scene.arcd", "tutorial.zip"}, "unexpected original input filename")
        file = (base / name).resolve()
        require(file.is_relative_to(base), "original input escapes the gallery scene")
        data = file.read_bytes()
        require(len(data) == pin["size"] and full.sha(data) == pin["sha256"],
                f"original archive changed during sampling: {name}")


def render_sample(root, scene, derived, out, runtime_path, v8_dir, plan, node_path=None):
    # Runtime discovery/CLI version checking intentionally occurs only here.
    import arachne_runtime
    runtime = arachne_runtime.resolve_runtime(runtime_path, node=node_path)
    require((Path(v8_dir) / "lesson-visuals.mjs").is_file(), "--v8-dir must contain the actual external V8 lesson-visuals.mjs")
    for protected in (Path(runtime_path).resolve(), Path(runtime["resources"]).resolve(),
                      Path(v8_dir).resolve(), Path(derived).resolve()):
        require(not out.resolve().is_relative_to(protected) and not protected.is_relative_to(out.resolve()),
                "--out must not overlap runtime, external V8 sources or temporary verified input")
    verify_original_inputs(root, scene, plan["sourceProof"])
    out.mkdir(parents=True, exist_ok=False)
    render_out = out / "render"
    descriptor_file = out / "runtime-descriptor.json"
    descriptor_file.write_bytes(full.json_bytes(runtime))
    (out / "preview-plan.json").write_bytes(full.json_bytes(plan))
    status_file = out / "preview-result.json"
    status = {"status": "rendering", "renderDirectory": "render", "plan": "preview-plan.json"}
    status_file.write_bytes(full.json_bytes(status))
    cmd = renderer_command(root, scene, derived, render_out, runtime, descriptor_file, v8_dir, plan)
    try:
        # Child is the sole render invocation; its stdout/stderr stays visible.
        subprocess.run(cmd, check=True)
        manifest = verify_sample_manifest(render_out, plan)
        status.update(status="passed", renderedStates=len(manifest["frames"]), manifest="render/frame-manifest.json",
                      runtimeDescriptor="runtime-descriptor.json")
    except Exception as exc:
        status.update(status="failed", error=str(exc))
        raise
    finally:
        # Even a child that fails midway must leave archived files untouched.
        try:
            verify_original_inputs(root, scene, plan["sourceProof"])
            status["sourceArchivesUnchanged"] = True
        except Exception as exc:
            status.update(status="failed", sourceArchivesUnchanged=False, sourceIntegrityError=str(exc))
            raise
        finally:
            status_file.write_bytes(full.json_bytes(status))
    return status


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=ROOT, help="BAMS checkout containing archived Arachne gallery sources")
    p.add_argument("--scene", required=True, type=full.safe_scene_id, help="unique published catalog scene id")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="read-only validated plan (default); no renderer")
    mode.add_argument("--sample", action="store_true", help="explicitly render one contiguous scratch range using the native renderer")
    p.add_argument("--chapter", type=int, action="append", help="restrict range; repeat for independent plans from one validation (plan only)")
    p.add_argument("--start", type=int, help="absolute 1-based first reveal state (default: first state of requested chapter or scene)")
    p.add_argument("--end", type=int, help="inclusive last state; requires --start (default: up to five states)")
    p.add_argument("--width", type=int, default=960)
    p.add_argument("--height", type=int, default=540)
    p.add_argument("--seconds-per-part", type=float, default=1.0, help="playback seconds per reveal state; multiple of 1/24")
    p.add_argument("--startup-budget-seconds", type=float, default=60.0)
    p.add_argument("--capture-budget-seconds", type=float, default=10.0)
    p.add_argument("--out", type=Path, help="fresh external scratch directory (required for --sample; optional plan JSON)")
    p.add_argument("--runtime", type=Path, help="official packaged runtime resources directory (sample only)")
    p.add_argument("--node", type=Path, help="explicit pinned Node executable (sample only; Windows may require it)")
    p.add_argument("--v8-dir", type=Path, help="external V8 lesson-visuals.mjs directory (sample only)")
    args = p.parse_args(argv)
    try:
        require(not args.sample or all(x is not None for x in (args.out, args.runtime, args.v8_dir)),
                "--sample requires --out, --runtime and --v8-dir")
        chapters = args.chapter or [None]
        require(not args.sample or len(chapters) == 1, "--sample requires a single chapter")
        out = fresh_scratch(args.root, args.out) if args.out is not None else None
        kwargs = dict(start=args.start, end=args.end, width=args.width, height=args.height,
                      seconds=args.seconds_per_part, startup=args.startup_budget_seconds, per_state=args.capture_budget_seconds)
        validate_settings(args.width, args.height, args.seconds_per_part, args.startup_budget_seconds, args.capture_budget_seconds)
        with tempfile.TemporaryDirectory(prefix="arachne-preview-") as tmp:
            derived = Path(tmp) / "verified"
            plans = derive_plans(args.root, args.scene, derived, chapters=chapters, **kwargs)
            # Preserve the single-plan command contract. Repeated chapter selection
            # yields a JSON array of independent plans, never a concatenated render.
            plan = plans[0] if len(plans) == 1 else plans
            if args.sample:
                status = render_sample(args.root, args.scene, derived, out, args.runtime, args.v8_dir, plan, node_path=args.node)
                print(json.dumps(status, ensure_ascii=False, indent=2))
            else:
                if out is not None:
                    out.mkdir(parents=True, exist_ok=False)
                    (out / "preview-plan.json").write_bytes(full.json_bytes(plan))
                print(json.dumps(plan, ensure_ascii=False, indent=2))
    except (ValueError, OSError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
        # No mutation/retry fallback, and no escalation to full render.
        p.exit(2, f"preview error: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
