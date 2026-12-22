"""Progressive geometry chunking for split online players (R7-A).

The offline monolithic viewer contract is untouched: this module only splits a
validated split-player payload into a small base payload (lesson metadata + the
first chunk needed to render the opening frame) plus per-step-range geometry
chunks that the split player fetches on demand.

Reconstruction is checked vertex-by-vertex against the original expanded
geometry: every chunk round-trips through the same geometry pool compaction used
by the existing split player, so restored coordinates must be bit-exact.

Data layout of a chunk payload (same packed 4-tuple contract as the existing
lesson geometry):
  [refs, frames, ir, pool]
    refs  : piece name -> pool row indexes used by this chunk's frames
    frames: frame rows for this chunk's step slice
    ir    : track poses for this chunk's step slice (+ step metadata)
    pool  : piece vertex/edge/triangle rows referenced by refs
"""
from copy import deepcopy
import json

import geometry_pool

DEFAULT_CHUNK_STEPS = 6
CHUNK_CACHE_CAP = 4  # decoded chunk payloads retained in the browser cache
EMBEDDED_CHUNKS = 1  # opening chunk(s) inline in lesson.data.js

SCHEMA_MARKER = "r7-progressive"


def _decode_expanded(data):
    """Return an expanded deep copy [pieces, frames, ir] for a validated payload."""
    geometry = data["geometry"]
    if len(geometry) == 4:
        pieces, frames, ir = geometry_pool.decode_pool(geometry)
    else:
        pieces, frames, ir = deepcopy(geometry[0]), deepcopy(geometry[1]), deepcopy(geometry[2])
    return deepcopy(pieces), deepcopy(frames), deepcopy(ir)


def _pack_chunk(pieces, frames, ir):
    """Pack one chunk the same way viewer_split._pack_geometry does for the full lesson."""
    ir_copy = deepcopy(ir)
    ir_copy["track"] = [list(pose) if isinstance(pose, list) else pose
                        for pose in ir_copy.get("track", [])]
    changed = False
    if geometry_pool.compact_selection_pool(ir_copy):
        changed = True
    if geometry_pool.compact_vertex_pool(ir_copy):
        changed = True
    packed_text = geometry_pool.encode_pool(pieces, frames, ir_copy)
    return json.loads(packed_text)


def _step_indexes(ir, frame_count):
    """Map each track pose to its step index; raise on an out-of-range pose."""
    track = ir.get("track", [])
    step_count = len(ir["steps"])
    for pose in track:
        if isinstance(pose, list) and len(pose) > 1:
            step = pose[1]
            if not isinstance(step, int) or not 0 <= step < step_count:
                raise ValueError(f"chunk plan: track pose step {step!r} outside 0..{step_count - 1}")
    return track


def _build_chunk(pieces, frames, ir, step_slice, track):
    s0, s1 = step_slice
    chunk_frames = frames[s0:s1]
    names = set()
    for row in chunk_frames:
        for entry in row:
            if isinstance(entry, list) and entry:
                names.add(entry[0])
    chunk_pieces = {name: pieces[name] for name in sorted(names)}
    chunk_ir = {
        "fps": ir["fps"],
        "length": ir.get("length"),
        "steps": ir["steps"][s0:s1],
        "track": track,
    }
    packed = json.loads(json.dumps(_pack_chunk(chunk_pieces, chunk_frames, chunk_ir),
                                   ensure_ascii=False))
    return {
        "steps": [s0, s1],
        "frames": [s0, s1],
        "track": [0, len(track)],
        "payload": packed,
    }


def _decode_chunk(payload):
    return geometry_pool.decode_pool(payload)


