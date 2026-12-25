#!/usr/bin/env python3
"""Build an offline procedural-player directory from a verified source-bound course.

This is a thin presentation of real sampled film frames. It neither executes the
build script nor invents the unsampled geometry states. Existing DSL players are
not involved. For an older metadata-only course, obtain its original event log,
composer timeline and film, then re-import with import_build_film.py.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.procedural_contract import load_bound  # noqa: E402


def json_script(value):
    # JSON embedded in a raw-text script element must never terminate that element.
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def copy_bound(source: Path, destination: Path, binding):
    shutil.copyfile(source, destination)
    with destination.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != binding["sha256"] or destination.stat().st_size != binding["bytes"]:
        raise ValueError(f"artifact changed before/during player build: {source.name}")


def build_player(course_file, output, media_path=None, course_index_href=None, source_repo_href=None,
                 geometry_path=None):
    course_file = Path(course_file).resolve(strict=True)
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"player output already exists: {output}")
    bound = load_bound(course_file, media_path=media_path, require_media=True)
    course, script = bound["course"], bound["script"]
    event_data = bound["events"]
    events = event_data["events"] if isinstance(event_data, dict) else event_data
    timeline = bound["timeline"]
    media = bound["media_path"]
    cuts = ([{"id": "geometry", "label": "只看模型", "src": "lesson-geometry.mp4"}]
            if geometry_path is not None else [])
    cuts.append({"id": "full", "label": "完整版（含代码面板）", "src": "lesson.mp4"})
    # Only fields that the player consumes; complete original bytes are also bundled.
    data = {
        "title": course["title"],
        "sourceName": Path(course["evidence"]["script"]["file"]).name,
        "scriptSha256": course["evidence"]["script"]["sha256"],
        "source": script.splitlines(),
        "events": [{key: event[key] for key in ("index", "name", "line", "parts", "triangles")}
                   for event in events],
        "shots": [{key: shot[key] for key in ("shot", "frame", "step", "name", "line", "parts", "triangles")}
                  for shot in timeline["shots"]],
        "chapters": course["chapters"],
        "fps": course["film"]["fps"],
        "frames": course["film"]["frames"],
        "seconds": course["film"]["seconds"],
        "cuts": cuts,
    }
    template = Path(__file__).with_name("procedural_player_template.html").read_text(encoding="utf-8")
    replacements = {"__TITLE__": html.escape(str(course["title"]), quote=True),
                    "__VIDEO__": html.escape(cuts[0]["src"], quote=True),
                    "__PLAYER_DATA__": json_script(data),
                    "__COURSE_NAV__": ('<a href="' + html.escape(course_index_href, quote=True) + '" style="color:var(--accent)">← 返回全部课程</a>'
                                      if course_index_href else ""),
                    "__SOURCE_REPO__": ('<a href="' + html.escape(source_repo_href, quote=True) +
                                        '">完整源码目录（含依赖）</a>' if source_repo_href else "")}
    # Replace in a single scan; never reinterpret a marker inside title or source.
    page = re.sub(r"__TITLE__|__PLAYER_DATA__|__COURSE_NAV__|__SOURCE_REPO__|__VIDEO__",
                  lambda match: replacements[match.group()], template)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".procedural-player-", dir=output.parent) as stage:
        folder = Path(stage) / "bundle"
        folder.mkdir()
        root = course_file.parents[2]
        names = {"script": "source.py", "events": "events.json", "timeline": "timeline.json",
                 "film": "lesson.mp4"}
        # A panel-free cut of the same frames. It is a presentation asset, not bound
        # evidence: the bound film stays lesson.mp4 and keeps its recorded SHA-256.
        if geometry_path is not None:
            shutil.copyfile(Path(geometry_path), folder / "lesson-geometry.mp4")
        for role, name in names.items():
            original = media if role == "film" else root / course["evidence"][role]["file"]
            copy_bound(original, folder / name, course["evidence"][role])
        (folder / "index.html").write_text(page, encoding="utf-8")
        (folder / "course.json").write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
        if output.exists():
            raise FileExistsError(f"player output already exists: {output}")
        folder.rename(output)
    return {"output": str(output), "events": len(events), "shots": len(data["shots"]),
            "sampled_events": len({shot["step"] for shot in data["shots"]}),
            "source_sha256": data["scriptSha256"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--course", required=True, type=Path)
    parser.add_argument("--mp4", type=Path, help="verified release/local copy of the bound MP4")
    parser.add_argument("--out", required=True, type=Path, help="new directory, never overwritten")
    args = parser.parse_args(argv)
    report = build_player(args.course, args.out, media_path=args.mp4)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
