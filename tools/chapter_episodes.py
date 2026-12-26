"""Group cached chapter segments into Bilibili-sized episodes without re-rendering.

The segment cache written by `MOTION_STUDIO_FILM_SEGMENTS=1` already holds one silent
mp4 per chapter, so an episode is just "concat a few segments, slice the shared cue
track to the same span, mux". Frame counts come from segments.json, never from ffprobe,
so an episode boundary can be checked against the film timeline.
"""
import argparse
import hashlib
import wave
import json
import subprocess
from pathlib import Path

FPS = 30
ROOT = Path(__file__).resolve().parents[1]


def group_segments(segments, count):
    """Split ordered segments into `count` episodes of roughly equal frame length.

    A chapter is never split: each cut lands on the chapter boundary whose cumulative
    frame count is closest to that episode's share of the film.
    """
    count = max(1, min(count, len(segments)))
    total = sum(s["stop"] - s["start"] for s in segments)
    ends, running = [], 0
    for segment in segments:
        running += segment["stop"] - segment["start"]
        ends.append(running)
    cuts, previous = [], 0
    for part in range(1, count):
        goal = total * part / count
        candidates = [i for i in range(previous, len(segments) - (count - part))]
        cut = min(candidates, key=lambda i: abs(ends[i] - goal))
        cuts.append(cut + 1)
        previous = cut + 1
    bounds = [0, *cuts, len(segments)]
    return [segments[a:b] for a, b in zip(bounds, bounds[1:]) if a < b]


def _run(command):
    proc = subprocess.run(command, capture_output=True, text=True)
    if proc.returncode:
        raise SystemExit(f"ffmpeg failed: {' '.join(map(str, command))}\n{proc.stderr[-800:]}")


def verified_cue(cache, manifest):
    descriptor=manifest.get("cue",{})
    digest=descriptor.get("sha256")
    if (manifest.get("schema")!=2 or not isinstance(digest,str) or len(digest)!=64
            or any(c not in "0123456789abcdef" for c in digest)
            or descriptor.get("file")!="cue."+digest+".wav"):
        raise SystemExit("Legacy/unbound segment cue: rebuild with MOTION_STUDIO_FILM_SEGMENTS=1")
    cue=Path(cache)/descriptor["file"]
    try:
        with cue.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                raise ValueError("SHA-256 differs")
        with wave.open(str(cue),"rb") as f:
            if (f.getframerate()!=descriptor["sample_rate"] or f.getnframes()!=descriptor["samples"]
                    or f.getnchannels()!=1 or f.getsampwidth()!=2
                    or descriptor["sample_rate"]!=48000
                    or descriptor["samples"]!=round(manifest["total_frames"]*48000/FPS)):
                raise ValueError("cue duration or PCM format differs")
    except (OSError,ValueError,KeyError,wave.Error,EOFError) as exc:
        raise SystemExit(f"Invalid segment cue {cue}: {exc}; rebuild segment cache") from exc
    return cue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course")
    parser.add_argument("--count", type=int, default=3, help="episodes to produce")
    parser.add_argument("--out", type=Path, help="output folder (default build/<course>/episodes)")
    args = parser.parse_args()

    cache = ROOT / "build" / args.course / "film-segments"
    manifest = json.loads((cache / "segments.json").read_text(encoding="utf-8"))
    cue = verified_cue(cache, manifest)
    out = args.out or ROOT / "build" / args.course / "episodes"
    out.mkdir(parents=True, exist_ok=True)

    groups = group_segments(manifest["segments"], args.count)
    rows = []
    for number, group in enumerate(groups, 1):
        start, stop = group[0]["start"], group[-1]["stop"]
        listing = out / f"episode-{number:02d}.txt"
        listing.write_text("".join(f"file '{s['file']}'\n" for s in group), encoding="utf-8")
        silent = out / f"episode-{number:02d}.silent.mp4"
        _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
              "-c", "copy", str(silent)])
        target = out / f"episode-{number:02d}.mp4"
        _run(["ffmpeg", "-v", "error", "-y", "-i", str(silent),
              "-ss", f"{start / FPS:.3f}", "-t", f"{(stop - start) / FPS:.3f}", "-i", str(cue),
              "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
              "-movflags", "+faststart", str(target)])
        silent.unlink()
        listing.unlink()
        rows.append(dict(episode=number, chapters=len(group), first=group[0]["chapter"],
                         last=group[-1]["chapter"], frames=stop - start,
                         seconds=round((stop - start) / FPS, 1),
                         size_mb=round(target.stat().st_size / 1e6, 1), path=str(target)))
        print(f"[episode {number}] 章 {group[0]['chapter']}–{group[-1]['chapter']} "
              f"{stop - start} 帧 {rows[-1]['seconds']} s {rows[-1]['size_mb']} MB")
    (out / "episodes.json").write_text(json.dumps(dict(schema=1, course=args.course,
                                                       fps=FPS, total_frames=manifest["total_frames"],
                                                       episodes=rows), ensure_ascii=False,
                                                  indent=2) + "\n", encoding="utf-8")
    covered = sum(r["frames"] for r in rows)
    print(f"[episodes] {len(rows)} 集，覆盖 {covered}/{manifest['total_frames']} 帧")


if __name__ == "__main__":
    main()