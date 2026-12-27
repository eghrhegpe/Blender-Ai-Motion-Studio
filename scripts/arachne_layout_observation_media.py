"""Encode a non-publishable layout observation from a verified, existing film.

Every output frame comes from an original encoded frame. The default exact
proof preserves YUV420p bytes; web profile is a separately verified, near-lossless
H.264 High output. No renderer, fabricated source-state frame or GUI input is
introduced. The original complete film remains authoritative.
"""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess
import tempfile
from fractions import Fraction

from arachne_layout_observation import build_observation
from arachne_timing_projection import from_fixed_manifest, require


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def probe(movie, frames, width, height, profile=None):
    result = run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                  "-of", "json", str(movie)], capture_output=True, text=True)
    info = json.loads(result.stdout)
    streams = info["streams"]
    require(len(streams) == 1 and streams[0]["codec_type"] == "video",
            "only one silent original video stream is supported")
    v = streams[0]
    require(v["width"] == width and v["height"] == height and
            v["pix_fmt"] == "yuv420p" and Fraction(v["r_frame_rate"]) == 24
            and Fraction(v["avg_frame_rate"]) == 24 and int(v["nb_frames"]) == frames
            and abs(float(info["format"]["duration"]) - frames / 24) <= 0.002
            and v.get("sample_aspect_ratio") in (None, "1:1"),
            "video format/frame count/duration mismatch")
    if profile == "web":
        require(v.get("codec_name") == "h264" and v.get("profile") == "High",
                "web output requires standard H.264 High profile")
    return v


def prepare(source_bytes, manifest_bytes, movie, expected_manifest_sha, *,
            chapter=None, max_stride=8, candidate=None):
    require(digest(manifest_bytes) == expected_manifest_sha, "source manifest SHA mismatch")
    manifest = json.loads(manifest_bytes)
    timeline = from_fixed_manifest(source_bytes, manifest)
    require(timeline["complete"], "summary requires the complete original source")
    video = manifest["video"]
    require(sha(movie) == video["sha256"] and Path(movie).stat().st_size == video["bytes"],
            "original video SHA/length mismatch")
    width, height = manifest["width"], manifest["height"]
    require(type(width) is int and type(height) is int and width > 0 and height > 0
            and width % 2 == height % 2 == 0, "unsupported raster size")
    metadata = probe(movie, timeline["encodedFrameCount"], width, height)
    plan = build_observation(source_bytes, manifest_bytes, chapter=chapter, max_stride=max_stride)
    if candidate is not None:
        require(json.dumps(candidate, sort_keys=True, allow_nan=False) ==
                json.dumps(plan, sort_keys=True, allow_nan=False),
                "candidate does not match source-derived observation plan")
    require(plan["schema"] == "layout-observation-proof-sampling-v2"
            and plan["fps"] == 24 and plan["complete"] is False
            and plan["sourceStepsSha256"] == digest(source_bytes)
            and plan["sourceManifestSha256"] == expected_manifest_sha,
            "observation plan identity mismatch")
    sequence = plan["sampledSequence"]
    start, end = plan["sourceRange"]
    require(sequence and sequence[0]["step"] == start and sequence[-1]["step"] == end,
            "summary source range missing endpoints")
    by_step = {x["step"]: x for x in timeline["steps"]}
    cursor, prior = 0, start-1
    for item in sequence:
        step = item["step"]
        source = by_step[step]
        require(type(step) is int and prior < step <= end and
                item["sourceFrame"] == (source["startFrame"]+source["endFrame"])//2
                and item["startFrame"] == cursor and type(item["holdFrames"]) is int
                and item["holdFrames"] > 0
                and item["endFrame"] == cursor + item["holdFrames"],
                "invalid or fabricated source-frame mapping")
        prior, cursor = step, item["endFrame"]
    require(plan["encodedFrameCount"] == cursor, "summary timing coverage mismatch")
    return plan, manifest, metadata