def plan_chunks(data, chunk_steps=DEFAULT_CHUNK_STEPS):
    """Split a validated payload into base + chunks.

    Returns a dict with:
      base      : base lesson payload (deep copy; safe to serialize)
      chunks    : list of chunk descriptors, each with ``payload`` (4-tuple)
      report    : size / policy metrics for the build manifest and docs
    """
    pieces, frames, ir = _decode_expanded(data)
    step_count = len(ir["steps"])
    if step_count == 0:
        raise ValueError("chunk plan: lesson has no steps")
    track = ir.get("track", [])
    track = _step_indexes(ir, len(frames))  # validates pose step indexes

    step_groups = []
    for start in range(0, step_count, chunk_steps):
        step_groups.append((start, min(start + chunk_steps, step_count)))

    groups = []
    for s0, s1 in step_groups:
        group_track = [pose for pose in track
                       if isinstance(pose, list) and s0 <= pose[1] < s1]
        groups.append(((s0, s1), group_track))

    chunks = []
    for index, ((s0, s1), group_track) in enumerate(groups):
        chunks.append(_build_chunk(pieces, frames, ir, (s0, s1), group_track))
        chunks[-1]["index"] = index
        chunks[-1]["embedded"] = index < EMBEDDED_CHUNKS

    # Base payload: chunk 0 packed inline; full step metadata stays in the base
    # timeline so the whole navigation tree can render before any chunk loads.
    base_geometry = deepcopy(chunks[0]["payload"])
    base_ir = base_geometry[2]
    base_ir["steps"] = deepcopy(ir["steps"])
    base_ir["track"] = deepcopy(chunks[0]["payload"][2].get("track", []))

    base = deepcopy(data)
    base["geometry"] = base_geometry
    base["chunks"] = [
        {
            "index": c["index"],
            "steps": c["steps"],
            "frames": c["frames"],
            "track": c["track"],
            "embedded": c["embedded"],
            "bytes": len(json.dumps(c["payload"], ensure_ascii=False, separators=(",", ":"))),
        }
        for c in chunks
    ]
    base["chunk_policy"] = {
        "kind": SCHEMA_MARKER,
        "chunk_steps": chunk_steps,
        "cache_cap": CHUNK_CACHE_CAP,
        "embedded": EMBEDDED_CHUNKS,
        "chunks": len(chunks),
    }

    _reconstruction_matches(base, chunks, pieces, frames, ir)

    base_bytes = len(json.dumps(base, ensure_ascii=False, separators=(",", ":")))
    chunk_bytes = sum(len(json.dumps(c["payload"], ensure_ascii=False, separators=(",", ":")))
                      for c in chunks)
    report = {
        "chunk_count": len(chunks),
        "base_bytes": base_bytes,
        "chunk_bytes": chunk_bytes,
        "steps": step_count,
        "chunk_steps": chunk_steps,
        "cache_cap": CHUNK_CACHE_CAP,
    }
    return {"base": base, "chunks": chunks, "report": report}


def _reconstruction_matches(base, chunks, pieces, frames, ir):
    """Decode base + every chunk and compare vertex-by-vertex with the original."""
    base_pieces, base_frames, base_ir = _decode_expanded(base)
    merged_pieces = deepcopy(base_pieces)
    merged_frames = list(base_frames)
    merged_track = list(base_ir.get("track", []))

    for chunk in chunks[EMBEDDED_CHUNKS:]:
        c_pieces, c_frames, c_ir = _decode_chunk(chunk["payload"])
        for name, row in c_pieces.items():
            merged_pieces.setdefault(name, row)
        merged_frames.extend(c_frames)
        merged_track.extend(c_ir.get("track", []))

    if len(merged_frames) != len(frames):
        raise ValueError(f"chunk reconstruction: frames {len(merged_frames)} != {len(frames)}")
    original_track = ir.get("track", [])
    if len(merged_track) != len(original_track):
        raise ValueError(f"chunk reconstruction: track {len(merged_track)} != {len(original_track)}")
    if merged_pieces != pieces:
        raise ValueError("chunk reconstruction: pieces do not match the original geometry")
    if merged_frames != frames:
        raise ValueError("chunk reconstruction: frames do not match the original geometry")
    if merged_track != original_track:
        raise ValueError("chunk reconstruction: track poses do not match the original geometry")


def chunk_js(index, payload):
    """Serialize one chunk as an external JS file matching lesson.data.js quoting."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    body = body.replace("<", "\\u003c")
    return ("window.MOTION_LESSON_CHUNKS=window.MOTION_LESSON_CHUNKS||{};\n"
            f"window.MOTION_LESSON_CHUNKS[{index}]={body};\n")
