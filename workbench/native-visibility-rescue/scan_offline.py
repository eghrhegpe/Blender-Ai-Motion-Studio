"""Read-only, source-bound offline visibility scan. Never invokes the renderer.

The geometry result is a candidate diagnostic, not a native pixel result.
Native anchor probes remain authoritative for anchors and dimension popups.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from arachne_full import require  # noqa: E402
from arachne_glb_bounds import verified_document  # noqa: E402
from arachne_visibility_proof import source_meshes  # noqa: E402


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def bind_source(input_dir, plan_path, manifest_path=None):
    data = read(input_dir / "steps.json")
    proof = read(input_dir / "proof.json")
    steps_hash = digest(input_dir / "steps.json")
    glb_hash = digest(input_dir / "model.glb")
    require(data["scene"] in ("n19", "n20"), "unexpected scene")
    require(proof["stepsSha256"] == steps_hash, "proof steps hash mismatch")
    require(proof["glbSha256"] == glb_hash, "proof GLB hash mismatch")
    require(proof["parts"] == len(data["steps"]), "proof part count mismatch")
    glb = (input_dir / "model.glb").read_bytes()
    doc, binary = verified_document(glb, proof)
    plan = read(plan_path)
    require(plan["stepsSha256"] == steps_hash and plan["glbSha256"] == glb_hash, "plan input mismatch")
    start = plan["sourceStart"]
    end = start + plan["sourceStepCount"] - 1
    require(1 <= start <= end <= len(data["steps"]), "plan range invalid")
    require(plan["frames"] and len({r["frame"] for r in plan["frames"]}) == len(plan["frames"]), "frame ids invalid")
    camera_plan = {"path": str(plan_path.resolve()), "sha256": digest(plan_path)}
    if manifest_path is not None:
        manifest = read(manifest_path)
        require(manifest["schema"] == "arachne-native-anchor-probe-v1" and manifest["status"] == "passed", "invalid native manifest")
        require((manifest["width"], manifest["height"]) == (1280, 720), "scan requires 720p")
        require(manifest["range"] == {"start": start, "end": end}, "manifest range mismatch")
        require(manifest["cameraPlanSHA256"] == camera_plan["sha256"], "manifest plan hash mismatch")
        require(manifest["cameraPlanStepsSHA256"] == steps_hash, "manifest steps hash mismatch")
        require(manifest["source"]["stepsSha256"] == steps_hash and manifest["source"]["glbSha256"] == glb_hash, "manifest input mismatch")
        require(manifest["publicReleaseEligible"] is False, "unexpected release eligibility")
    else:
        manifest = None
    return data, doc, binary, plan, manifest, camera_plan


def project(camera, point):
    eye = np.asarray(camera["eye"], dtype=float)
    forward = np.asarray(camera["target"], dtype=float) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    depth = float((point - eye) @ forward)
    if depth <= 0.05:
        return None
    tangent = math.tan(math.radians(camera["fov"]) / 2)
    return [640 * (1 + float((point - eye) @ right) / (depth * tangent * 16 / 9)),
            360 * (1 - float((point - eye) @ up) / (depth * tangent))]


def ray_result(raycast, raycast_step_names, camera, n):
    eye = np.asarray(camera["eye"], dtype=float)
    center = raycast.bounds[n - 1].mean(0)
    center_hit = raycast.first_hit(eye, center - eye, n)
    bounds_pixels = [project(camera, p) for p in raycast.bounds[n - 1]]
    samples = np.vstack([center, raycast.vertices[n - 1][
        np.round(np.linspace(0, len(raycast.vertices[n - 1]) - 1, 6)).astype(int)]])
    sample_hits = []
    blockers = Counter()
    for index, point in enumerate(samples):
        pixel = project(camera, point)
        hit = raycast.first_hit(eye, point - eye, n)
        row = {"sample": "bounds-center" if index == 0 else f"vertex-{index}",
               "pixel": pixel, "firstHitStep": hit, "targetHit": hit == n,
               "insideFrame": pixel is not None and 0 <= pixel[0] < 1280 and 0 <= pixel[1] < 720,
               "safeBand": pixel is not None and 0 <= pixel[0] < 1280 and 255 <= pixel[1] <= 666}
        sample_hits.append(row)
        if hit is not None and hit != n:
            blockers[hit] += 1
    safe = [row["pixel"] for row in sample_hits if row["targetHit"] and row["safeBand"]]
    target_hits = sum(row["targetHit"] for row in sample_hits)
    result = {"step": n, "target": raycast_step_names[n - 1],
              "centerFirstHit": center_hit, "boundsCenterHit": center_hit == n,
              "sampleRaysHit": target_hits, "sampleRaysTotal": len(sample_hits),
              "safeAnchorRaysHit": len(safe), "safeAnchorPixel": safe[0] if safe else None,
              "insideFrameSamples": sum(row["insideFrame"] for row in sample_hits),
              "projectedBounds": bounds_pixels,
              "projectedBoundsClipped": any(p is None or not (0 <= p[0] < 1280 and 0 <= p[1] < 720) for p in bounds_pixels),
              "firstHitBlockers": [{"step": hit, "name": raycast_step_names[hit - 1], "rays": count}
                                  for hit, count in blockers.most_common()],
              "samples": sample_hits}
    result["classification"] = ("OFFLINE_SAMPLED_HIT" if target_hits and safe else
                                 "OFFLINE_NO_SAFE_ANCHOR" if center_hit != n or target_hits else
                                 "OFFLINE_OUTSIDE_OR_UNSAFE_BAND")
    return result


def scan(input_dir, plan_path, out_path, manifest_path=None):
    data, doc, binary, plan, manifest, camera_plan = bind_source(input_dir, plan_path, manifest_path)
    end = plan["sourceStart"] + plan["sourceStepCount"] - 1
    raycast_step_names = [s["name"] for s in data["steps"]]
    raycast = source_meshes(doc, binary, data["steps"], end)
    native = {r["step"]: r for r in manifest["frames"]} if manifest else {}
    by_step = defaultdict(list)
    for row in plan["frames"]:
        if row["representative"] and row["mode"] != "visibility-close":
            by_step[row["sourceStep"]].append(row)
    rows = []
    for n in sorted(by_step):
        plan_rows = by_step[n]
        plan_camera = plan_rows[len(plan_rows) // 2]["camera"]
        actual = native[n]["actualCamera"] if n in native else None
        if actual:
            for key in ("eye", "target", "fov"):
                require(np.allclose(actual[key], plan_camera[key], atol=1e-6, rtol=1e-6), f"camera readback mismatch at {n}")
        row = {"chapterStart": plan["sourceStart"], "chapterEnd": end,
               "representativeFrameCount": len(plan_rows),
               "originalRegisteredCamera": ray_result(raycast, raycast_step_names, plan["sourceCamera"], n),
               "plannedCamera": ray_result(raycast, raycast_step_names, plan_camera, n)}
        if n in native:
            frame = native[n]
            native_ray = ray_result(raycast, raycast_step_names, actual, n)
            anchor = frame["screenAnchor"]
            native_result = {"anchorPresent": anchor is not None,
                             "anchorPixel": [anchor[0] * 1280, anchor[1] * 720] if anchor else None,
                             "method": frame["anchorMethod"],
                             "offlineFirstHitAtActualCenter": native_ray["centerFirstHit"],
                             "offlineSampledHit": bool(native_ray["sampleRaysHit"] and native_ray["safeAnchorRaysHit"]),
                             "frame": frame["outputFrame"]}
            if anchor is not None and frame["anchorMethod"] == "legacy-first-hit":
                # The legacy method uses the bounds center, not a free vertex.
                native_result["anchorMatchesCenterPixel"] = bool(native_ray["boundsCenterHit"] and
                    np.allclose(anchor, np.asarray(native_ray["samples"][0]["pixel"]) / [1280, 720], atol=1e-6))
            row["nativeObserved"] = native_result
        rows.append(row)

    def summarize(key, predicate):
        affected = [row["plannedCamera"]["step"] for row in rows if predicate(row[key])]
        runs = []
        for n in affected:
            if not runs or n != runs[-1][-1] + 1:
                runs.append([n])
            else:
                runs[-1].append(n)
        return {"affectedRepresentativeSteps": affected, "affectedCount": len(affected),
                "affectedUniqueTargets": len({row["plannedCamera"]["target"] for row in rows if predicate(row[key])}),
                "missingRuns": [{"start": r[0], "end": r[-1], "count": len(r)} for r in runs]}

    original = summarize("originalRegisteredCamera", lambda v: v["classification"] == "OFFLINE_NO_SAFE_ANCHOR")
    planned = summarize("plannedCamera", lambda v: v["classification"] == "OFFLINE_NO_SAFE_ANCHOR")
    result = {"schema": "offline-visibility-scan-v1", "createdUtc": datetime.now(timezone.utc).isoformat(),
              "scene": data["scene"], "title": data["title"], "offlineOnly": True,
              "nativeProof": False, "publicReleaseEligible": False,
              "method": "Exact visible-prefix opaque indexed GLB triangle raycast, 7 samples per target, HUD-safe band 255..666; native pixels not checked here",
              "cameraPlan": camera_plan, "source": {"stepsSha256": plan["stepsSha256"], "glbSha256": plan["glbSha256"]},
              "manifest": manifest_path.resolve().as_posix() if manifest_path else None,
              "range": [plan["sourceStart"], end], "representativeStepCount": len(rows),
              "originalRegisteredCameraSummary": original, "plannedCameraSummary": planned,
              "nativeObserved": manifest is not None,
              "nativeMissing": [n for n, f in native.items() if f["screenAnchor"] is None],
              "rows": rows}
    write(out_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="directory with steps.json, model.glb, proof.json")
    parser.add_argument("--plan", type=Path, required=True, help="exact chapter camera-plan.json")
    parser.add_argument("--manifest", type=Path, help="native probe frame-manifest.json to compare; never re-render")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = scan(args.input, args.plan, args.out, args.manifest)
    print(json.dumps({k: result[k] for k in ("scene", "title", "range", "representativeStepCount",
                                            "originalRegisteredCameraSummary", "plannedCameraSummary",
                                            "nativeMissing")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
