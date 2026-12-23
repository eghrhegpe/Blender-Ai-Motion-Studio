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
import hashlib
import json

import geometry_pool

DEFAULT_CHUNK_STEPS = 6
DEFAULT_CHUNK_TARGET_BYTES = 500_000  # split oversize step ranges so random seeks stay cheap
# R8 subtraction: small lessons gain nothing from extra chunk requests. Keep the
# whole geometry in one embedded payload when it is below 200KB or <= 12 steps.
DEFAULT_MIN_SPLIT_BYTES = 200_000
DEFAULT_MIN_SPLIT_STEPS = 12
CHUNK_CACHE_CAP = 4  # decoded chunk payloads retained in the browser cache
EMBEDDED_CHUNKS = 1  # opening chunk(s) inline in lesson.data.js

SCHEMA_MARKER = "r7-progressive"
CHUNK_SCHEMA = 2  # cached schema=1 split players reject this explicitly instead of hiding chunks

# R8 strategy thresholds (packed full-geometry bytes). Tuned from the browser
# A/B/C benchmark recorded in docs/R8-PLAYER-RELIABILITY.md:
#   A single embedded payload  <= single_max_bytes
#   B chapter-granular chunks  <= chapter_max_bytes
#   C step-range chunks        >  chapter_max_bytes (or single huge chapter)
DEFAULT_SINGLE_MAX_BYTES = 1_500_000
DEFAULT_CHAPTER_MAX_BYTES = 6_000_000
DEFAULT_CHUNK_TIMEOUT_MS = 8000
DEFAULT_CHUNK_RETRY_MS = 1500


def _decode_expanded(data):
    """Return an expanded deep copy [pieces, frames, ir] for a validated payload."""
    geometry = deepcopy(data["geometry"])
    if len(geometry) == 4:
        pieces, frames, ir = geometry_pool.decode_pool(geometry)
    else:
        pieces, frames, ir = geometry[0], geometry[1], geometry[2]
    return pieces, frames, ir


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


def _split_groups(pieces, frames, ir, track, chunk_steps, max_chunk_bytes):
    """Build step ranges, recursively splitting any range above the byte budget.

    A single dense step (e.g. subdivision frame) can still exceed the budget; it
    stays alone because splitting inside a step would break pose semantics.
    """
    def group_bytes(s0, s1, group_track):
        built = _build_chunk(pieces, frames, ir, (s0, s1), group_track)
        return len(json.dumps(built["payload"], ensure_ascii=False, separators=(",", ":")))

    groups = []
    def add(s0, s1):
        group_track = [pose for pose in track
                       if isinstance(pose, list) and s0 <= pose[1] < s1]
        if max_chunk_bytes and s1 - s0 > 1 and group_bytes(s0, s1, group_track) > max_chunk_bytes:
            mid = (s0 + s1) // 2
            add(s0, mid)
            add(mid, s1)
        else:
            groups.append(((s0, s1), group_track))

    for start in range(0, len(ir["steps"]), chunk_steps):
        add(start, min(start + chunk_steps, len(ir["steps"])))
    return groups


def _preview_payload(pieces, frames, ir):
    """Pack only the final frame so the opening 成品预览 is accurate without all chunks."""
    if not frames:
        return None
    row = frames[-1]
    names = sorted({entry[0] for entry in row
                    if isinstance(entry, list) and entry and isinstance(entry[0], str)})
    if not names:
        return None
    preview_pieces = {name: pieces[name] for name in names if name in pieces}
    dummy_ir = {"fps": ir.get("fps", 30), "length": 1, "steps": [], "track": []}
    return json.loads(json.dumps(_pack_chunk(preview_pieces, [row], dummy_ir),
                                 ensure_ascii=False))


def _chapter_of(data, step_index):
    steps = data.get("steps") or []
    if isinstance(steps, list) and 0 <= step_index < len(steps) and isinstance(steps[step_index], dict):
        return steps[step_index].get("chapter", 0)
    return 0