def selected_frames(movie, indices, width, height, output):
    require(indices and sorted(set(indices)) == indices, "source frame indices must be ordered and unique")
    # Select in original decoded order, never by keyframe seeks. Stop after
    # the last selected frame; floor excerpts need not decode the remaining film.
    expression = "+".join("eq(n\\,%d)" % i for i in indices)
    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "1",
         "-i", str(movie), "-vf", "select=" + expression,
         "-frames:v", str(len(indices)), "-fps_mode", "passthrough", "-pix_fmt", "yuv420p",
         "-f", "rawvideo", "-y", str(output)])
    size = width * height * 3 // 2
    require(Path(output).stat().st_size == size * len(indices), "source decode incomplete")
    return size


def encode_selected(raw, size, sequence, width, height, metadata, out, profile="exact"):
    color = []
    for key in ("color_range", "color_space", "color_transfer", "color_primaries"):
        val = metadata.get(key)
        if val and val not in ("unknown", "unspecified"):
            flag = {"color_space":"colorspace", "color_transfer":"color_trc"}.get(key, key)
            color.extend(["-" + flag, val])
    require(profile in ("exact", "web"), "unknown media codec profile")
    quantization = ["-crf", "0"] if profile == "exact" else ["-profile:v", "high", "-qp", "1"]
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
               "-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", f"{width}x{height}",
               "-framerate", "24", "-i", "pipe:0", "-c:v", "libx264", *quantization,
               "-preset", "fast", "-pix_fmt", "yuv420p", "-threads", "2", *color,
               "-an", "-movflags", "+faststart", "-y", str(out)]
    with Path(raw).open("rb") as source, subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        try:
            for shot in sequence:
                frame = source.read(size)
                require(len(frame) == size, "source frame missing")
                for _ in range(shot["holdFrames"]):
                    process.stdin.write(frame)
            require(not source.read(1), "extra source frame")
        finally:
            process.stdin.close()
        require(process.wait() == 0, "summary encoder failed")


def compare_decoded(movie, raw, size, sequence):
    expected = []
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "1",
               "-i", str(movie), "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]
    with Path(raw).open("rb") as source, subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            for shot in sequence:
                frame = source.read(size)
                require(len(frame) == size, "comparison source missing")
                fingerprint = digest(frame)
                for i in range(shot["startFrame"], shot["endFrame"]):
                    actual = process.stdout.read(size)
                    require(actual == frame, f"decoded output frame {i} differs from selected original source")
                expected.append({"step": shot["step"], "sourceFrame": shot["sourceFrame"],
                                 "outputFrameRange": [shot["startFrame"], shot["endFrame"]],
                                 "decodedYuvSha256": fingerprint})
            require(not source.read(1) and not process.stdout.read(1), "extra frame data")
        finally:
            process.stdout.close()
        require(process.wait() == 0, "summary decode failed")
    return expected


# Standard-profile browser output is not pixel-identical. These caps apply
# to every actual decoded frame, for each Y/U/V plane and combined MSE, in
# squared 8-bit sample units (reported RMSE about <= 0.5; MSE rounded by
# FFmpeg to two decimals). FFmpeg PSNR computes the metrics
# natively, so no numpy dependency or full uncompressed video file is needed.
WEB_MSE_CAP = 0.25


def compare_web(movie, raw, size, sequence, width, height):
    expected = []
    import math
    with tempfile.TemporaryDirectory(prefix="arachne-web-metrics-") as temp:
        # Keep drive letters and filter delimiters out of FFmpeg filter syntax.
        stats = Path(temp)/"psnr.log"
        # Fixed timebase and frame sequence for both source and decoded output.
        # Disable repeating a reference frame on EOF; check all stats rows.
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "1",
               "-i", str(Path(movie).resolve()), "-f", "rawvideo", "-pixel_format", "yuv420p",
               "-video_size", f"{width}x{height}", "-framerate", "24", "-i", "pipe:0",
               "-filter_complex", "[0:v]settb=1/24,setpts=N[a];[1:v]settb=1/24,setpts=N[b];"
               "[a][b]psnr=stats_file=psnr.log:shortest=1:repeatlast=0",
               "-an", "-f", "null", "-"]
        with Path(raw).open("rb") as source, subprocess.Popen(cmd, cwd=temp, stdin=subprocess.PIPE) as process:
            try:
                for shot in sequence:
                    frame = source.read(size)
                    require(len(frame) == size, "web comparison source missing")
                    expected.append({"step":shot["step"], "sourceFrame":shot["sourceFrame"],
                                     "outputFrameRange":[shot["startFrame"],shot["endFrame"]],
                                     "decodedYuvSha256":digest(frame)})
                    for _ in range(shot["holdFrames"]):
                        process.stdin.write(frame)
                require(not source.read(1), "extra reference data")
            finally:
                process.stdin.close()
            require(process.wait() == 0, "web decoded comparison failed")
        metrics = []
        for i, row in enumerate(stats.read_text().splitlines(), 1):
            fields = dict(item.split(":",1) for item in row.split())
            require(int(fields["n"]) == i, "web decoded metric frame index mismatch")
            values = {key: float(fields["mse_"+key]) for key in ("avg","y","u","v")}
            require(all(math.isfinite(v) and 0 <= v <= WEB_MSE_CAP for v in values.values()),
                    f"decoded web output frame {i-1} exceeds original-source MSE cap")
            metrics.append(values)
    require(len(metrics) == sequence[-1]["endFrame"], "web metric coverage mismatch")
    for shot, sample in zip(sequence, expected):
        a,b = shot["startFrame"],shot["endFrame"]
        sample["maxDecodedMse"] = {key:max(r[key] for r in metrics[a:b]) for key in ("avg","y","u","v")}
    return expected


