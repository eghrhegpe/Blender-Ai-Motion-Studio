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
import json
import os

SCHEMA = 1


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def digest_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def digest_tree(folder, names=("*.py",)):
    """Identity of the code that turns data into pixels."""
    digest = hashlib.sha256()
    for pattern in names:
        for path in sorted(__import__("pathlib").Path(folder).glob(pattern)):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def segment_key(signature, part, visible, frames):
    """One digest per event.

    `part`, `visible` and `frames` arrive as plain JSON data on purpose: the caller has
    already rounded them, so a build and a rebuild agree to the last digit or not at all.
    """
    payload = dict(signature=signature, part=part, visible=visible, frames=frames)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def segment_folder(root, key):
    return os.path.join(root, "v" + key[:12])


def plan_reuse(entry, key, folder, file_exists=os.path.isfile, digest=digest_file):
    """Return the frame list when this exact key can be reused, else None.

    Four ways to refuse, all of them seen in practice: no record for the key, a different
    key, a frame missing from disk, and a frame whose bytes no longer hash to what was
    recorded (an interrupted write leaves a valid-looking PNG). One frame is re-hashed per
    segment; hashing all twelve would cost more than it protects against.
    """
    if not entry or entry.get("key") != key:
        return None
    frames = entry.get("frames") or []
    if not frames:
        return None
    for item in frames:
        if not file_exists(os.path.join(folder, item["file"])):
            return None
    first = frames[0]
    if digest(os.path.join(folder, first["file"])) != first["sha256"]:
        return None
    return frames


def changed_steps(seen, keys):
    """Which step indices would render again, given every key ever recorded."""
    return [step for step, key in enumerate(keys) if key not in seen]