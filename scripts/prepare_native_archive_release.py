"""Package a source-clock native archive preview as an immutable procedural Release.

Offline only: original assets must already match the canonical registered Release;
the caller supplies a freshly rendered, complete runner output. No rendering,
network calls, index mutations, or draft creation happen here.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "workbench/arachne-course")]
import archive_prefix_plan as ap
import course_artifacts as ca
import releases_index as ri
from migrate_artifact_releases import REPO, meta, require, release_assets, match
from engine.procedural_contract import load_bound
from scripts.attach_procedural_intro import hashes, probe
from tools.make_course_cover import make_cover
from tools.build_procedural_player import build_player
from PIL import Image

PIN = "590ad52aaef95db5e66cc5150ce9d190803174a6"
LEAD = 72
FPS = 24


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return meta(path)["sha256"]


def file(root, name):
    root = Path(root).resolve()
    p = root / name
    require(p.resolve() == p and p.is_relative_to(root) and p.is_file() and not p.is_symlink(),
            f"missing or unsafe evidence file: {name}")
    return p


def original_assets(root, old, folder):
    for name, expected in old["assets"].items():
        require(meta(file(folder, name)) == expected, f"old registered asset mismatch: {name}")
    cid = old["course"]
    source = file(root, f"courses/{cid}/{cid}.json")
    require(digest(source) == old["course_sha256"], "registered course source changed")
    archive, glb = file(folder, "final.arcd"), file(folder, "final.glb")
    with zipfile.ZipFile(archive) as z:
        require(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None
                and z.read("registration/model.glb") == glb.read_bytes(),
                "embedded archive GLB is not the original registered GLB")
    with zipfile.ZipFile(file(folder, "source-evidence.zip")) as z:
        names = z.namelist()
        require(len(set(names)) == len(names) and z.testzip() is None, "invalid source evidence archive")
        original = {p.relative_to(root).as_posix() for p in source.parent.rglob("*")
                    if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts and p.suffix != ".pyc"}
        require(original == set(names), "original source evidence inventory differs")
        for name in names:
            require(name.startswith(f"courses/{cid}/") and file(root, name).read_bytes() == z.read(name),
                    f"original source evidence changed: {name}")
    bound = load_bound(source, media_path=file(folder, "lesson.mp4"), require_media=True)
    require(bound["media_metrics_verified"] and bound["course"]["film"]["fps"] == FPS,
            "original procedural clock is not verified at 24fps")
    verify_pts(file(folder, "lesson.mp4"), bound["timeline"]["frames"])
    return source, bound


def relocate_plan(plan, observed):
    """Only producer-native path prefixes may differ after Actions artifact transfer."""
    plan = copy.deepcopy(plan)
    require(len(plan["rows"]) == len(observed["rows"]), "native plan row count differs")
    def relocate(old, new):
        tail = Path(new).name
        require(isinstance(old, str) and old.replace("\\", "/").endswith("/native/" + tail),
                "unexpected native plan path relocation")
        return new
    for row, generated in zip(plan["rows"], observed["rows"]):
        row["png"] = relocate(row["png"], generated["png"])
        if row.get("nativeCornerDetail") and generated.get("nativeCornerDetail"):
            row["nativeCornerDetail"]["png"] = relocate(row["nativeCornerDetail"]["png"], generated["nativeCornerDetail"]["png"])
    return plan


def verify_rebuilt_plan(plan, observed):
    """Re-derive the plan, with a strictly bounded IEEE projection exception.

    The two continuous screen-space presentation fields are calculated by
    NumPy/BLAS dot products and camera normalization, so different CPU kernels
    can change the last bits even with identical dependencies and source bytes.
    Permit at most four local binary64 ULPs, additionally capped in the field's
    native units. For dimensionless normalized axis components only, a
    cancellation result can be near zero while its arithmetic operands are
    order-one; accept at most four unit-scale ULPs, provided BOTH values and
    their difference are inside that same near-zero interval. No tolerance
    applies to world geometry/dimensions, selected nodes, ray/alpha hit anchors, source metadata, event clock, or hash receipts.
    The original plan (and its content-addressed evidence) is never rewritten.
    """
    relocated = relocate_plan(plan, observed)

    def vector(a, b, length, cap, field, *, normalized_axis=False):
        require(isinstance(a, list) and isinstance(b, list)
                and len(a) == len(b) == length,
                f"native plan projection shape differs: {field}")
        for x, y in zip(a, b):
            require(type(x) is float and type(y) is float
                    and math.isfinite(x) and math.isfinite(y),
                    f"native plan projection differs: {field}")
            delta = abs(x-y)
            # Cancellation of normalized camera basis dot products is bounded
            # by the scale of the unit-length operands, not the tiny result.
            # Do not apply this to pixel coordinates or ordinary components.
            zero = 4 * math.ulp(1.0)
            near_zero = (normalized_axis and max(abs(x), abs(y), delta) <= zero)
            require(delta <= min(cap, 4 * max(math.ulp(x), math.ulp(y)))
                    or near_zero, f"native plan projection differs: {field}")

    for row, generated in zip(relocated["rows"], observed["rows"]):
        vector(row.get("targetRect"), generated.get("targetRect"), 4, 1e-10, "targetRect")
        axes, expected_axes = row.get("axisDirections"), generated.get("axisDirections")
        require(isinstance(axes, dict) and isinstance(expected_axes, dict)
                and set(axes) == set(expected_axes) == {"X", "Y", "Z"},
                "native plan projection axes differ")
        for axis in ("X", "Y", "Z"):
            vector(axes[axis], expected_axes[axis], 2, 1e-14, f"axisDirections.{axis}",
                   normalized_axis=True)
        # ONLY in this local copy, match the independently recomputed field
        # values after validating the bounded numeric equivalence above.
        row["targetRect"] = generated["targetRect"]
        row["axisDirections"] = expected_axes
    require(relocated == observed, "native plan differs from actual source captures")


def verify_pts(video, frames):
    """Verify real frame presentation timestamps, not average rate alone.

    Read integer ticks: decimal seconds from ffprobe vary by display precision
    and release. A duplicate, shifted, or missing PTS is never a valid 24fps
    clock, even if duration, average rate, count and decoded image hash agree.
    """
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                             "-show_entries", "stream=time_base:frame=best_effort_timestamp",
                             "-of", "json", str(video)], capture_output=True, check=True, timeout=120)
    data = json.loads(result.stdout)
    streams, rows = data.get("streams", []), data.get("frames", [])
    require(len(streams) == 1 and len(rows) == frames, "native frame PTS inventory differs")
    try:
        time_base = Fraction(streams[0]["time_base"])
        pts = [int(row["best_effort_timestamp"]) for row in rows]
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("native frame PTS unavailable") from exc
    require(time_base > 0 and all(t * time_base == Fraction(i, FPS) for i, t in enumerate(pts)),
            "native video frame PTS differs from source clock")


def verify_sequence(intro, body, combined, binding, frames):
    info = [probe(p) for p in (intro, body, combined)]
    for s, n in zip(info, (LEAD, frames, LEAD + frames)):
        require(s["codec_name"] == "h264" and s["pix_fmt"] == "yuv420p"
                and Fraction(s["avg_frame_rate"]) == FPS and int(s["nb_frames"]) == n
                and abs(float(s["duration"]) - n / FPS) <= .001, "native video frame clock differs")
    require(all(len({s[k] for s in info}) == 1 for k in ("width", "height", "time_base")),
            "native video stream geometry differs")
    for movie, count in zip((intro, body, combined), (LEAD, frames, LEAD + frames)):
        verify_pts(movie, count)
    require(binding == {
        "schema": "bams-procedural-intro-v1", "status": "passed", "fps": FPS,
        "leadFrames": LEAD, "geometryFrames": frames, "totalFrames": LEAD + frames,
        "seconds": (LEAD + frames) / FPS, "introSha256": digest(intro),
        "geometrySha256": digest(body), "videoSha256": digest(combined),
        "videoBytes": combined.stat().st_size, "decodedFramesIdentical": LEAD + frames,
        "decodedGeometryFramesIdentical": frames,
        "mode": "stream-copy; decoded frame hashes matched exactly"
    }, "native intro binding differs")
    a, b, c = (hashes(p) for p in (intro, body, combined))
    require(len(a) == LEAD and len(b) == frames and c == a + b,
            "combined movie does not preserve actual decoded intro/body frames")


def verify_decoded(video, frames, samples, *, box=False):
    """Re-decode all frames, comparing each source sample to its actual composite."""
    w, h = 96, 54
    pixels = w * h * 3
    # Stream frames rather than retaining a full movie in memory.
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", str(video),
           "-map", "0:v:0", "-fps_mode:v", "passthrough", "-frames:v", str(frames + 1),
           "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"]
    count = 0
    worst = 0.0
    cache = {}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while im := proc.stdout.read(pixels):
                require(len(im) == pixels, "truncated decoded native image")
                if count in samples:
                    image = Path(samples[count])
                    if image not in cache:
                        with Image.open(image) as ref:
                            cache[image] = ref.convert("RGB").resize((w, h),
                                Image.Resampling.BOX if box else Image.Resampling.BICUBIC).tobytes()
                    worst = max(worst, sum(abs(a-b) for a, b in zip(im, cache[image])) / pixels)
                count += 1
            require(proc.wait(timeout=30) == 0 and count == frames and all(0 <= i < count for i in samples),
                    "decoded native image count differs")
        finally:
            if proc.poll() is None:
                proc.kill()
    require(worst < 8, "decoded video differs from retained composites")
    return worst


def verify_fitted_camera(n, rb):
    """Check the explicitly new common fitted camera, never a historical view."""
    require(n["profile"] == "fitted-oblique" and rb.get("sourceCameraReportSha256") is None
            and "historicalRecoveryManifestSha256" not in rb and "playerReportSha256" not in rb,
            "fresh fitted camera falsely claims historical source")
    plan = n["cameraPlan"]
    require(plan.get("basis") == "common camera fitted to real union of prefix model bounds, eye distance within every native radius control bound"
            and not {"sourceNativeReportSha256", "sourceArchiveSha256", "historicalRecoveryManifestSha256"} & plan.keys(),
            "fitted camera provenance differs")
    def finite_num(x):
        return type(x) in (int, float) and math.isfinite(x)
    def vector3(x):
        return isinstance(x, list) and len(x) == 3 and all(finite_num(v) for v in x)
    def equal(a, b):
        return abs(a-b) <= 1e-6
    def camera(c):
        return isinstance(c, dict) and c.get("projection") == "orthographic" and all(vector3(c.get(k)) for k in ("eye", "target", "up")) \
            and finite_num(c.get("fov")) and finite_num(c.get("orthoHeight")) and c["orthoHeight"] > 0
    requested = plan.get("camera")
    require(camera(requested) and requested["fov"] == 35 and
            all(finite_num(plan.get(k)) for k in ("distance", "smallestRadius", "requestedDistance", "maxDepth")),
            "invalid fitted camera dimensions")
    bounds = plan.get("bounds", {})
    low, high = bounds.get("min"), bounds.get("max")
    require(vector3(low) and vector3(high) and all(a <= b for a, b in zip(low, high, strict=True))
            and all(equal(v, (a+b)/2) for v, a, b in zip(requested["target"], low, high, strict=True))
            and plan["smallestRadius"] >= .001 and plan["distance"] > plan["maxDepth"] + .002
            and equal(plan["requestedDistance"], max(.2, math.dist(low, high)*3))
            and equal(plan["distance"], min(plan["requestedDistance"], plan["smallestRadius"]*35))
            and equal(math.dist(requested["eye"], requested["target"]), plan["distance"]),
            "fitted camera bounds/distance differ")
    # Re-derive the captured profile's deterministic orientation and framing
    # from its bound union box; no arbitrary custom camera may masquerade
    # as the fitted profile.
    back_norm = math.sqrt(.8**2 + .85**2 + 1.35**2)
    back = [.8/back_norm, .85/back_norm, 1.35/back_norm]
    right_norm = math.hypot(back[0], back[2])
    right = [back[2]/right_norm, 0., -back[0]/right_norm]
    up = [back[1]*right[2]-back[2]*right[1],
          back[2]*right[0]-back[0]*right[2],
          back[0]*right[1]-back[1]*right[0]]
    center = requested["target"]
    corners = [[x-center[0], y-center[1], z-center[2]]
               for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]
    def dot(x, y):
        return sum(a*b for a, b in zip(x, y, strict=True))
    max_x = max(abs(dot(c, right)) for c in corners)
    max_y = max(abs(dot(c, up)) for c in corners)
    require(all(equal(v, c+b*plan["distance"]) for v,c,b in zip(requested["eye"], center, back, strict=True))
            and all(equal(a,b) for a,b in zip(requested["up"], up, strict=True))
            and equal(plan["maxDepth"], max(dot(c, back) for c in corners))
            and equal(requested["orthoHeight"], 2*max(max_y, max_x*n["height"]/n["width"])/.72),
            "fitted camera projection differs from its union bounds")
    for row in n["rows"]:
        actual = row.get("camera")
        require(camera(actual) and all(equal(a, b) for k in ("eye", "target", "up")
                    for a, b in zip(requested[k], actual[k], strict=True))
                and equal(requested["orthoHeight"], actual["orthoHeight"])
                and equal(requested["fov"], actual["fov"]),
                "fresh fitted camera readback differs from its plan")


def verify_preview(source, bound, originals, preview, title, *, recovery=None,
                   archive_camera_report=None, fresh=False, fresh_camera=False):
    """Verify the common archive render, independently of its teaching clock.

    An existing Release retains its original bound source film and event clock.
    A first archive publication instead derives its teaching clock from the
    verified native replay plan and may reuse the original camera readbacks,
    never the historical timestamp or authoring receipts.
    """
    at = lambda name: file(preview, name)
    archive = file(originals, "final.arcd")
    glb = file(originals, "final.glb")
    require(digest(at("final.glb")) == digest(glb), "preview source GLB changed")
    plan = read(at("plan.json"))
    require((fresh and recovery is None and (bool(archive_camera_report) != bool(fresh_camera))
             and ((source is None) == (bound is None)))
            or (not fresh and not fresh_camera and archive_camera_report is None and source is not None and bound is not None),
            "archive first publication and historical source timing are distinct")
    rebuilt = ap.build(archive, preview, title)
    if fresh:
        require("sourceTiming" not in plan and "referencePacing" not in plan,
                "first publication requires its own derived teaching clock")
        frames = rebuilt["sourceFrames"]
        if bound is not None:
            # The freshly generated course may be supplied by the packager;
            # it must describe these actual new rows and sampling intervals.
            timeline, events = bound["timeline"], bound["events"]
            require(timeline["frames"] == frames and timeline["fps"] == FPS
                    and len(events) == len(timeline["shots"]) == len(plan["rows"])
                    and all(shot["step"] == event["index"] == row["eventIndex"]
                            and shot["frame"] == row["sourceFrame"]
                            and event.get("checkpointSha256") == row["checkpointSha256"]
                            and event.get("nativeType") == row["nativeType"]
                            for shot, event, row in zip(timeline["shots"], events, plan["rows"], strict=True)),
                    "first publication course does not bind the derived native clock")
    else:
        original = file(originals, "lesson.mp4")
        rebuilt = ap.bind_source_timing(rebuilt, source, original, source_semantics=True,
                                        recovered_native_evidence=recovery)
        frames = bound["timeline"]["frames"]
    rebuilt = json.loads(json.dumps(rebuilt))  # in-memory tuples vs persisted JSON arrays
    verify_rebuilt_plan(plan, rebuilt)
    require(plan["sourceFrames"] == frames and plan["fps"] == FPS
            and (plan["width"], plan["height"]) == (960, 540), "unsupported source capture extent/clock")
    r, n = read(at("replay.json")), read(at("native/capture.json"))
    rb = read(at("runtime-binding.json"))
    chain = {"sourceArchiveSha256": digest(archive), "sourceGLBSha256": digest(glb),
             "replayReportSha256": digest(at("replay.json")), "nativeReportSha256": digest(at("native/capture.json")),
             "planSha256": digest(at("plan.json")),
             "presentationReportSha256": digest(at("film/presentation-report.json")),
             "introBindingSha256": digest(at("intro-combined/intro-binding.json"))}
    if not fresh:
        chain["playerReportSha256"] = digest(at("player-report.json"))
    require(rb["schema"] == "bams-archive-preview-runtime-binding-v1" and rb["status"] == "passed"
            and all(rb.get(k) == v for k, v in chain.items())
            and rb["renderRuntime"]["sourceCommit"] == n["runtime"]["sourceCommit"]
            and n["runtime"]["sourceDirty"] is False and n["runtime"]["version"] == "0.4.0",
            "native runtime/source receipt differs")
    for rt in (rb["renderRuntime"], rb["replayRuntime"]):
        require(re.fullmatch(r"[0-9a-f]{40}", rt["sourceCommit"])
                and re.fullmatch(r"[0-9a-f]{64}", rt["buildInfoSha256"])
                and rt["files"] and all(re.fullmatch(r"[0-9a-f]{64}", x) for x in rt["files"].values()),
                "invalid frozen runtime receipt")
    if fresh_camera:
        verify_fitted_camera(n, rb)
    else:
        historical_path = Path(archive_camera_report) if fresh else source.parent / "native-report.json"
        if fresh:
            require(historical_path.is_file() and not historical_path.is_symlink()
                    and historical_path.resolve() == file(originals, "native-report.json")
                    and rb.get("sourceCameraReportSha256") == digest(historical_path)
                    and n["cameraPlan"].get("sourceArchiveSha256") == chain["sourceArchiveSha256"]
                    and "historicalRecoveryManifestSha256" not in rb and "playerReportSha256" not in rb,
                    "first publication camera is detached from the verified archive")
        elif recovery is not None:
            from recover_native_source import recover_evidence
            _, historical_path, recovery_sha = recover_evidence(source, recovery)
            require(rb.get("historicalRecoveryManifestSha256") == recovery_sha
                    and plan["sourceTiming"].get("historicalRecoveryManifestSha256") == recovery_sha
                    and n["cameraPlan"].get("historicalRecoveryManifestSha256") == recovery_sha,
                    "preview is detached from the validated recovery manifest")
        historical = read(historical_path)
        require(n["profile"] == ("archive-camera-report" if fresh else "source-camera")
                and len(historical["frames"]) == len(n["rows"]) + 1
                and n["cameraPlan"]["basis"] == "verified original source camera readbacks"
                and n["cameraPlan"]["sourceNativeReportSha256"] == digest(historical_path),
                "native camera is not bound to original source")
        if fresh:
            require(historical["status"] == "passed" and historical["sourceOnly"] is True
                    and historical["sourceArchiveSha256"] == chain["sourceArchiveSha256"]
                    and historical["sourceGLBSha256"] == chain["sourceGLBSha256"]
                    and historical["frames"][0]["empty"] is True,
                    "first publication camera report source identity differs")
        for past, current in zip(historical["frames"][1:], n["rows"], strict=True):
            a, b = past["camera"], current["camera"]
            require(past["index"] == current["index"] and past["inputSha256"] == current["inputSha256"]
                    and a["projection"] == b["projection"]
                    and all(abs(x-y) <= 1e-6 for key in ("eye", "target", "up")
                            for x, y in zip(a[key], b[key], strict=True))
                    and abs(a["orthoHeight"] - b["orthoHeight"]) <= 1e-6
                    and (not fresh or (past["nativeTriangleInventoryMatchesReplay"] is True
                                       and abs(a["fov"] - b["fov"]) <= 1e-6)),
                    "native camera readback differs from original source")
    # Require each original sampled state, its actual PNG, and the generated composite.
    p = read(at("film/presentation-report.json"))
    body = at("film/lesson-geometry.mp4")
    if fresh and bound is not None:
        require(bound["media_verified"] and bound["media_metrics_verified"]
                and digest(bound["media_path"]) == digest(body),
                "first publication course film differs from the verified native body")
    require(p["schema"] == "bams-native-archive-prefix-composite-v1" and p["status"] == "passed"
            and p["planSha256"] == chain["planSha256"]
            and (fresh or p["sourceTiming"] == plan["sourceTiming"])
            and p["v8GitBlob"] == PIN and p["historicalKeys"] is False
            and p["videoSha256"] == digest(body) and p["videoBytes"] == body.stat().st_size
            and p["frames"] == frames and len(p["holds"]) == len(plan["rows"]), "presentation proof differs")
    if fresh:
        require("sourceTiming" not in p and "referencePacing" not in p
                and p["derivedTeachingTiming"] is True and p["sourceFilm"] is False
                and p["authoringReceipts"] is False and p["sourceKind"] == "archive-only-prefix"
                and p["sourceGLBSha256"] == chain["sourceGLBSha256"]
                and p["replayReportSha256"] == chain["replayReportSha256"]
                and p["storedMatrixFrames"] == plan["storedMatrixFrames"] == 0,
                "first publication presentation is not an archive-derived clock")
    evidence = {name for name in ("final.glb", "plan.json", "replay.json", "native/capture.json",
                "runtime-binding.json", "film/presentation-report.json",
                "intro-combined/intro-binding.json", "hero-native/capture-report.json",
                "hero-intro/intro-report.json", "hero-intro/intro.mp4")}
    if not fresh:
        evidence.add("player-report.json")
    samples = {}
    for row, held, state, capture in zip(plan["rows"], p["holds"], r["rows"], n["rows"], strict=True):
        name = f"film/frames/{row['state']:04}.png"
        require(all(held[k] == row[k] for k in ("state", "eventIndex", "sourceFrame", "hold",
                                                "checkpointSha256", "nativeCaptureSha256"))
                and held["sourceLine"] is None and digest(at(name)) == held["frameSha256"],
                "presentation held frame is not the source state")
        evidence.update((name, f"states/{state['file']}", f"native/{capture['file']}"))
        if capture.get("cornerDetail"):
            evidence.add("native/" + capture["cornerDetail"]["file"])
        samples[row["sourceFrame"]] = at(name)
        samples[row["sourceFrame"] + row["hold"] // 2] = at(name)
    verify_decoded(body, frames, samples)
    hero = read(at("hero-native/capture-report.json"))
    composition = read(at("hero-intro/intro-report.json"))
    intro, combined = at("hero-intro/intro.mp4"), at("intro-combined/lesson-intro.mp4")
    require(hero["status"] == "passed" and hero["archivePrefix"] is True and hero["sourcePlanSha256"] == chain["planSha256"]
            and hero["sourceReplaySha256"] == chain["replayReportSha256"] and hero["sourceNativeReportSha256"] == chain["nativeReportSha256"]
            and hero["sourceArchiveSha256"] == chain["sourceArchiveSha256"] and hero["sourceGLBSha256"] == chain["sourceGLBSha256"]
            and hero["geometry"]["geometryUnchanged"] and hero["geometry"]["before"] == hero["geometry"]["after"]
            and hero["frames"] == LEAD and hero["fps"] == FPS and len(hero["rows"]) == LEAD
            and len({x["sha256"] for x in hero["rows"]}) == LEAD
            and abs(hero["rows"][-1]["angleDegrees"] - hero["rows"][0]["angleDegrees"] - 15) < 1e-6,
            "native final-model orbit proof differs")
    require(composition["status"] == "passed" and composition["sourceArchivePlanSha256"] == chain["planSha256"]
            and composition["captureReportSha256"] == digest(at("hero-native/capture-report.json"))
            and composition["v8GitBlob"] == PIN and composition["videoSha256"] == digest(intro)
            and composition["videoBytes"] == intro.stat().st_size and len(composition["proof"]) == LEAD,
            "native title composition proof differs")
    samples = {}
    for i, (raw, comp) in enumerate(zip(hero["rows"], composition["proof"])):
        name = f"hero-native/{raw['file']}"
        rendered = f"hero-intro/frames/{i:04}.png"
        require(i == raw["index"] == comp["index"] and digest(at(name)) == raw["sha256"] == comp["nativeCaptureSha256"]
                and digest(at(rendered)) == comp["compositeSha256"], "title frame source mismatch")
        evidence.update((name, rendered))
        samples[i] = at(rendered)
    verify_decoded(intro, LEAD, samples, box=True)
    binding = read(at("intro-combined/intro-binding.json"))
    verify_sequence(intro, body, combined, binding, frames)
    return body, combined, binding, evidence


def zip_evidence(folder, names, out):
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name in sorted(names):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, file(folder, name).read_bytes())


def prepare(old_tag, version, originals, preview, folder, *, root=ROOT, check=False):
    root, originals, preview, folder = (Path(x).resolve() for x in (root, originals, preview, folder))
    require(not any(folder == p or folder.is_relative_to(p) or p.is_relative_to(folder)
                    for p in (originals, preview)), "package must not overlap source evidence")
    require(folder.is_dir() if check else not folder.exists(), "expected fresh output or existing frozen package")
    idx = ri.load_index(root / ri.INDEX)
    old_rows = [r for r in idx["artifacts"] if r["source"].get("tag") == old_tag]
    require(len(old_rows) == 1, "source Release not uniquely registered")
    old = old_rows[0]
    cid = old["course"]
    require(old["source"]["kind"] == "github-release" and old["source"]["repo"] == REPO
            and old.get("publication_kind") == "procedural"
            and old["viewer"]["video"] == "lesson.mp4", "source Release is not a native archive procedural course")
    recovery = None
    if old.get("native_archive_in_release") is not True:
        from recover_native_source import validate
        recovery = validate(root, old, originals)
    else:
        require(not (originals / "historical-recovery.zip").exists() and not (originals / "recovery").exists(),
                "recovery cannot override registered native archive assets")
    require(ri.VERSION.fullmatch(version) and ri.version_key(version) > ri.version_key(old["version"])
            and not any(r["course"] == cid and r["version"] != version
                and ri.version_key(r["version"]) > ri.version_key(old["version"]) for r in idx["artifacts"]),
            "source Release superseded or new version is invalid")
    source, bound = original_assets(root, old, originals)
    catalog = read(source.parent / "catalog-entry.json")
    title = catalog["display"]
    body, combined, binding, evidence = verify_preview(source, bound, originals, preview, title, recovery=recovery)
    tag = ri.tag_name(cid, version)
    with tempfile.TemporaryDirectory(prefix="native-archive-release-") as temp:
        work = Path(temp)
        # Preserve the producer's actual compressed WebP bytes: libwebp and ZIP
        # compressors are not necessarily byte-identical across OS/runners.
        poster = file(folder, "poster.webp") if check else work / "poster.webp"
        if check:
            file(folder, "poster.webp.json")
        provenance = make_cover(combined, poster, course=cid, release=version,
                                source_video_sha256=binding["videoSha256"], frame=0, check=check)
        built = work / "package"
        report = build_player(source, built, media_path=file(originals, "lesson.mp4"),
            geometry_path=body, poster_path=poster, poster_binding=meta(poster),
            intro_path=combined, intro_binding={**meta(combined), "source_sha256": binding["geometrySha256"]},
            intro_frames=LEAD, display_title=title, display_subtitle=catalog.get("subtitle"),
            course_index_href="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/index.html",
            source_repo_href=f"https://github.com/{REPO}/tree/master/courses/{cid}",
            release_href=f"https://github.com/{REPO}/releases/tag/{tag}")
        require(report["geometry_metrics_verified"] and report["intro"]["metricsVerified"], "three cut player verification failed")
        # Old poster/index remain immutable in V1. Carry every other attachment byte-for-byte.
        old_poster = old["viewer"].get("poster")
        old_excluded = set(old["viewer"].values()) - {"lesson.mp4"}
        if old_poster:
            old_excluded.add(old_poster + ".json")
        for name in set(old["assets"]) - old_excluded - {"lesson.mp4"}:
            require(not (built / name).exists(), f"old attachment conflicts with new player: {name}")
            shutil.copyfile(file(originals, name), built / name)
        if recovery is not None:
            # Add restored source assets only to the new immutable version.
            # The original archive and reporting ZIP remain the recovered bytes.
            for name in ("final.arcd", "final.glb", "historical-recovery.zip"):
                target = built / name
                require(not target.exists(), f"recovery asset conflicts with player: {name}")
                shutil.copyfile(file(originals, name), target)
        shutil.copyfile(poster.with_suffix(".webp.json"), built / "poster.webp.json")
        shutil.copyfile(file(preview, "intro-combined/intro-binding.json"), built / "intro-binding.json")
        if check:
            bundle_zip = file(folder, "native-presentation-evidence.zip")
            with zipfile.ZipFile(bundle_zip) as z:
                require(len(z.namelist()) == len(set(z.namelist())) and set(z.namelist()) == evidence
                        and z.testzip() is None, "frozen native evidence inventory differs")
                for name in evidence:
                    require(z.read(name) == file(preview, name).read_bytes(), f"frozen native evidence differs: {name}")
            # Don't require equal compressed bytes from two zlib installations.
            shutil.copyfile(bundle_zip, built / bundle_zip.name)
            for name in ("index.html", "course.json"):
                require(file(folder, name).read_text(encoding="utf-8") == (built / name).read_text(encoding="utf-8"),
                        f"frozen generated player differs: {name}")
                # Universal newline equality handles the original producer's CRLF.
                shutil.copyfile(file(folder, name), built / name)
        else:
            zip_evidence(preview, evidence, built / "native-presentation-evidence.zip")
        assets = {p.name: meta(p) for p in sorted(built.iterdir())}
        for name in set(old["assets"]) - old_excluded:
            require(assets.get(name) == old["assets"][name], f"original asset changed during packaging: {name}")
        viewer = dict(html="index.html", video="lesson.mp4", geometry="lesson-geometry.mp4",
                      intro="lesson-intro.mp4", poster="poster.webp")
        entry = dict(course=cid, version=version, source=dict(kind="github-release", repo=REPO, tag=tag),
                     assets=assets, viewer=viewer, attachments=sorted(set(assets) - set(viewer.values())),
                     publication_kind="procedural", course_sha256=old["course_sha256"], native_archive_in_release=True,
                     intro_frames=LEAD, intro_source_sha256=binding["geometrySha256"], cover_provenance=provenance)
        ca.validate_manifest({"schema": 1, "artifacts": [entry]})
        for row in idx["artifacts"]:
            if row["course"] == cid and row["version"] == version:
                require(row == entry, "existing version is immutable")
        if check:
            require(set(assets) == {p.name for p in folder.iterdir()}
                    and all(meta(file(folder, name)) == m for name, m in assets.items()),
                    "frozen package differs from verified preview")
        else:
            shutil.copytree(built, folder)
    return entry


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("old_tag")
    cli.add_argument("version")
    for name in ("originals", "preview", "folder"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--entry", type=Path, required=True)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--check-release", type=Path)
    a = cli.parse_args()
    entry = prepare(a.old_tag, a.version, a.originals, a.preview, a.folder, check=a.check)
    if a.check:
        require(read(a.entry) == entry, "frozen entry differs")
    else:
        with a.entry.open("x", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)
            f.write("\n")
    if a.check_release:
        remote = release_assets(read(a.check_release), entry["source"]["tag"])
        require(set(remote) == set(entry["assets"]) and all(match(remote[n], m) for n, m in entry["assets"].items()),
                "Release inventory or digest differs; never overwrite")
    print(entry["source"]["tag"], "verified native immutable package", len(entry["assets"]))


if __name__ == "__main__":
    main()
