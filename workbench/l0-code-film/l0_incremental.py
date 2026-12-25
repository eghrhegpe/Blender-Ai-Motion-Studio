"""Content keys for the L0 code film: decide what a rebuild actually has to redo.

The film is rendered one event at a time. An event is a part landing plus the twelve frames
that show it, and what those frames look like depends on three things that change at very
different rates:

  * the part itself - its code line, label, footprint and the running triangle count
  * the camera - framing follows the bounding box of everything built so far, so a part
    edited early moves every later shot and a part edited late moves nothing before it
  * the renderer - engine, resolution, materials, lens

`segment_key` folds all three into one digest per event. Two builds that produce the same
digest for an event produce the same pixels for it, which is what makes reuse safe.

Nothing here imports bpy: the whole point is that "what has to be redone" is a question
about data, answerable in a unit test without a 60-second render.
"""

import hashlib
import struct
import zlib
import json
import os

SCHEMA = 1


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def digest_pixels(path):
    """Hash what a PNG shows, not the bytes it took to save it.

    Blender stamps a `tEXt Time` chunk into every frame, so two renders of the same picture
    differ byte for byte, and any layer keyed on the file bytes rebuilds itself for nothing.
    The digest covers the header (width, height, bit depth, colour type) plus the
    decompressed row data, filter bytes included. Two consequences worth knowing:

      * a different size or channel layout never collides, even when the row bytes happen to
        have the same length - 4x1 RGB and 3x1 RGBA both decompress to 13 bytes;
      * row filters are not decoded, so the same picture saved with a different filter byte
        hashes differently. That only costs a redundant composite, never a wrong reuse, and
        one Blender version picks the same filters for the same frame.

    Metadata such as `tEXt Time` is ignored, which is the whole point: a rerender of the same
    picture must hash the same.
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a png: " + path)
    parts = []
    header = b""
    offset = 8
    while offset + 8 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        body = data[offset + 8:offset + 8 + length]
        if kind == b"IHDR":
            header = body[:10]
        elif kind == b"IDAT":
            parts.append(body)
        elif kind == b"IEND":
            break
        offset += 12 + length
    return hashlib.sha256(header + zlib.decompress(b"".join(parts))).hexdigest()


def digest_tree(folder, names=("*.py",)):
    """Identity of the code that turns data into pixels."""
    digest = hashlib.sha256()
    for pattern in names:
        for path in sorted(__import__("pathlib").Path(folder).glob(pattern)):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def scene_signatures(geometry_digests, seed="genesis"):
    """Running scene signature: S_i = H(S_{i-1}, G_i).

    Frames after event i show every part that came before it, so their key has to depend on
    all of those parts, not just the newest one. Chaining keeps that cheap: one digest per
    part, folded in as the scene grows, instead of re-scanning every mesh per segment.
    """
    chained, rolling = [], seed
    for digest in geometry_digests:
        rolling = hashlib.sha256((rolling + digest).encode()).hexdigest()
        chained.append(rolling)
    return chained


def segment_key(signature, part, visible, frames, scene=""):
    """One digest per event.

    `part`, `visible` and `frames` arrive as plain JSON data on purpose: the caller has
    already rounded them, so a build and a rebuild agree to the last digit or not at all.
    `scene` is the running signature of everything visible, so a part rebuilt in place -
    same bounding box, same triangle count - still invalidates the frames it appears in.
    """
    payload = dict(signature=signature, part=part, visible=visible, frames=frames, scene=scene)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def segment_folder(root, key):
    return os.path.join(root, "v" + key[:12])


def plan_reuse(entry, key, folder, file_exists=os.path.isfile, digest=digest_file):
    """Return the frame list when this exact key can be reused, else None.

    Four ways to refuse: no record for the key, a different key, a frame missing from disk,
    and a frame whose bytes no longer hash to what was recorded (an interrupted write leaves
    a valid-looking PNG). Every frame is re-hashed: 12 frames of 640x360 PNG cost about
    15 ms, against 2.4 s to render that segment again. Checking only the first frame would
    have let a truncated frame 7 through.
    """
    if not entry or entry.get("key") != key:
        return None
    frames = entry.get("frames") or []
    if not frames:
        return None
    for item in frames:
        if not file_exists(os.path.join(folder, item["file"])):
            return None
    for item in frames:
        if digest(os.path.join(folder, item["file"])) != item["sha256"]:
            return None
    return frames


def changed_steps(seen, keys):
    """Which step indices would render again, given every key ever recorded."""
    return [step for step, key in enumerate(keys) if key not in seen]