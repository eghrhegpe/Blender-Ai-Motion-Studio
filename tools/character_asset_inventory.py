"""Inventory the character assets that actually exist on a machine.

Why this exists: the repo only tracks documents and evidence JSONs — every mesh
lives under git-ignored `build/` directories, so a fresh clone (or a different
device) legally reports "no character asset". That statement is true for the
clone and false for the machine. This script replaces the argument with a
re-runnable record: every model file found under the given roots, its size,
sha256, format, and — for glTF/VRM — whether it really carries a head mesh,
face morph targets, a skeleton and VRM metadata.

Run:
    python3 tools/character_asset_inventory.py --out docs/media/evidence/character-assets/inventory.json
    python3 tools/character_asset_inventory.py --root /home/user --root /data --max-depth 6

Pure Python: glTF/GLB/VRM is parsed from the container header, no Blender needed.
`.blend` files are recorded by size/sha256 only (marked requires_blender) because
their object table is zstd-compressed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
from datetime import datetime, timezone
from pathlib import Path

MODEL_SUFFIXES = {".vrm", ".glb", ".blend"}
HEADISH = re.compile(r"(head|face|eye|hair|頭|顔|脸|眼|发)", re.IGNORECASE)
HASH_LIMIT = 512 * 1024 * 1024  # hash files up to 512 MiB; larger ones record size only
SCHEMA = "character-asset-inventory/v1"


def sha256_of(path: Path) -> str | None:
    if path.stat().st_size > HASH_LIMIT:
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_gltf_json(path: Path) -> tuple[dict | None, str]:
    """Return (glTF JSON chunk, reason) for a .glb/.vrm container."""
    try:
        with path.open("rb") as f:
            head = f.read(12)
            if len(head) < 12:
                return None, "truncated_header"
            if head[:4] != b"glTF":
                return None, "not_gltf_magic"
            while True:
                chunk = f.read(8)
                if len(chunk) < 8:
                    return None, "no_json_chunk"
                length, kind = struct.unpack("<I4s", chunk)
                if length > 256 * 1024 * 1024:
                    return None, "json_chunk_too_large"
                data = f.read(length)
                if len(data) < length:
                    return None, "truncated_json_chunk"
                if kind.rstrip(b"\x00") == b"JSON":
                    return json.loads(data.decode("utf-8", "replace")), "ok"
    except OSError as exc:
        return None, f"os_error:{exc.errno}"
    except (ValueError, struct.error):
        return None, "json_or_struct_error"


def describe_gltf(doc: dict) -> dict:
    nodes = doc.get("nodes") or []
    meshes = doc.get("meshes") or []
    accessors = doc.get("accessors") or []
    names = [n.get("name", "") for n in nodes] + [m.get("name", "") for m in meshes]
    head_names = sorted({n for n in names if n and HEADISH.search(n)})

    morph_nodes, triangles, primitives = [], 0, 0
    for mesh in meshes:
        for prim in mesh.get("primitives") or []:
            primitives += 1
            if prim.get("targets"):
                morph_nodes.append(mesh.get("name", ""))
            idx = prim.get("indices")
            if isinstance(idx, int) and idx < len(accessors):
                triangles += int(accessors[idx].get("count", 0)) // 3

    skins = doc.get("skins") or []
    joints = max((len(s.get("joints") or []) for s in skins), default=0)
    used = doc.get("extensionsUsed") or []
    vrm_ext = next((e for e in used if e in ("VRM", "VRMC_vrm")), None)
    meta = None
    if vrm_ext:
        ext = (doc.get("extensions") or {}).get(vrm_ext) or {}
        meta = ext.get("meta") or {}
        if meta:
            meta = {k: meta.get(k) for k in ("title", "author", "licenseName", "version", "name")
                    if meta.get(k) is not None}

    return {
        "kind": "vrm" if vrm_ext else "glb",
        "generator": (doc.get("asset") or {}).get("generator"),
        "meshes": len(meshes),
        "primitives": primitives,
        "triangles": triangles,
        "nodes": len(nodes),
        "skins": len(skins),
        "joints": joints,
        "materials": len(doc.get("materials") or []),
        "images": len(doc.get("images") or []),
        "morph_meshes": sorted(set(m for m in morph_nodes if m)),
        "head_like_names": head_names[:12],
        "head_like_count": len(head_names),
        "has_head_mesh": bool(head_names),
        "has_face_morphs": any(HEADISH.search(m) for m in morph_nodes if m),
        "vrm_extension": vrm_ext,
        "vrm_meta": meta,
    }


def scope_of(path: Path) -> str:
    """repo = this clone; sibling = another motion-studio* tree; home = chat scratch / downloads."""
    home = Path.home()
    text = str(path)
    if "/motion-studio-body-gt/" in text:
        return "repo"
    if "/motion-studio" in text:
        return "sibling_repo"
    return "home" if text.startswith(str(home)) else "external"


def scan(root: Path, max_depth: int, follow_links: bool = False) -> list[dict]:
    root = root.expanduser().resolve()
    found = []
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=follow_links):
        here = Path(dirpath)
        if len(here.parts) - base_depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".git"))
        for name in sorted(filenames):
            path = here / name
            if path.suffix.lower() not in MODEL_SUFFIXES:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            entry = {
                "path": str(path),
                "suffix": path.suffix.lower(),
                "bytes": stat.st_size,
                "mtime_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": sha256_of(path) if path.suffix.lower() != ".blend" or stat.st_size <= HASH_LIMIT else None,
            }
            if path.suffix.lower() in (".vrm", ".glb"):
                doc, reason = read_gltf_json(path)
                if doc is None:
                    entry.update({"kind": "unreadable", "reason": reason})
                else:
                    entry.update(describe_gltf(doc))
            else:
                entry["kind"] = "blend"
                entry["requires_blender"] = True
            entry["scope"] = scope_of(path)
            found.append(entry)
    return found


def repo_tracked_models(repo: Path) -> dict:
    """What a fresh clone of this repo really contains (git-tracked model files)."""
    import subprocess

    try:
        out = subprocess.run(["git", "-C", str(repo), "ls-files"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {"available": False}
    tracked = [f for f in out.splitlines() if Path(f).suffix.lower() in MODEL_SUFFIXES]
    return {"available": True, "tracked_model_files": tracked, "count": len(tracked)}


def summarise(files: list[dict]) -> dict:
    vrm = [f for f in files if f.get("kind") == "vrm"]
    glb = [f for f in files if f.get("kind") == "glb"]
    blend = [f for f in files if f.get("kind") == "blend"]
    with_head = [f for f in files if f.get("has_head_mesh")]
    with_face_morphs = [f for f in files if f.get("has_face_morphs")]
    return {
        "total_files": len(files),
        "total_bytes": sum(f.get("bytes", 0) for f in files),
        "vrm": len(vrm),
        "glb": len(glb),
        "blend": len(blend),
        "unreadable": sum(1 for f in files if f.get("kind") == "unreadable"),
        "by_scope": {s: sum(1 for f in files if f.get("scope") == s)
                     for s in sorted({f.get("scope", "?") for f in files})},
        "with_head_like_names": len(with_head),
        "with_face_morph_targets": len(with_face_morphs),
        "with_skeleton": sum(1 for f in files if (f.get("joints") or 0) > 0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", action="append", default=None,
                        help="root directory to scan (repeatable; default: the repo and the user home)")
    parser.add_argument("--max-depth", type=int, default=6)
    parser.add_argument("--out", type=Path, default=Path("docs/media/evidence/character-assets/inventory.json"))
    parser.add_argument("--print-limit", type=int, default=25)
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[1]
    roots = [Path(r) for r in args.root] if args.root else [Path.home(), repo]

    files: list[dict] = []
    seen: set[str] = set()
    per_root = []
    for root in roots:
        if not root.exists():
            per_root.append({"root": str(root), "exists": False, "files": 0})
            continue
        found = scan(root, args.max_depth)
        per_root.append({"root": str(root.resolve()), "exists": True, "files": len(found)})
        for entry in found:
            if entry["path"] in seen:
                continue
            seen.add(entry["path"])
            files.append(entry)

    files.sort(key=lambda f: (f.get("kind", ""), f["path"]))
    report = {
        "schema": SCHEMA,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "machine": {"host": os.uname().nodename, "roots": per_root, "max_depth": args.max_depth},
        "repo": {"path": str(repo), **repo_tracked_models(repo)},
        "summary": summarise(files),
        "files": files,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=False), encoding="utf-8")

    s = report["summary"]
    print(f"wrote {args.out}")
    print(f"files={s['total_files']} ({s['total_bytes']/2**30:.2f} GiB)  vrm={s['vrm']} glb={s['glb']} blend={s['blend']} unreadable={s['unreadable']}")
    print(f"head-like names={s['with_head_like_names']}  face morph targets={s['with_face_morph_targets']}  skinned={s['with_skeleton']}")
    print(f"repo tracked model files: {report['repo'].get('count', 'n/a')}")
    for root in per_root:
        print(f"  root {root['root']} -> {root['files']} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())