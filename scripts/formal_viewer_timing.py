"""Read-only verification of a formal Blender viewer against its bound film.

The formal shared render proof remains the authority for encoded intervals.
The existing viewer shell/geometry timeline is validated against that proof;
no additional persistent manifest, movie or renderer dependency is introduced.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
# Match scripts/split_viewer.py's existing pure reader import path.
for path in (ROOT, ROOT / "engine"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import viewer_split
try:
    from .film_timing_query import project_blender, query_frame, query_step
except ImportError:
    from film_timing_query import project_blender, query_frame, query_step


def need(ok, message):
    if not ok:
        raise ValueError("Formal viewer timing: " + message)


def frame_number(seconds, fps):
    """The published cue list is rounded to 4 decimals; require a real frame."""
    need(type(seconds) in (int, float) and math.isfinite(seconds), "invalid viewer time")
    n = round(seconds * fps)
    need(abs(seconds * fps - n) <= .01, "viewer time lies between encoded frames")
    return n


def verify_formal_viewer(source_bytes, proof, html):
    """Cross-check the actual consumer's controls, synchronized 3D clock and film."""
    projection = project_blender(source_bytes, proof)
    data = viewer_split.extract_legacy_data(html)
    timeline = data["geometry"][2]
    fps = projection["fps"]
    total = projection["encodedFrameCount"]
    need(type(timeline.get("fps")) is int and timeline["fps"] == fps
         and type(timeline.get("length")) is int and timeline["length"] == total
         and frame_number(data["total"], fps) == total, "viewer timeline duration/fps differs from film proof")
    steps = timeline["steps"]
    controls = data["steps"]
    need(len(steps) == len(controls) == projection["totalSteps"], "viewer step coverage differs")
    for n, (step, control) in enumerate(zip(steps, controls), 1):
        span = query_step(projection, n)
        need(span is not None, f"missing formal source step {n}")
        a, b = span["startFrame"], span["endFrame"]
        need(type(step.get("start")) is int and type(step.get("length")) is int
             and step["start"] == a and step["length"] == b - a,
             f"3D timeline span differs at step {n}")
        need(frame_number(control["at"], fps) == a and frame_number(control["d"], fps) == b - a,
             f"viewer control span differs at step {n}")
        need(query_frame(projection, a) == {"kind": "source", "step": n}
             and query_frame(projection, b-1) == {"kind": "source", "step": n},
             f"source interval boundaries differ at step {n}")
    intro = projection["introFrameCount"]
    outro = projection["outroFrameCount"]
    if intro:
        need(query_frame(projection, intro - 1) == {"kind": "intro", "step": None},
             "intro boundary claims an operation")
    if outro:
        need(query_frame(projection, total - outro) == {"kind": "outro", "step": None},
             "outro boundary claims an operation")
    last = -1
    for stop in data["stops"]:
        n = frame_number(stop, fps)
        need(last < n < total, "cue stops are duplicated, reordered or outside film")
        need(query_frame(projection, n)["kind"] == "source", "cue stop targets a bookend")
        last = n
    # Pure ephemeral proof summary. Do not store a parallel source timeline.
    return {"fps": fps, "encodedFrames": total, "introFrames": intro, "outroFrames": outro,
            "sourceSteps": len(steps), "verifiedControlSpans": len(controls), "verifiedCueStops": len(data["stops"])}


def verify_video_binding(path, proof, silent=False):
    path = Path(path)
    expected = proof.get("silentSha256" if silent else "lessonSha256")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    need(actual == expected, "selected movie bytes differ from formal proof")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course", type=Path, required=True)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--silent", action="store_true", help="verify the separate bound silent counterpart")
    args = parser.parse_args(argv)
    proof = json.loads(args.proof.read_bytes())
    verify_video_binding(args.video, proof, args.silent)
    summary = verify_formal_viewer(args.course.read_bytes(), proof, args.html.read_text(encoding="utf8"))
    print("Formal viewer timing verified: " + json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
