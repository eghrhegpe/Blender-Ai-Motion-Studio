#!/usr/bin/env python3
"""Recheck the actual retained PNG evidence against the already encoded MP4.

The original render checks every capture. Publication has only the three PNGs
retained per shard, so this is deliberately a sparse, independent pixel check,
not a new claim of exhaustive frame parity. No native renderer is invoked.
"""
import argparse
import re
from pathlib import Path
import struct
import subprocess

from arachne_v8_bundle import check_sums, load, require, save, sha, video_probe
from arachne_timing_projection import FPS, FIXED_MERGED, DIRECTED_MERGED, from_manifest, check_duration

THRESHOLD = 6.0  # same RGB8 thumbnail MAE threshold as arachne_v8_bundle
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_extent(path):
    with path.open("rb") as f:
        header = f.read(24)
    require(len(header) == 24 and header[:8] == PNG_SIGNATURE
            and header[8:16] == b"\x00\x00\x00\x0dIHDR",
            f"invalid retained PNG: {path.name}")
    return struct.unpack(">II", header[16:24])


def decode_thumbnails(path, width, height, *, span=None, all_frames=False):
    """Decode PNG once or first/midpoint of a verified *capture* interval."""
    w, h = (96, 54) if width >= height else (54, 96)
    args = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-threads", "1",
            "-filter_threads", "1"]
    count = 1
    if span is not None:
        a, b = span
        require(type(a) is int and type(b) is int and 0 <= a < b, "invalid sample frame span")
        # Seek to the actual encoded frame, not a source-state ordinal.
        args += ["-ss", f"{a/FPS:.9f}"]
    args += ["-i", str(path), "-map", "0:v:0"]
    scale = f"scale={w}:{h}:flags=area"
    if span is not None and all_frames:
        count = b-a
    elif span is not None and b-a > 1:
        count = 2
        scale = f"select=eq(n\\,0)+eq(n\\,{(b-a)//2})," + scale
    args += ["-vf", scale, "-frames:v", str(count), "-fps_mode", "passthrough",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    decoded = subprocess.run(args, check=True, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=60).stdout
    stride = w * h * 3
    require(len(decoded) == count * stride, f"incomplete decoded samples: {path.name} span={span}")
    return [decoded[i:i + stride] for i in range(0, len(decoded), stride)]


DIRECTOR_DIGEST_FIELDS = ("directorPreviewSHA256", "directorProofSHA256", "directorCameraPlanSHA256")
ANNEX_KIND = "fixed-native-material-annex"


def directed_material_annex(source, manifest, timing):
    """Identify the unique archived material-only state, never a director ADD."""
    annex = source.get("glassAnnex")
    total = timing["totalSteps"]
    special_shards = [s for s in manifest["shards"] if s.get("kind") == ANNEX_KIND]
    special_frames = [f for f in manifest["frames"] if f.get("sourceStateKind") == ANNEX_KIND]
    if not annex:
        require(not special_shards and not special_frames, "material annex has no source definition")
        return None
    require(annex.get("kind") == "material-transform-not-native-part-add"
            and bool(annex.get("nodeIndices"))
            and manifest["scene"] == "n21"
            and len(special_shards) == len(special_frames) == 1,
            "missing unique archived material annex lineage")
    shard, frame = special_shards[0], special_frames[0]
    projected = timing["steps"][-1]
    require(shard is manifest["shards"][-1]
            and shard.get("range") == {"start": total, "end": total}
            and shard.get("decodedFramesCompared") == 24
            and isinstance(shard.get("shardProofSHA256"), str)
            and re.fullmatch("[0-9a-f]{64}", shard["shardProofSHA256"])
            and all(k not in shard for k in DIRECTOR_DIGEST_FIELDS)
            and type(shard.get("maxMeanAbsoluteRGB8Error")) in (int, float)
            and 0 <= shard["maxMeanAbsoluteRGB8Error"] <= THRESHOLD,
            "invalid fixed material annex shard lineage")
    require(frame is manifest["frames"][-1] and frame["step"] == total
            and sum(f["step"] == total for f in manifest["frames"]) == 1
            and frame.get("node") is None and frame.get("glassApplied") is True
            and frame.get("guiCandidate") is False and frame.get("hasHistoricalKeys") is False
            and frame.get("visible") == len(source["steps"])
            and frame.get("totalParts") == len(source["steps"])
            and projected["step"] == total
            and frame["startFrame"] == projected["startFrame"] == timing["encodedFrameCount"]-24
            and frame["endFrame"] == projected["endFrame"] == timing["encodedFrameCount"],
            "invalid fixed material annex capture/encoded extent")
    return frame


def verify_material_annex_pixels(bundle, manifest, frame):
    """Verify every encoded frame in the final 24-frame hold against its PNG."""
    step = frame["step"]
    sample = bundle / f"sample-{step:06d}.png"
    rows = [s for s in manifest["samples"] if s["step"] == step]
    span = (frame["startFrame"], frame["endFrame"])
    width, height = manifest["width"], manifest["height"]
    require(len(rows) == 1 and rows[0]["file"] == sample.name
            and rows[0]["sha256"] == frame["sha256"] == sha(sample)
            and (rows[0].get("startFrame"), rows[0].get("endFrame")) == span
            and span[1]-span[0] == 24 and png_extent(sample) == (width, height),
            "material annex retained sample identity/extent mismatch")
    video = bundle / manifest["video"]["file"]
    reference = decode_thumbnails(sample, width, height)[0]
    actual = decode_thumbnails(video, width, height, span=span, all_frames=True)
    errors = [sum(abs(a-b) for a,b in zip(reference, image))/len(reference) for image in actual]
    require(len(errors) == 24, "material annex decode did not cover all 24 frames")
    for i, error in enumerate(errors):
        require(error <= THRESHOLD, f"material annex decoded video differs at frame {span[0]+i}: RGB8 MAE {error:.3f}")
    return {"step": step, "startFrame": span[0], "endFrame": span[1], "samplesDecoded": 24,
            "maxMeanAbsoluteRGB8Error": round(max(errors), 6), "thresholdRGB8": THRESHOLD}


def verify_retained_samples(bundle, proof):
    check_sums(bundle)
    manifest_path = bundle / "frame-manifest.json"
    manifest = load(manifest_path)
    require(proof["complete"] is True and manifest["complete"] is True
            and manifest["mode"] == "full" and manifest["scene"] == proof["scene"]
            and manifest["layout"] == proof["format"]
            and proof["manifestSHA256"] == sha(manifest_path)
            and proof["checksumManifestSHA256"] == sha(bundle / "SHA256SUMS"),
            "media verification input is not bound to the verified full proof")
    timing = from_manifest((bundle / "steps.json").read_bytes(), manifest)
    directed = manifest["schema"] == DIRECTED_MERGED
    annex_frame = directed_material_annex(load(bundle / "steps.json"), manifest, timing) if directed else None
    encoded = timing["encodedFrameCount"]
    check_duration(proof["durationSeconds"], encoded)
    require(timing["complete"] and proof.get("timingSchema", FIXED_MERGED) == manifest["schema"]
            and (proof.get("encodedFrameCount") if directed else proof.get("encodedFrameCount", encoded)) == encoded, "publication timing identity mismatch")
    total = proof["totalSteps"]
    width, height = proof["width"], proof["height"]
    require(type(total) is int and total > 0 and proof["format"] in ("landscape", "portrait")
            and (width, height) == ((1280, 720) if proof["format"] == "landscape"
                                    else (720, 1280))
            and manifest["totalSteps"] == manifest["renderedSteps"] == total
            and proof["renderedSteps"] == total
            and proof["fps"] == manifest["fps"] == FPS
            and (manifest["width"], manifest["height"]) == (width, height)
            and timing["totalSteps"] == total,
            "unsupported retained sample timing/extent")
    video = proof["video"]
    filename = f'{proof["scene"]}-full-{proof["format"]}.mp4'
    require(Path(filename).name == filename and video["file"] == filename
            and manifest["video"] == video, "sample video identity mismatch")
    path = bundle / filename
    require(path.stat().st_size == video["bytes"] and sha(path) == video["sha256"],
            "sample video bytes changed")
    video_probe(path, encoded, width, height)

    expected = set()
    next_step = 1
    for shard in manifest["shards"]:
        a, b = shard["range"]["start"], shard["range"]["end"]
        require(type(a) is int and type(b) is int and a == next_step and a <= b <= total,
                "invalid shard range for media samples")
        # The shard packager always retains first, midpoint and final capture.
        expected.update((a, a + (b - a + 1) // 2, b))
        next_step = b + 1
    require(next_step == total + 1, "incomplete shard ranges for media samples")
    frames = {}
    for capture in manifest["frames"]:
        frames.setdefault(capture["step"], capture)
    require(set(frames) == set(range(1, total + 1)), "retained sample frame sequence differs")
    records = manifest["samples"]
    spans = {}
    seen = set()
    for item in records:
        step = item["step"]
        require(type(step) is int and step in expected and step not in seen,
                "unexpected or duplicate retained sample step")
        sample = bundle / f"sample-{step:06d}.png"
        require(sample.name == item["file"] and sha(sample) == item["sha256"] == frames[step]["sha256"],
                "retained sample PNG changed")
        if directed:
            capture = frames[step]
            require((item.get("startFrame"), item.get("endFrame")) == (capture["startFrame"], capture["endFrame"]),
                    "retained sample capture timing changed")
            spans[step] = (capture["startFrame"], capture["endFrame"])
        else:
            projected = timing["steps"][step-1]
            spans[step] = (projected["startFrame"], projected["endFrame"])
        require(png_extent(sample) == (width, height), "retained PNG extent differs")
        seen.add(step)
    require(seen == expected, "missing retained shard sample; cannot verify sparse media parity")

    worst = 0.0
    evidence = []
    for step in sorted(expected):
        sample = bundle / f"sample-{step:06d}.png"
        reference = decode_thumbnails(sample, width, height)[0]
        actual = decode_thumbnails(path, width, height, span=spans[step])
        errors = []
        for number, image in enumerate(actual):
            error = sum(abs(a-b) for a, b in zip(reference, image)) / len(reference)
            require(error <= THRESHOLD,
                    f"retained sample video differs at step {step}, sample {number}: RGB8 MAE {error:.3f}")
            worst = max(worst, error)
            errors.append(round(error, 6))
        evidence.append({"step": step, "firstAndMidpointMeanAbsoluteRGB8Error": errors})
    result = {"method": "independently decoded retained shard capture first+midpoint parity; sparse, not exhaustive",
            "sampledSteps": sorted(expected), "samplesDecoded": sum(len(x["firstAndMidpointMeanAbsoluteRGB8Error"]) for x in evidence),
            "maxMeanAbsoluteRGB8Error": round(worst, 6), "thresholdRGB8": THRESHOLD,
            "evidence": evidence}
    if annex_frame is not None:
        result["materialAnnexAllFrames"] = verify_material_annex_pixels(bundle, manifest, annex_frame)
    if not directed:
        result["samplesPerState"] = 2
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--proof", type=Path, required=True)
    a = p.parse_args()
    proof = load(a.proof)
    result = verify_retained_samples(a.bundle, proof)
    # Persist only on success: the existing workflow hashes this proof before
    # crossing into the write-permitted publish job.
    proof["retainedSampleMediaParity"] = result
    save(a.proof, proof)
    print(f"Retained sample parity: {len(result['sampledSteps'])} PNGs, "
          f"{result['samplesDecoded']} decoded MP4 thumbnails; "
          f"worst RGB8 MAE {result['maxMeanAbsoluteRGB8Error']:.6f}")


if __name__ == "__main__":
    main()
