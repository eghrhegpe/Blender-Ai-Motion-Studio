"""Render one film as cached chapter segments, then concatenate them.

The render stage is ~30 ms/frame, so a scene course costs minutes; re-running the whole
film after editing one chapter wastes nearly all of it. This driver splits the film at
chapter boundaries, keys every segment by the course prefix it depends on, reuses the
segments that did not change, and concatenates the rest with `-c copy` before muxing the
shared cue track.

Enable it with MOTION_STUDIO_FILM_SEGMENTS=1; the default single-pass render is untouched.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

FPS = 30


def chapter_frame_ranges(step_counts, starts12, total_frames):
    """Return [(start, stop)] film-frame ranges per chapter.

    starts12[i] is the first frame of step i. The intro belongs to chapter 0, the closing
    tail belongs to the last chapter, and empty chapters are dropped.
    """
    ranges = []
    step = 0
    for count in step_counts:
        if count <= 0:
            continue
        start = 0 if step == 0 else starts12[step]
        step += count
        stop = total_frames if step >= len(starts12) else starts12[step]
        ranges.append((int(start), int(stop)))
    return ranges


def segment_keys(chapters, engine_id, salt):
    """Return one content key per chapter; key k covers chapters 0..k and the engine.

    Editing chapter k therefore invalidates k and everything after it, never before.
    """
    keys = []
    digest = hashlib.sha256()
    for chapter in chapters:
        digest.update(json.dumps(chapter, ensure_ascii=False, sort_keys=True).encode())
        keys.append(hashlib.sha256(digest.hexdigest().encode() + engine_id.encode()
                                   + salt.encode()).hexdigest())
    return keys


def _engine_id(folder):
    digest = hashlib.sha256()
    for path in sorted(Path(folder).glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _run(command, **kwargs):
    proc = subprocess.run(command, **kwargs)
    if proc.returncode:
        raise SystemExit(f"segment render failed: {' '.join(map(str, command))}")


def main():
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    import cut  # noqa: F401 — importing it loads the lesson, timeline and scene state
    from render_feed import encode_profile

    source = Path(sys.argv[1])
    lesson = json.loads(source.read_text(encoding="utf-8"))
    chapters = lesson["chapters"]
    counts = [len(chapter["steps"]) for chapter in chapters]
    starts12 = [round(t * FPS) for t in cut.at]
    total_frames = round(cut.total * FPS)
    ranges = chapter_frame_ranges(counts, starts12, total_frames)
    if len(ranges) != sum(1 for c in counts if c > 0):
        raise SystemExit("chapter ranges do not cover every chapter")
    preset, crf = encode_profile()
    salt = json.dumps([os.environ.get("MOTION_STUDIO_THEME", ""), preset, crf, FPS,
                       os.environ.get("MOTION_STUDIO_PIPE_BYTES", "")])
    keys = segment_keys(chapters, _engine_id(here), salt)

    cache = Path(os.environ.get("MOTION_STUDIO_SEGMENT_CACHE", "film-segments"))
    cache.mkdir(parents=True, exist_ok=True)
    cue = cache / "cue.wav"
    segments = []
    fresh = reused = 0
    for index, ((start, stop), key) in enumerate(zip(ranges, keys)):
        folder = cache / key[:16]
        target = folder / "segment.mp4"
        trace = folder / "frames.sha256"
        if target.is_file() and trace.is_file():
            reused += 1
        else:
            folder.mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, MOTION_STUDIO_FRAME_RANGE=f"{start}:{stop}",
                       MOTION_STUDIO_SEGMENT_OUT=str(target),
                       MOTION_STUDIO_CUE=str(cue),
                       MOTION_STUDIO_FRAME_HASHES=str(trace))
            env.pop("MOTION_STUDIO_FILM_SEGMENTS", None)
            print(f"[segments] chapter {index + 1}/{len(ranges)} frames {start}-{stop}",
                  file=sys.stderr, flush=True)
            _run([sys.executable, str(here / "render.py"), str(source)], env=env)
            fresh += 1
        segments.append(dict(chapter=index + 1, start=start, stop=stop, key=key,
                             file=str(target), trace=str(trace)))

    listing = cache / "concat.txt"
    listing.write_text("".join(f"file '{Path(s['file']).resolve()}'\n" for s in segments),
                       encoding="utf-8")
    silent = Path("silent.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
          "-c", "copy", "-movflags", "+faststart", str(silent)])
    out = Path("output") / source.stem / "lesson.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(cue), "-c:v", "copy",
          "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])

    manifest = dict(schema=1, course=source.stem, preset=preset, crf=crf, fps=FPS,
                    total_frames=total_frames, rendered=fresh, reused=reused,
                    segments=segments)
    (cache / "segments.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[segments] {fresh} rendered, {reused} reused, {len(segments)} total",
          file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()