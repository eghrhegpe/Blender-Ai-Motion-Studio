"""Turn a code-driven build film into a course folder.

A procedural course is not a list of `cmd` steps: one line of the build script
can add hundreds of parts, so the step list is the *event log* the builder
reported, grouped into chapters. The film is already rendered (the builder's own
frames plus the code panel), so this tool does not touch Blender.

    python3 tools/import_build_film.py \
        --film-json ~/…/native/out_many/film.json \
        --timeline  ~/…/native/out_many/timeline.json \
        --mp4       ~/…/native/out_many/build_film.mp4 \
        --script    ~/…/native/asset_many.py \
        --slug      quarry-procedural \
        --title     "地形与 2,674 个零件" \
        --subtitle  "一行循环生成两千多个零件" \
        --summary   "地形用位移，零件用循环散布，每个零件一步"

It writes courses/<slug>/<slug>.json, courses/<slug>/<slug>_build.py,
courses/<slug>/catalog-entry.json and build/<slug>/output/<slug>/lesson.mp4.
Existing course files are never overwritten unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIGITS = re.compile(r"^(.*?)(\d+)$")


def group(name):
    """`part0417` -> `part`; anything without a number is its own group."""
    match = DIGITS.match(name or "")
    if match is None:
        return name or "step"
    return match.group(1) or name


def load(film_json, timeline):
    payload = json.loads(Path(film_json).read_text(encoding="utf8"))
    shots = json.loads(Path(timeline).read_text(encoding="utf8"))
    events = payload["events"]
    by_index = {event["index"]: event for event in events}
    # The timeline was written by the composer, so a shot's frame/time is exact;
    # recomputing it here from the frame budget would drift.
    rows = []
    for shot in shots["shots"]:
        event = by_index.get(shot["step"])
        if event is None:
            continue
        rows.append(dict(shot=shot["shot"], frame=shot["frame"], step=shot["step"],
                         name=shot["name"] or event["name"], line=shot["line"] or event["line"],
                         parts=shot["parts"], triangles=shot["triangles"]))
    return payload, shots, rows


def chunk(rows, per_chapter):
    """Consecutive chapters of at most `per_chapter` shots, split on name groups."""
    chapters, current = [], []
    for row in rows:
        if current and (len(current) >= per_chapter
                        or group(row["name"]) != group(current[0]["name"])):
            chapters.append(current)
            current = []
        current.append(row)
    if current:
        chapters.append(current)
    return chapters


def label(block):
    base = group(block[0]["name"])
    first, last = block[0]["parts"], block[-1]["parts"]
    if len(block) == 1 and first == last:
        return base
    return "%s %d–%d" % (base, first, last)


def build_chapters(rows, fps, per_chapter):
    chapters = []
    for block in chunk(rows, per_chapter):
        lines = [row["line"] for row in block if row["line"]]
        line = max(set(lines), key=lines.count) if lines else 0
        chapters.append({
            "title": label(block),
            # Time of the chapter's first frame; the site uses it as a timeline mark.
            "at": round(block[0]["frame"] / fps, 3),
            "count": block[-1]["parts"] - block[0]["parts"] + 1,
            "partsTo": block[-1]["parts"],
            "trianglesTo": block[-1]["triangles"],
            "sourceLine": line,
            "steps": [block[0]["step"], block[-1]["step"]],
        })
    # A chapter that adds nothing (the camera moving over a finished part) still
    # belongs in the timeline; count 0 is legal, the checker only wants a title.
    return chapters


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--film-json", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--mp4", required=True, type=Path)
    parser.add_argument("--script", required=True, type=Path,
                        help="the build script the code panel shows")
    parser.add_argument("--slug", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--subtitle", default="")
    parser.add_argument("--summary", default="")
    parser.add_argument("--entry", default="build", help="function the script runs")
    parser.add_argument("--category", default="procedural")
    parser.add_argument("--per-chapter", type=int, default=200,
                        help="max shots per chapter (controls timeline granularity)")
    parser.add_argument("--status", default="experiment")
    parser.add_argument("--visible", action="store_true", help="hidden=false in catalog-entry")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.slug):
        parser.error("slug must be lowercase letters, digits and hyphens")
    payload, shots, rows = load(args.film_json, args.timeline)
    if not rows:
        parser.error("timeline has no shots that match the event log")
    fps = shots.get("fps") or 30
    chapters = build_chapters(rows, fps, max(1, args.per_chapter))

    folder = ROOT / "courses" / args.slug
    course_file = folder / ("%s.json" % args.slug)
    if course_file.exists() and not args.force:
        parser.error("course already exists: %s (pass --force to rewrite)" % course_file)

    script_target = folder / ("%s_build.py" % args.slug)
    lesson = {
        "kind": "procedural",
        "title": args.title,
        "subtitle": args.subtitle,
        "summary": args.summary,
        "closing": args.title,
        "source": {
            "script": str(script_target.relative_to(ROOT)),
            "entry": args.entry,
            "parts": payload.get("parts", 0),
            "triangles": payload.get("triangles", 0),
            "steps": len(payload.get("events", [])),
            "buildSeconds": payload.get("buildSeconds", 0),
            "observationMs": round(sum(event.get("observationMs", 0)
                                       for event in payload.get("events", [])), 1),
        },
        "film": {
            "file": "lesson.mp4",
            "seconds": shots.get("seconds", 0),
            "frames": shots.get("frames", 0),
            "fps": fps,
            "shots": len(rows),
        },
        "chapters": chapters,
    }

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "catalog-entry.json").write_text(json.dumps({
        "category": args.category,
        "status": args.status,
        "hidden": not args.visible,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    shutil.copyfile(args.script, script_target)
    course_file.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    film_dir = ROOT / "build" / args.slug / "output" / args.slug
    film_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.mp4, film_dir / "lesson.mp4")

    print(json.dumps({
        "course": str(course_file.relative_to(ROOT)),
        "chapters": len(chapters),
        "film": str((film_dir / "lesson.mp4").relative_to(ROOT)),
        "seconds": lesson["film"]["seconds"],
        "steps": lesson["source"]["steps"],
        "parts": lesson["source"]["parts"],
        "triangles": lesson["source"]["triangles"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())