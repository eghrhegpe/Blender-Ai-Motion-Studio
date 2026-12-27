#!/usr/bin/env python3
"""Stage existing native evidence for local preview; no modeling, code execution or render."""
import argparse
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import zipfile
import zlib

import arachne_full as full

CORE = {"lesson.json", "guide-data.json", "micro-lesson.json"}
RECEIPTS = {"replay-report.json", "micro-replay-report.json"}
PAYLOAD = re.compile(r"(?:expected|inputs|micro)/[A-Za-z0-9_.-]+\.json")


def pin(data):
    return {"size": len(data), "sha256": full.sha(data)}


def safe_members(archive):
    names = archive.namelist()
    full.require(len(set(names)) == len(names), "duplicate ZIP members")
    for member in archive.infolist():
        name = member.filename.rstrip("/")
        path = PurePosixPath(name)
        full.require(name and not path.is_absolute() and path.as_posix() == name
                     and ".." not in path.parts and "\\" not in name and ":" not in name
                     and not stat.S_ISLNK(member.external_attr >> 16), f"unsafe ZIP member: {name}")
    return names


def lesson_members(path, *, archive_bytes=None):
    """Select only data the existing derivation/receipts consume, retaining bytes."""
    def wanted(name):
        return name in CORE | RECEIPTS or PAYLOAD.fullmatch(name)
    full.require(not path.is_symlink(), "lesson cannot be a symbolic link")
    if archive_bytes is None and path.is_dir():
        files = [p for p in path.iterdir() if wanted(p.name)]
        for child in ("expected", "inputs", "micro"):
            sub = path / child
            full.require(not sub.is_symlink(), "lesson payload directory is a symbolic link")
            if sub.is_dir():
                files.extend(p for p in sub.iterdir() if wanted(p.relative_to(path).as_posix()))
        names = {p.relative_to(path).as_posix(): p for p in files}
        full.require(all(p.is_file() and not p.is_symlink() for p in files), "unsafe lesson payload file")
        data = {name: p.read_bytes() for name, p in names.items()}
    else:
        with zipfile.ZipFile(io.BytesIO(archive_bytes) if archive_bytes is not None else path) as archive:
            data = {}
            for name in safe_members(archive):
                if wanted(name):
                    try:
                        data[name] = archive.read(name)
                    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
                        raise full.EvidenceError(f"invalid ZIP member: {name} ({exc})") from exc
    full.require(CORE <= data.keys(), "missing required lesson/guide/micro-plan JSON")
    return data


def stage(source, archive, lesson, out, scene, *, plan_chapters=()):
    plan_chapters = tuple(plan_chapters)
    scene = full.safe_scene_id(scene)
    source, archive, lesson, out = map(Path, (source, archive, lesson, out))
    for p in (source, archive, lesson):
        full.require(p.exists() and p.absolute() == p.resolve(), f"missing, noncanonical or symbolic input: {p}")
    out = out.absolute()
    full.require(not out.exists() and not out.is_symlink() and ".." not in out.parts
                 and out.parent.resolve() == out.parent, "output must be a fresh non-symbolic path")
    protected = (Path(__file__).resolve().parents[1], *(p.resolve() for p in (source, archive, lesson)))
    full.require(all(not out.is_relative_to(p) and not p.is_relative_to(out) for p in protected),
                 "output must not overlap repository or inputs")
    blobs = {"source.zip": source.read_bytes(), "scene.arcd": archive.read_bytes()}
    for raw in blobs.values():
        with zipfile.ZipFile(io.BytesIO(raw)) as package:
            safe_members(package)
    with zipfile.ZipFile(io.BytesIO(blobs["source.zip"])) as package:
        trajectory = full.read_json(package, full.TRAJECTORY + "trajectory.json")
    # Parse the exact ZIP bytes recorded in the receipt. Rechecking the full
    # ZIP digest later also covers unselected entries, without reinflating it.
    lesson_bytes = lesson.read_bytes() if lesson.is_file() else None
    lesson_zip_pin = pin(lesson_bytes) if lesson_bytes is not None else None
    members = lesson_members(lesson, archive_bytes=lesson_bytes)
    del lesson_bytes
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as package:
        for name in sorted(members):
            package.writestr(zipfile.ZipInfo(name), members[name], compress_type=zipfile.ZIP_DEFLATED)
    blobs["tutorial.zip"] = data.getvalue()
    pins = {name: pin(raw) for name, raw in blobs.items()}
    stages = trajectory["stages"]
    work = {"id": scene, "title": trajectory["title"], "parts": stages[-1]["partCount"],
            "chapters": len(stages) - 1, "files": pins}
    out.mkdir(parents=True, exist_ok=False)
    try:
        base = out / full.BASE
        target = base / scene
        target.mkdir(parents=True)
        for name, raw in blobs.items():
            (target / name).write_bytes(raw)
        (base / "catalog.json").write_bytes(full.json_bytes({"schema": 1, "works": [work]}))
        # Reuse the same strict validator exactly once. Optional plans consume
        # the fresh verified data in-process; all temporary derivation files are
        # still discarded, with no render or reusable on-disk trust cache.
        plans = []
        with tempfile.TemporaryDirectory(prefix="arachne-stage-check-") as tmp:
            verified = Path(tmp) / "verified"
            if plan_chapters:
                from arachne_preview import derive_plans
                plans = derive_plans(out, scene, verified, chapters=plan_chapters)
                proof = plans[0]["sourceProof"]
            else:
                proof = full.derive(out, scene, verified)
        full.require(not lesson.is_symlink(), "lesson cannot be a symbolic link")
        if lesson_zip_pin is None:
            unchanged = lesson.is_dir() and lesson_members(lesson) == members
        else:
            unchanged = lesson.is_file() and pin(lesson.read_bytes()) == lesson_zip_pin
        full.require(unchanged and source.read_bytes() == blobs["source.zip"] and archive.read_bytes() == blobs["scene.arcd"],
                     "source evidence changed during staging")
    except BaseException:
        shutil.rmtree(out)
        raise
    result = {"root": str(out), "scene": scene, "files": pins, "lessonJsonMembers": len(members),
              "inputTutorialZip": lesson_zip_pin, "parts": proof["parts"],
              "chapters": proof["chapters"], "teaching": proof["teaching"]}
    if plans:
        result["previewPlans"] = plans
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "archive", "lesson", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--scene", required=True, type=full.safe_scene_id)
    parser.add_argument("--plan-chapter", type=int, action="append", default=[],
                        help="emit an independent read-only plan for this chapter while staging; repeat as needed")
    args = parser.parse_args()
    print(json.dumps(stage(args.source, args.archive, args.lesson, args.out, args.scene,
                           plan_chapters=args.plan_chapter), ensure_ascii=False))


if __name__ == "__main__":
    main()