def validate_encoded(plan, manifest, source, out, *, metadata=None, encode=False, profile="exact"):
    require(profile in ("exact", "web"), "unknown media codec profile")
    width, height = manifest["width"], manifest["height"]
    sequence = plan["sampledSequence"]
    output = Path(out)
    indices = [shot["sourceFrame"] for shot in sequence]
    with tempfile.TemporaryDirectory(prefix="arachne-observation-") as temp:
        raw = Path(temp)/"original-samples.yuv"
        size = selected_frames(source, indices, width, height, raw)
        if encode:
            encode_selected(raw, size, sequence, width, height, metadata, output, profile=profile)
        probe(output, plan["encodedFrameCount"], width, height, profile=profile)
        if profile == "web":
            return compare_web(output, raw, size, sequence, width, height)
        return compare_decoded(output, raw, size, sequence)


def media_receipt(plan, manifest, output, samples, profile="exact"):
    result = {"schema":"local-layout-observation-media-v1", "plan":plan, "sourceVideo": manifest["video"],
            "outputVideo":{"file":Path(output).name,"sha256":sha(output),"bytes":Path(output).stat().st_size},
            "decodedSamples":samples, "exactDecodedFrames":plan["encodedFrameCount"],
            "publicReleaseEligible":False}
    if profile == "web":
        result.pop("exactDecodedFrames")
        result["codecProfile"] = "h264-high-yuv420p"
        result["pixelVerification"] = {"kind":"decoded-per-frame-420-mse",
            "framesCompared":plan["encodedFrameCount"],"maximumAllowedMse":WEB_MSE_CAP,
            "maxDecodedMse":{key:max(r["maxDecodedMse"][key] for r in samples)
                             for key in ("avg","y","u","v")}}
    return result


def build_media(source_bytes, manifest_bytes, movie, expected_manifest_sha, output, *,
                chapter=None, max_stride=8, profile="exact"):
    """Build and independently decode-verify an optional observation movie."""
    plan, manifest, metadata = prepare(source_bytes, manifest_bytes, movie, expected_manifest_sha,
                                       chapter=chapter, max_stride=max_stride)
    samples = validate_encoded(plan, manifest, movie, output, metadata=metadata, encode=True, profile=profile)
    return media_receipt(plan, manifest, output, samples, profile=profile)


def verify_media(source_bytes, manifest_bytes, movie, expected_manifest_sha, output, receipt, *,
                 chapter=None, max_stride=8, profile="exact"):
    """Validate a cached observation and all actual encoded pixels, without encoding."""
    plan, manifest, _metadata = prepare(source_bytes, manifest_bytes, movie, expected_manifest_sha,
                                       chapter=chapter, max_stride=max_stride, candidate=receipt["plan"])
    require(receipt.get("outputVideo") ==
            {"file":Path(output).name,"sha256":sha(output),"bytes":Path(output).stat().st_size},
            "summary SHA/length mismatch")
    samples = validate_encoded(plan, manifest, movie, output, encode=False, profile=profile)
    expected = media_receipt(plan, manifest, output, samples, profile=profile)
    require(receipt == expected, "local media receipt changed")
    return expected


