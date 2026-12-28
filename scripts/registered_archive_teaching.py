"""Read inputs from the immutable registered GLB recipe, not Python evaluation.

The event record is already bound by load_bound. The registry selects a single
public release and binds its archive and embedded final GLB. The recipe order
must exactly agree with the retained author events. This is not GUI evidence
or a claim that the original request bytes equal the normalized recipe.
"""
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import zipfile

SHA = re.compile(r"[0-9a-f]{64}")


def _hash(b):
    return hashlib.sha256(b).hexdigest()


def _matches(b, meta):
    return len(b) == meta["size"] and _hash(b) == meta["sha256"]


def _require(ok):
    if not ok:
        raise ValueError("unbound registered native recipe")


def registered_native_ops(course_file, bound, archive_path, entry):
    try:
        path = Path(course_file)
        course, events = bound["course"], bound["events"]
        _require(course["source"]["entry"] == "make" and events
                 and entry["course"] == path.parent.name
                 and entry["inputs"]["course_sha256"] == _hash(path.read_bytes()))
        meta = entry["entry"]
        _require(meta["native_archive_in_release"] is True and meta["publication_kind"] == "procedural")
        payload_bytes = (path.parent / "events.json").read_bytes()
        event_meta = course["evidence"]["events"]
        _require(_hash(payload_bytes) == event_meta["sha256"] and len(payload_bytes) == event_meta["bytes"])
        payload = json.loads(payload_bytes)
        _require(payload["events"] == events)
        archive = Path(archive_path)
        _require(archive.is_file() and not archive.is_symlink())
        data = archive.read_bytes()
        _require(_matches(data, entry["assets"]["final.arcd"])
                 and _hash(data) == payload["sourceArchiveSha256"])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            _require(len(z.namelist()) == len(set(z.namelist())))
            info = z.getinfo("registration/model.glb")
            _require(info.file_size == entry["assets"]["final.glb"]["size"] and not info.flag_bits & 1)
            raw = z.read(info)
        _require(_matches(raw, entry["assets"]["final.glb"]) and _hash(raw) == events[-1]["checkpointSha256"])
        magic, version, total, length, kind = struct.unpack_from("<4sIIII",raw)
        _require(magic == b"glTF" and version == 2 and total == len(raw)
                 and kind == 0x4e4f534a and 20+length <= total)
        doc = json.loads(raw[20:20+length])
        recipe = doc["asset"]["extras"]["arachneHardSurface"]
        steps = recipe["steps"]
        _require(recipe["version"] == 2 and recipe["frames"] == []
                 and isinstance(steps,list) and len(steps) == len(events))
        proof = payload.get("nativeEvidence")
        if proof is not None:
            _require(proof["archiveSha256"] == _hash(data)
                     and proof["registeredGlbSha256"] == _hash(raw))
        lines = bound["script"].splitlines()
        for i,(event,op) in enumerate(zip(events,steps,strict=True)):
            _require(type(event["index"]) is int and event["index"] == i
                     and all(type(event[k]) is int and event[k] == i+1 for k in ("nativeRevision","nativeStateIndex"))
                     and isinstance(op,dict) and op["type"] == event["nativeType"]
                     and all(isinstance(event[k],str) and SHA.fullmatch(event[k]) for k in
                             ("checkpointSha256","requestSha256","receiptSha256"))
                     and 1 <= event["line"] <= len(lines) and lines[event["line"]-1] == event["sourceText"]
                     and 1 <= event["directNativeOperationLine"] <= len(lines)
                     and lines[event["directNativeOperationLine"]-1] == event["directNativeOperationText"])
        return dict(enumerate(steps))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,struct.error,zipfile.BadZipFile,RuntimeError):
        return {}
