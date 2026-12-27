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
courses/<slug>/catalog-entry.json, events.json, timeline.json and
build/<slug>/output/<slug>/lesson.mp4. Event/timeline files are kept exactly as
recorded; input records and output bindings must agree before import succeeds.
Existing course files are never overwritten unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from procedural_contract import (  # noqa: E402
    VERSION, build_chapters, file_record, load_bound, read_json,
    validate_records,
)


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
    # Validate before writing (including --force); keep the original sidecar
    # bytes, rather than a reconstructed subset of the sampled events.
    folder = ROOT / "courses" / args.slug
    course_file = folder / ("%s.json" % args.slug)
    script_target = folder / ("%s_build.py" % args.slug)
    event_target, timeline_target = folder / "events.json", folder / "timeline.json"
    catalog_target = folder / "catalog-entry.json"
    film_target = ROOT / "build" / args.slug / "output" / args.slug / "lesson.mp4"
    targets = (course_file, script_target, event_target, timeline_target, catalog_target, film_target)
    if not args.force and any(path.exists() for path in targets):
        parser.error("course or evidence already exists (pass --force to rewrite)")
    try:
        payload, timeline = read_json(args.film_json), read_json(args.timeline)
        script = args.script.read_text(encoding="utf-8-sig")
        events, shots = validate_records(payload, timeline, script, args.entry)
        chapters = build_chapters(events, shots, timeline["fps"], args.per_chapter)
        source_files = {
            "script": (args.script, script_target),
            "events": (args.film_json, event_target),
            "timeline": (args.timeline, timeline_target),
            "film": (args.mp4, film_target),
        }
        evidence = {"version": VERSION}
        for role, (source, target) in source_files.items():
            evidence[role] = file_record(source, target.relative_to(ROOT).as_posix())
        lesson = {
            "kind": "procedural",
            "title": args.title,
            "subtitle": args.subtitle,
            "summary": args.summary,
            "closing": args.title,
            "source": {
                "script": script_target.relative_to(ROOT).as_posix(),
                "entry": args.entry,
                "parts": payload["parts"],
                "triangles": payload["triangles"],
                "steps": len(events),
                "buildSeconds": payload.get("buildSeconds", 0),
                "observationMs": round(sum(event.get("observationMs", 0) for event in events), 1),
            },
            "film": {
                "file": "lesson.mp4",
                "seconds": timeline["seconds"],
                "frames": timeline["frames"],
                "fps": timeline["fps"],
                "shots": len(shots),
            },
            "evidence": evidence,
            "chapters": chapters,
        }
        # Stage and verify all bytes first. Existing courses are untouched if
        # validation or capture-file copying fails. No Blender invocation.
        with tempfile.TemporaryDirectory(prefix=".procedural-import-", dir=ROOT) as stage_dir:
            stage = Path(stage_dir)
            for source, target in source_files.values():
                staged = stage / target.relative_to(ROOT)
                staged.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, staged)
            staged_course = stage / course_file.relative_to(ROOT)
            staged_course.write_text(json.dumps(lesson, ensure_ascii=False, indent=2, allow_nan=False)
                                     + "\n", encoding="utf8")
            (stage / catalog_target.relative_to(ROOT)).write_text(json.dumps({
                "category": args.category,
                "status": args.status,
                "hidden": not args.visible,
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
            load_bound(staged_course, require_media=True)
            for target in targets:
                target.parent.mkdir(parents=True, exist_ok=True)
            # Publish course metadata last; consumers verify all bound files.
            for target in (*targets[1:], course_file):
                (stage / target.relative_to(ROOT)).replace(target)
    except (OSError, ValueError, SyntaxError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        "course": str(course_file.relative_to(ROOT)),
        "chapters": len(chapters),
        "film": str(film_target.relative_to(ROOT)),
        "seconds": lesson["film"]["seconds"],
        "steps": lesson["source"]["steps"],
        "parts": lesson["source"]["parts"],
        "triangles": lesson["source"]["triangles"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