def make_proof_html(out, original, summary, plan):
    """Standalone read-only preview: locate any sampled state in the original."""
    source_rel = os.path.relpath(Path(original).resolve(), Path(out).parent.resolve())
    summary_rel = os.path.relpath(Path(summary).resolve(), Path(out).parent.resolve())
    payload = json.dumps(plan["sampledSequence"], ensure_ascii=False, separators=(",",":")).replace("<","\\u003c")
    content = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>原片观察摘要 · 本地验证</title>
<style>body{{background:#111b21;color:#e1efef;font:16px sans-serif;margin:1rem;max-width:1200px}} video{{width:100%;max-height:64vh}}button,select{{font:inherit;color:#d5ffff;background:#23404b;padding:.45rem}} p{{color:#c3dadb}} .grid{{display:grid;grid-template-columns:1fr 1fr;gap:1rem}}@media(max-width:700px){{.grid{{grid-template-columns:1fr}}}}</style>
<h1>原片观察摘要 · 本地验证</h1><p>代表件与抽样生长均来自已发布原片实际解码画面。非完整教程；未记录键鼠输入。</p>
<div class="grid"><section><h2>摘要</h2><video id="summary" controls playsinline preload="metadata" src="{html.escape(summary_rel,quote=True)}"></video>
<p id="state">加载源状态…</p><label>拍摄点 <select id="shots"></select></label> <button id="jump">在原片定位此状态</button></section>
<section><h2>完整原片（逐件）</h2><video id="original" controls playsinline preload="metadata" src="{html.escape(source_rel,quote=True)}"></video><p>可拖动原片播放条检查所有中间状态。定位：<span id="located">尚未定位</span></p></section></div>
<script>const rows={payload},s=document.querySelector('#summary'),o=document.querySelector('#original'),q=document.querySelector('#shots'),state=document.querySelector('#state');let picked=0;
for(let i=0;i<rows.length;i++){{let opt=document.createElement('option');opt.value=i;opt.textContent='源状态 '+rows[i].step+' · '+rows[i].kind;q.append(opt)}}
function choose(i){{picked=i;q.value=i;let r=rows[i];state.textContent='原状态 '+r.step+' · '+r.why+' · 原片帧 '+r.sourceFrame}}
function update(){{let n=Math.floor(s.currentTime*24);let i=rows.findIndex(r=>n>=r.startFrame&&n<r.endFrame);if(i<0&&n>=rows.at(-1).endFrame)i=rows.length-1;if(i>=0)choose(i)}}
q.addEventListener('change',()=>{{let i=Number(q.value);choose(i);s.pause();s.currentTime=(rows[i].startFrame+.5)/24}});
document.querySelector('#jump').addEventListener('click',()=>{{const r=rows[picked];o.pause();o.currentTime=(r.sourceFrame+.5)/24;document.querySelector('#located').textContent='源状态 '+r.step+' · '+o.currentTime.toFixed(3)+' s'}});
s.addEventListener('timeupdate',update);s.addEventListener('seeked',update);choose(0);
</script>"""
    Path(out).write_text(content,encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha", required=True)
    parser.add_argument("--movie", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chapter", type=int)
    parser.add_argument("--max-stride", type=int, default=8)
    parser.add_argument("--profile", choices=("exact","web"), default="exact")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    output = args.out / "observation.mp4"
    report = args.out / "observation.json"
    common = (args.steps.read_bytes(), args.manifest.read_bytes(), args.movie, args.manifest_sha, output)
    if args.verify_only:
        receipt = verify_media(*common, json.loads(report.read_text(encoding="utf-8")), chapter=args.chapter, max_stride=args.max_stride, profile=args.profile)
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        receipt = build_media(*common, chapter=args.chapter, max_stride=args.max_stride, profile=args.profile)
        report.write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        make_proof_html(args.out/"index.html", args.movie, output, receipt["plan"])
    samples = receipt["decodedSamples"]
    print(f"Verified {len(samples)} sampled original states, {receipt['plan']['encodedFrameCount']} output frames; {args.profile} proof")


if __name__ == "__main__":
    main()