def plan_chunks(data, chunk_steps=DEFAULT_CHUNK_STEPS, max_chunk_bytes=DEFAULT_CHUNK_TARGET_BYTES,
                min_split_bytes=DEFAULT_MIN_SPLIT_BYTES, min_split_steps=DEFAULT_MIN_SPLIT_STEPS,
                strategy=None, single_max_bytes=DEFAULT_SINGLE_MAX_BYTES,
                chapter_max_bytes=DEFAULT_CHAPTER_MAX_BYTES,
                timeout_ms=DEFAULT_CHUNK_TIMEOUT_MS, retry_ms=DEFAULT_CHUNK_RETRY_MS):
    """Split a validated payload into base + chunks.

    Small lessons (<= ``min_split_steps`` steps or a packed single-step-range
    payload below ``min_split_bytes``) stay in one embedded chunk: no external
    chunk requests are generated, but the same base/preview/player contract
    still applies. Pass thresholds of 0 to force partitioning.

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

    def packed_bytes(payload):
        return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))

    whole = _build_chunk(pieces, frames, ir, (0, step_count), track)
    full_geometry_bytes = packed_bytes(whole["payload"])
    single = step_count <= min_split_steps or full_geometry_bytes < min_split_bytes
    if strategy is None:
        mode = "single" if single else "chunked"
    else:
        want = str(strategy).strip().lower()
        if want in ("a", "single"):
            mode = "single"
        elif want in ("b", "chapter"):
            mode = "chapter"
        elif want in ("c", "chunked", "chunks"):
            mode = "chunked"
        elif want == "auto":
            if single or step_count <= min_split_steps or full_geometry_bytes < min_split_bytes \
                    or full_geometry_bytes <= single_max_bytes:
                mode = "single"
            else:
                chapters = {step.get("chapter", 0) for step in data.get("steps", [])}
                mode = "chapter" if full_geometry_bytes <= chapter_max_bytes and len(chapters) > 1 else "chunked"
        elif want.startswith("chapter") and want.endswith("steps"):
            # Diagnostic compatibility; not used by auto.
            mode = "chunked"
        else:
            raise ValueError(f"chunk plan: unknown strategy {strategy!r}")
    if mode == "single":
        groups = [((0, step_count), track)]
    elif mode == "chapter":
        groups = []
        start = 0
        for step_index in range(1, step_count + 1):
            boundary = step_index == step_count or (
                _chapter_of(data, step_index) != _chapter_of(data, step_index - 1))
            if boundary:
                group_track = [pose for pose in track if isinstance(pose, list) and start <= pose[1] < step_index]
                groups.append(((start, step_index), group_track))
                start = step_index
    else:
        groups = _split_groups(pieces, frames, ir, track, chunk_steps, max_chunk_bytes)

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
    base["preview"] = _preview_payload(pieces, frames, ir)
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
    # Content-addressed policy id: chunk file names carry it, so a browser that
    # cached an older build's chunk can never mix it with a newer lesson.data.js.
    digest = hashlib.sha256()
    for c in chunks:
        digest.update(json.dumps(c["payload"], ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        digest.update(json.dumps(c["steps"], separators=(",", ":")).encode("utf-8"))
    policy_id = digest.hexdigest()[:12]
    base["schema"] = CHUNK_SCHEMA
    base["chunk_policy"] = {
        "kind": SCHEMA_MARKER,
        "id": policy_id,
        "strategy": mode,
        "chunk_steps": chunk_steps,
        "max_chunk_bytes": max_chunk_bytes,
        "cache_cap": CHUNK_CACHE_CAP,
        "embedded": EMBEDDED_CHUNKS,
        "chunks": len(chunks),
        "single": len(chunks) == 1,
        "min_split_bytes": min_split_bytes,
        "min_split_steps": min_split_steps,
        "single_max_bytes": single_max_bytes,
        "chapter_max_bytes": chapter_max_bytes,
        "timeout_ms": timeout_ms,
        "retry_ms": retry_ms,
    }

    _reconstruction_matches(base, chunks, pieces, frames, ir)

    base_bytes = packed_bytes(base)
    chunk_bytes = sum(packed_bytes(c["payload"]) for c in chunks)
    report = {
        "chunk_count": len(chunks),
        "single": len(chunks) == 1,
        "strategy": mode,
        "policy_id": policy_id,
        "base_bytes": base_bytes,
        "chunk_bytes": chunk_bytes,
        "max_chunk_bytes": max((packed_bytes(c["payload"]) for c in chunks), default=0),
        "preview_bytes": packed_bytes(base["preview"]) if base["preview"] else 0,
        "steps": step_count,
        "chunk_steps": chunk_steps,
        "chunk_target_bytes": max_chunk_bytes,
        "min_split_bytes": min_split_bytes,
        "min_split_steps": min_split_steps,
        "full_geometry_bytes": full_geometry_bytes,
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
        # decode_pool expands ir in place; never let validation rewrite the payload
        # that will be serialized to the browser.
        c_pieces, c_frames, c_ir = _decode_chunk(deepcopy(chunk["payload"]))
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


def chunk_js(index, payload, policy_id=None):
    """Serialize one chunk as an external JS file matching lesson.data.js quoting.

    With ``policy_id`` the payload is wrapped as ``{id, payload}`` so the player
    can reject a chunk served from a different build even if its URL was cached.
    """
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    body = body.replace("<", "\\u003c")
    if policy_id is not None:
        pid = json.dumps(str(policy_id))
        body = '{"id":' + pid + ',"payload":' + body + '}'
    return ("window.MOTION_LESSON_CHUNKS=window.MOTION_LESSON_CHUNKS||{};\n"
            f"window.MOTION_LESSON_CHUNKS[{index}]={body};\n")
