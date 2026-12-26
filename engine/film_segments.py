"""Render content-addressed silent chapter segments and mux an independent cue.

Opt in with MOTION_STUDIO_FILM_SEGMENTS=1. The default renderer is unchanged.
A chapter prefix alone is not a complete key: title/step count, final-asset
bookends, camera fit, and the interpolated pointer can depend on later input.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

FPS = 30
SCHEMA = 2


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _digest(value):
    return hashlib.sha256(_json(value)).hexdigest()


def _sha_file(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _add(digest, value):
    # Length framing avoids ambiguous concatenations.
    raw = _json(value)
    digest.update(len(raw).to_bytes(8, "big"))
    digest.update(raw)


def _atomic_write(path, raw):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name+".",
                                     delete=False) as f:
        staged = Path(f.name)
        try:
            f.write(raw)
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    try:
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def chapter_frame_ranges(step_counts, starts12, total_frames):
    """Return [(start, stop)] film-frame ranges for nonempty chapters."""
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


def segment_keys(lesson, engine_id, salt, *, ranges, geometry_keys,
                 frame_keys, final_geometry_key):
    """Key nonempty segments by actual render dependencies, retaining prefix reuse.

    Geometry keys include evaluated prefix state. Frame keys include the real
    fitted camera and pointer positions/clicks for that interval. The first and
    last intervals contain completed-asset bookends, so both bind final geometry.
    """
    chapters = lesson["chapters"]
    nonempty = sum(bool(c["steps"]) for c in chapters)
    if (not nonempty or not final_geometry_key
            or not (len(ranges) == len(geometry_keys) == len(frame_keys) == nonempty)
            or ranges[0][0] != 0
            or any(a >= b for a,b in ranges)
            or any(ranges[i-1][1] != ranges[i][0] for i in range(1, nonempty))):
        raise ValueError("invalid or incomplete segment dependency plan")
    # Conservative full top-level course input: custom theme, title, views,
    # materials, colors, subtitle, cursor and future presentation fields.
    common = _digest({"schema": SCHEMA, "engine": engine_id, "salt": salt,
        "course": {k: v for k,v in lesson.items() if k != "chapters"},
        "total_steps": sum(len(c["steps"]) for c in chapters)})
    keys = []
    prefix = hashlib.sha256()
    for chapter_no, chapter in enumerate(chapters, 1):
        _add(prefix, chapter)
        if not chapter["steps"]:
            continue
        index = len(keys)
        payload = {"common": common, "prefix": prefix.hexdigest(),
                   "chapter": chapter_no, "range": ranges[index],
                   "geometry": geometry_keys[index], "frames": frame_keys[index]}
        if index in (0, nonempty-1):
            payload["final_geometry"] = final_geometry_key
        keys.append(_digest(payload))
    return keys


def _array_digest(value):
    import numpy as np
    array = np.ascontiguousarray(value)
    if array.dtype.hasobject:
        raise ValueError("cannot bind nonnumeric evaluated geometry")
    digest = hashlib.sha256()
    _add(digest, [array.shape, array.dtype.str])
    digest.update(array.tobytes())
    return digest.hexdigest()


def geometry_dependencies(cut, counts):
    """Hash the evaluated state once per unique mesh and increment by chapter."""
    snaps = cut.snaps
    topo = cut.overlay.topo
    stacks = cut.overlay._modifier_stacks()
    count = sum(counts)
    if len(snaps) != count+1 or len(topo) != count or len(cut.S) != count:
        raise ValueError("geometry export does not match course timeline")
    if stacks is not None and len(stacks) != count+1:
        raise ValueError("modifier stack export does not match course timeline")
    # The director has already read wire in normal operation. Reuse it rather
    # than parse all mesh JSON again (large courses keep hundreds of MB).
    director_state = cut.director._SCENE
    wire_path = cut.out / "wire.json"
    wire = director_state[1] if director_state is not None else (
        json.loads(wire_path.read_text(encoding="utf-8")) if wire_path.is_file() else {})
    mesh_hashes = {}
    prefix = hashlib.sha256()

    def add_snapshot(index):
        snapshot = snaps[index]
        _add(prefix, snapshot)
        _add(prefix, stacks[index] if stacks is not None else None)
        for row in snapshot:
            key = row[0]
            if key not in mesh_hashes:
                mesh_hashes[key] = _digest([_array_digest(cut.meshes[key]), wire.get(key)])
            _add(prefix, mesh_hashes[key])

    add_snapshot(0)
    step = 0
    keys = []
    for steps in counts:
        if not steps:
            continue
        for _ in range(steps):
            _add(prefix, cut.S[step])  # includes actual director-selected view
            _add(prefix, topo[step])
            step += 1
            add_snapshot(step)
        keys.append(prefix.hexdigest())

    # cut.hero uses this actual evaluated completed asset, not the first
    # chapter's state. Bind the world-space shaded rows, order and palette.
    final_key = _digest({
        "rows": [_array_digest(r) for r in cut.final],
        "names": list(cut._final_names),
        "tints": [_array_digest(r) for r in cut._final_tints],
        "materials": [_array_digest(r) for r in cut._final_mats],
    })
    return keys, final_key


def frame_dependencies(cut, pointer, ranges):
    """Hash sampled fit/camera/close and actual pointer, including next-key lookahead.

    The rasterizer clips the model-dependent layout further; evaluated mesh
    bindings cover that. This schedules no rendered frames and performs no
    image readback. Bookend transitions target the first/last sample in the
    same interval, with final geometry bound separately.
    """
    positions = {}

    def position(n):
        if n not in positions:
            positions[n] = [float(x) for x in pointer.position(n)]
        return positions[n]

    keys = []
    for start, stop in ranges:
        digest = hashlib.sha256()
        for n in range(start, stop):
            m = cut.sample(n)
            if m is None:
                continue
            view = cut.viewtime(m.step,m.local,m.phase)
            # Empty rows expose the same evaluated fit track and camera; the
            # actual geometry-dependent clipping is a deterministic function of
            # these facts and the separately bound evaluated mesh prefix.
            right,up,eye,zoom,close,origin,_ = cut.layout(view, [])
            clicks = [(t, kind, [float(x) for x in pointer.path[t]])
                      for t,kind in pointer.clicks.items() if 0 <= n-t < 20]
            _add(digest, [n,m.step,m.phase,m.scene_time,view,
                [float(x) for x in right],[float(x) for x in up],[float(x) for x in eye],
                float(zoom),float(close),[float(x) for x in origin],
                [position(n-age) for age in range(9)], clicks])
        keys.append(digest.hexdigest())
    return keys


def _engine_id(folder):
    digest = hashlib.sha256()
    for path in sorted(Path(folder).glob("*.py")):
        _add(digest,[path.name,_sha_file(path)])
    return digest.hexdigest()


def _render_salt(cut, preset, crf):
    import numpy
    import PIL
    fonts = []
    for bold in (False,True):
        face = cut.font(20,bold)
        file = Path(os.fsdecode(face.path))
        fonts.append([_sha_file(file),face.index])
    info = cut.gpu.ctx.info
    env_names = ("MOTION_STUDIO_THEME","MOTION_STUDIO_FONT","MOTION_STUDIO_FONT_BOLD",
                 "MOTION_STUDIO_FONT_INDEX","MOTION_STUDIO_DIRECTOR",
                 "MOTION_STUDIO_TERMINAL_FRAME","MOTION_STUDIO_GL_BACKEND",
                 "MOTION_STUDIO_COLOR_CACHE","MOTION_STUDIO_OVERLAY_CACHE",
                 "MOTION_STUDIO_PIPE_BYTES")
    return {"preset": preset, "crf": crf, "fps": FPS,
            "theme": cut.theme.fingerprint(cut.THEME), "fonts": fonts,
            "numpy": numpy.__version__, "pillow": PIL.__version__,
            "python": list(sys.version_info[:3]),
            "gl": {k: info.get(k) for k in ("GL_VENDOR","GL_RENDERER","GL_VERSION")},
            "environment": {k: os.environ.get(k,"") for k in env_names}}


def cached_cue(cache, wav):
    """Bind the cue name to actual bytes; repair corruption even on 100% video hits."""
    sha = hashlib.sha256(wav).hexdigest()
    path = Path(cache) / ("cue."+sha+".wav")
    if not path.is_file() or _sha_file(path) != sha:
        _atomic_write(path,wav)
    return path, sha


def _segment_receipt(folder, key, frames):
    target, trace = folder/"segment.mp4", folder/"frames.sha256"
    if not target.is_file() or not trace.is_file() or not target.stat().st_size:
        raise ValueError("missing segment video/trace")
    with trace.open("r", encoding="ascii") as f:
        count = 0
        for count,line in enumerate(f,1):
            parts=line.strip().split()
            if (len(parts)!=2 or parts[0]!=str(count-1) or len(parts[1])!=64
                    or any(c not in "0123456789abcdef" for c in parts[1])):
                raise ValueError("invalid segment frame trace")
        if count != frames:
            raise ValueError("segment trace frame count differs from range")
    return {"key":key,"frames":frames,"video_sha256":_sha_file(target),
            "trace_sha256":_sha_file(trace)}


def _cache_hit(folder, key, frames):
    try:
        recorded=json.loads((folder/"receipt.json").read_text(encoding="utf-8"))
        return recorded==_segment_receipt(folder,key,frames)
    except (OSError,ValueError):
        return False


def _run(command, **kwargs):
    proc = subprocess.run(command, **kwargs)
    if proc.returncode:
        raise SystemExit(f"segment render failed: {' '.join(map(str, command))}")


def main():
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    import cut
    import pointer
    from render_feed import encode_profile
    from render_cues import cue_bytes, HZ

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
    geometry_keys, final_key = geometry_dependencies(cut, counts)
    frame_keys = frame_dependencies(cut,pointer,ranges)
    keys = segment_keys(lesson,_engine_id(here),_render_salt(cut,preset,crf),
                        ranges=ranges,geometry_keys=geometry_keys,frame_keys=frame_keys,
                        final_geometry_key=final_key)

    cache = Path(os.environ.get("MOTION_STUDIO_SEGMENT_CACHE", "film-segments"))
    cache.mkdir(parents=True, exist_ok=True)
    # Generate one exact deterministic cue independent of cache misses. Its
    # content is the identity, so A→B→A cannot mux the last run's cue by name.
    wav = cue_bytes(cut.at,cut.events,cut.offsets,cut.last,cut.total,FPS)
    cue, cue_sha = cached_cue(cache,wav)
    del wav
    segments = []
    fresh = reused = 0
    numbers=[i for i,c in enumerate(counts,1) if c]
    for chapter, (start,stop), key in zip(numbers,ranges,keys):
        folder = cache / key
        target = folder / "segment.mp4"
        trace = folder / "frames.sha256"
        if _cache_hit(folder,key,stop-start):
            reused += 1
        else:
            folder.mkdir(parents=True, exist_ok=True)
            # Never reuse incomplete files if a repair fails.
            (folder/"receipt.json").unlink(missing_ok=True)
            env = dict(os.environ, MOTION_STUDIO_FRAME_RANGE=f"{start}:{stop}",
                       MOTION_STUDIO_SEGMENT_OUT=str(target),
                       MOTION_STUDIO_FRAME_HASHES=str(trace))
            env.pop("MOTION_STUDIO_FILM_SEGMENTS", None)
            env.pop("MOTION_STUDIO_CUE",None)
            print(f"[segments] chapter {chapter}/{len(chapters)} frames {start}-{stop}",
                  file=sys.stderr, flush=True)
            _run([sys.executable, str(here / "render.py"), str(source)], env=env)
            receipt=_segment_receipt(folder,key,stop-start)
            _atomic_write(folder/"receipt.json",_json(receipt))
            fresh += 1
        segments.append(dict(chapter=chapter,start=start,stop=stop,key=key,
                             file=str(target.resolve()),trace=str(trace.resolve())))

    listing = cache / "concat.txt"
    _atomic_write(listing,"".join(f"file '{s['file']}'\n" for s in segments).encode("utf-8"))
    silent = Path("silent.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
          "-c", "copy", "-movflags", "+faststart", str(silent)])
    out = Path("output") / source.stem / "lesson.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(cue), "-c:v", "copy",
          "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])

    manifest = dict(schema=SCHEMA,course=source.stem,preset=preset,crf=crf,fps=FPS,
                    total_frames=total_frames,rendered=fresh,reused=reused,segments=segments,
                    cue={"file":cue.name,"sha256":cue_sha,"sample_rate":HZ,
                         "samples":round(cut.total*HZ)})
    _atomic_write(cache/"segments.json",(json.dumps(manifest,indent=2)+"\n").encode("utf-8"))
    print(f"[segments] {fresh} rendered, {reused} reused, {len(segments)} total",
          file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
