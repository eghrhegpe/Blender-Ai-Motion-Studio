"""Content-addressed cache for L3 preview render evidence (stdlib only).

``content_key`` hashes the verify script plus every file in the input, render
and optional v8 directories, so any content change yields a new key.
Only passed receipts (``preview-proof.json`` status == "passed" and every file
covered by ``SHA256SUMS``) are stored; ``reuse`` restores one into a fresh
``evidence/preview`` directory for ``tools/verify.py``.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

PROOF = "preview-proof.json"
SUMS = "SHA256SUMS"
_CHUNK = 1 << 20


def valid_preview(data):
    if not isinstance(data, dict) or data.get("schema") not in (
            "arachne-directed-preview-proof-v1", "arachne-directed-hold-preview-proof-v1"):
        return False
    encoded, anchors = data.get("encodedFrames"), data.get("verifiedAnchorFrames")
    video = data.get("video")
    if isinstance(video, dict):
        video = video.get("file")
    return (type(encoded) is int and type(anchors) is int and encoded > 0
            and 0 <= anchors <= encoded and isinstance(video, str) and bool(video.strip()))


def _file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _linked(path):
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _tree_digest(root):
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"cache key input is not a directory: {root}")
    if _linked(root):
        raise ValueError(f"Linked preview input cannot be cached: {root}")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if _linked(path):
            raise ValueError(f"Linked preview input cannot be cached: {path}")
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        digest.update(f"{rel}\0{path.stat().st_size}\0{_file_digest(path)}\n".encode("utf-8"))
    return digest.hexdigest()


def content_key(script, input_dir, render, v8_dir=None, extra=()):
    """Return a hex sha256 over script, input/render/v8 trees and extra flags."""
    parts = {
        "schema": "verify-preview-cache-key-v1",
        "script": _file_digest(Path(script)),
        "input": _tree_digest(input_dir),
        "render": _tree_digest(render),
        "v8": _tree_digest(v8_dir) if v8_dir is not None else None,
        "extra": [str(item) for item in extra],
    }
    blob = json.dumps(parts, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _entry(cache_root, key):
    if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError(f"invalid cache key: {key!r}")
    return Path(cache_root) / key


def _passed(entry):
    """Return the proof dict when entry is a complete, untampered passed receipt."""
    entry = Path(entry)
    if _linked(entry) or any(_linked(p) for p in entry.rglob("*")):
        return None
    entry = entry.resolve()
    try:
        proof = json.loads((entry / PROOF).read_text(encoding="utf-8"))
        lines = (entry / SUMS).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return None
    if not valid_preview(proof) or proof.get("status") != "passed":
        return None
    listed = set()
    for line in filter(None, lines):
        digest, sep, rel = line.partition("  ")
        if not sep or not rel or "\0" in rel:
            return None
        rel_path = Path(rel)
        if rel_path.anchor or ".." in rel_path.parts:
            return None
        path = (entry / rel_path).resolve()
        if not path.is_relative_to(entry) or not path.is_file():
            return None
        if path in listed or _file_digest(path) != digest:
            return None
        listed.add(path)
    actual = {p.resolve() for p in entry.rglob("*") if p.is_file() and p != entry / SUMS}
    return proof if listed == actual else None


def _publish(src, dest):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp-" + uuid.uuid4().hex[:8])
    try:
        shutil.copytree(src, tmp)
        if dest.exists():
            shutil.rmtree(dest)
        tmp.replace(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def store(cache_root, key, evidence_dir):
    """Cache a passed preview evidence directory under key; return True when stored."""
    entry = _entry(cache_root, key)
    if _passed(evidence_dir) is None:
        return False
    _publish(evidence_dir, entry)
    return True


def reuse(cache_root, key, dest):
    """Restore the cached passed receipt for key into dest; return its proof dict, else None."""
    entry = _entry(cache_root, key)
    proof = _passed(entry)
    if proof is not None:
        _publish(entry, dest)
    return proof
