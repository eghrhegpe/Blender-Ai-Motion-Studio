"""Validate preserved build events, sampled film timeline and their byte bindings.

This proves the sidecars agree with one another, not that a renderer produced
particular pixels or that the build script is independently executable.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

VERSION = 1
EVENT_FIELDS = ("name", "line", "parts", "triangles")
DIGITS = re.compile(r"^(.*?)(\d+)$")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, name, minimum=0):
    require(type(value) is int and value >= minimum, f"{name} must be integer >= {minimum}")
    return value


def number(value, name, minimum=0):
    require(type(value) in (int, float) and math.isfinite(value) and value >= minimum,
            f"{name} must be finite and >= {minimum}")
    return value


def finite_tree(value):
    if type(value) is float:
        require(math.isfinite(value), "non-finite JSON number")
    elif isinstance(value, dict):
        for item in value.values():
            finite_tree(item)
    elif isinstance(value, list):
        for item in value:
            finite_tree(item)
    return value


def read_json(path):
    return finite_tree(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def file_record(path, relative):
    path = Path(path)
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            size += len(block)
    require(size > 0, f"empty evidence file: {relative}")
    # Evidence is written on one OS and may be verified on another. Normalize
    # both native and backslash separators without relying on host Path rules.
    portable = str(relative).replace("\\", "/")
    return {"file": portable, "sha256": digest.hexdigest(), "bytes": size}


def in_repo(root, relative):
    require(isinstance(relative, str) and relative, "missing evidence file path")
    path = Path(relative)
    require(not path.is_absolute() and ".." not in path.parts, f"unsafe evidence path: {relative}")
    result = (root / path).resolve()
    require(result.is_relative_to(root), f"evidence path escapes repository: {relative}")
    return result


def validate_source(script, entry):
    require(isinstance(entry, str) and entry.strip(), "source.entry missing")
    tree = ast.parse(script)
    require(any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry
                for node in tree.body), f"source.entry not defined: {entry}")
    return len(script.splitlines())


def validate_records(payload, timeline, script, entry="build"):
    """Return exact parsed event and shot lists, rejecting corruption or drift."""
    require(isinstance(payload, dict) and isinstance(timeline, dict), "sidecars must be objects")
    finite_tree(payload)
    finite_tree(timeline)
    lines = validate_source(script, entry)
    events = payload.get("events")
    shots = timeline.get("shots")
    require(isinstance(events, list) and events, "events must be a nonempty list")
    require(isinstance(shots, list) and shots, "shots must be a nonempty list")
    for i, event in enumerate(events):
        require(isinstance(event, dict), f"event {i} must be an object")
        require(integer(event.get("index"), f"event {i} index") == i,
                f"event {i} index is missing, repeated or out of sequence")
        require(isinstance(event.get("name"), str) and event["name"].strip(), f"event {i} name missing")
        require(integer(event.get("line"), f"event {i} line", 1) <= lines,
                f"event {i} source line out of bounds")
        for field in ("parts", "triangles"):
            integer(event.get(field), f"event {i} {field}")
        number(event.get("observationMs", 0), f"event {i} observationMs")
    for field in ("parts", "triangles"):
        require(integer(payload.get(field), f"source.{field}") == events[-1][field],
                f"source.{field} differs from final event")
    number(payload.get("buildSeconds", 0), "buildSeconds")
    fps = integer(timeline.get("fps"), "film.fps", 1)
    frames = integer(timeline.get("frames"), "film.frames", 1)
    seconds = number(timeline.get("seconds"), "film.seconds")
    require(seconds > 0 and abs(seconds - frames / fps) <= 0.001,
            "film.seconds differs from frames/fps")
    last_frame, last_step = -1, -1
    for i, shot in enumerate(shots):
        require(isinstance(shot, dict), f"shot {i} must be an object")
        require(integer(shot.get("shot"), f"shot {i} id") == i,
                f"shot {i} id is missing, repeated or out of sequence")
        frame = integer(shot.get("frame"), f"shot {i} frame")
        step = integer(shot.get("step"), f"shot {i} step")
        require(last_frame < frame < frames, f"shot {i} frame is nonmonotonic or out of bounds")
        require(last_step <= step < len(events), f"shot {i} step is nonmonotonic or out of bounds")
        for field in EVENT_FIELDS:
            value = shot.get(field)
            # bool and integral floats must not pass Python's equality comparison.
            require(type(value) is type(events[step][field]) and value == events[step][field],
                    f"shot {i} {field} differs from event {step}")
        last_frame, last_step = frame, step
    return events, shots


def group(name):
    # The existing L0 builder names repeated objects "wheels · 1/4".
    # Keep that actual event label but group the chapter by its recorded prefix.
    l0 = re.fullmatch(r"(.+?) · [0-9]+/[0-9]+", name)
    if l0:
        return l0.group(1)
    match = DIGITS.match(name)
    return (match.group(1) or name) if match else name


def chapter_record(events, shots, start, end, fps):
    first, final = events[start], events[end]
    prior_parts = events[start - 1]["parts"] if start else 0
    first_frame = shots[0]["frame"] if shots else None
    return {
        "title": group(first["name"]) if start == end else f"{group(first['name'])} {start + 1}–{end + 1}",
        "at": first_frame / fps if first_frame is not None else None,
        "firstFrame": first_frame,
        "count": end - start + 1,
        "partsDelta": final["parts"] - prior_parts,
        "partsTo": final["parts"],
        "trianglesTo": final["triangles"],
        "sourceLine": shots[0]["line"] if shots else first["line"],
        "steps": [start, end],
        "shots": len(shots),
    }


def build_chapters(events, shots, fps, per_chapter):
    """Partition all executed events, independently of sampled video frames.

    Name-group boundaries and shot budget split chapters. An unsampled chapter
    has no video time, not an invented nearest frame. This is O(events+shots).
    """
    integer(per_chapter, "per_chapter", 1)
    by_step = {}
    for shot in shots:
        by_step.setdefault(shot["step"], []).append(shot)
    chapters, start, captured = [], 0, []
    for i, event in enumerate(events):
        here = by_step.get(i, [])
        split = i > start and (group(event["name"]) != group(events[start]["name"])
                               or (here and len(captured) >= per_chapter))
        if split:
            chapters.append(chapter_record(events, captured, start, i - 1, fps))
            start, captured = i, []
        captured.extend(here)
    chapters.append(chapter_record(events, captured, start, len(events) - 1, fps))
    return chapters


def validate_course(data, payload, timeline, events, shots):
    source, film = data.get("source"), data.get("film")
    require(isinstance(source, dict) and isinstance(film, dict), "missing source or film metadata")
    expected_source = {
        "parts": payload["parts"], "triangles": payload["triangles"], "steps": len(events),
        "buildSeconds": payload.get("buildSeconds", 0),
        "observationMs": round(sum(e.get("observationMs", 0) for e in events), 1),
    }
    for key, expected in expected_source.items():
        actual = source.get(key)
        if key in ("parts", "triangles", "steps"):
            integer(actual, f"source.{key}")
        else:
            number(actual, f"source.{key}")
        require(actual == expected, f"source.{key} differs from bound events")
    for key, expected in {"frames": timeline["frames"], "fps": timeline["fps"],
                          "seconds": timeline["seconds"], "shots": len(shots)}.items():
        actual = film.get(key)
        number(actual, f"film.{key}") if key == "seconds" else integer(actual, f"film.{key}")
        require(actual == expected, f"film.{key} differs from bound timeline")
    chapters = data.get("chapters")
    require(isinstance(chapters, list) and chapters, "chapters missing")
    next_step, shot_index = 0, 0
    for i, chapter in enumerate(chapters):
        require(isinstance(chapter, dict) and isinstance(chapter.get("title"), str)
                and chapter["title"].strip(), f"chapter {i + 1} title missing")
        steps = chapter.get("steps")
        require(isinstance(steps, list) and len(steps) == 2
                and all(type(x) is int for x in steps), f"chapter {i + 1} invalid steps")
        start, end = steps
        require(start == next_step and start <= end < len(events),
                f"chapter {i + 1} has a gap, overlap or invalid event range")
        first_shot = shot_index
        while shot_index < len(shots) and shots[shot_index]["step"] <= end:
            shot_index += 1
        covered = shots[first_shot:shot_index]
        expected = chapter_record(events, covered, start, end, timeline["fps"])
        for key in ("count", "partsDelta", "partsTo", "trianglesTo", "sourceLine", "firstFrame", "shots", "at"):
            actual, wanted = chapter.get(key), expected[key]
            # old metadata can round times, new evidence records exact fractions.
            require(key in chapter and type(actual) is type(wanted) and actual == wanted,
                    f"chapter {i + 1} {key} differs from bound records")
        next_step = end + 1
    require(next_step == len(events) and shot_index == len(shots), "chapters do not cover all events and shots")


def verify_media_metrics(path, timeline):
    """Use FFprobe when installed; absence is explicitly not verification.

    MP4 stream frame count/rate/duration are container measurements, not a
    frame-by-frame pixel comparison. If count is unavailable, read frame count.
    """
    executable = shutil.which("ffprobe")
    if executable is None:
        return False
    command = [executable, "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=avg_frame_rate,nb_frames,nb_read_frames,duration",
               "-of", "json"]
    def probe(extra=()):
        try:
            result = subprocess.run(command + list(extra) + [str(Path(path).resolve())],
                                    capture_output=True, text=True, check=True, timeout=120)
            streams = json.loads(result.stdout).get("streams")
            require(isinstance(streams, list) and len(streams) == 1, "MP4 has no video stream")
            return streams[0]
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise ValueError("MP4 ffprobe failed") from exc
    stream = probe()
    if stream.get("nb_frames", "N/A") == "N/A":
        stream = probe(("-count_frames",))
    try:
        count = stream.get("nb_frames")
        frames = int(stream.get("nb_read_frames") if count in (None, "N/A") else count)
        fps = Fraction(stream["avg_frame_rate"])
        seconds = float(stream["duration"])
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("MP4 video metrics unavailable") from exc
    require(frames == timeline["frames"], "MP4 frame count differs from timeline")
    require(fps == timeline["fps"], "MP4 frame rate differs from timeline")
    require(math.isfinite(seconds) and abs(seconds - timeline["seconds"]) <= 0.001,
            "MP4 video stream duration differs from timeline")
    return True


def load_bound(course_file, media_path=None, require_media=False, *, source_only=False):
    """Load immutable evidence and validate all bindings; optionally require MP4.

    Course layout is repo/courses/<slug>/<slug>.json. The media path may be a
    separately supplied Release file; its bytes must match the bound digest.
    Explicit source_only validates the movie declaration but never accesses its
    bytes: this is only for source-side metadata, not a media/player acceptance.
    """
    require(type(source_only) is bool and (not source_only or (media_path is None and not require_media)),
            "source_only is incompatible with media verification")
    course_file = Path(course_file).resolve()
    root = course_file.parents[2]
    data = read_json(course_file)
    require(isinstance(data, dict) and data.get("kind") == "procedural", "not a procedural course")
    evidence = data.get("evidence")
    require(isinstance(evidence, dict) and type(evidence.get("version")) is int
            and evidence["version"] == VERSION, "missing or unsupported procedural evidence")
    slug = course_file.parent.name
    folder = course_file.parent.relative_to(root)
    expected = {"script": (folder / f"{slug}_build.py").as_posix(),
                "events": (folder / "events.json").as_posix(),
                "timeline": (folder / "timeline.json").as_posix(),
                "film": f"build/{slug}/output/{slug}/lesson.mp4"}
    records = {}
    for role, filename in expected.items():
        record = evidence.get(role)
        require(isinstance(record, dict) and record.get("file") == filename,
                f"invalid {role} evidence file path")
        require(isinstance(record.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", record["sha256"]),
                f"invalid {role} SHA-256")
        integer(record.get("bytes"), f"{role} bytes", 1)
        path = in_repo(root, filename)
        if role == "film" and source_only:
            records[role] = None
            continue
        if role == "film" and media_path is not None:
            path = Path(media_path)
        if role == "film" and not path.exists() and not require_media and media_path is None:
            records[role] = None
            continue
        require(file_record(path, filename) == record, f"{role} evidence bytes or SHA-256 mismatch")
        records[role] = path
    require(isinstance(data.get("source"), dict) and data["source"].get("script") == expected["script"],
            "source.script differs from bound script")
    require(isinstance(data.get("film"), dict) and data["film"].get("file") == "lesson.mp4",
            "film.file differs from bound film")
    script = records["script"].read_text(encoding="utf-8-sig")
    payload, timeline = read_json(records["events"]), read_json(records["timeline"])
    events, shots = validate_records(payload, timeline, script, data["source"].get("entry"))
    validate_course(data, payload, timeline, events, shots)
    metrics_verified = verify_media_metrics(records["film"], timeline) if records["film"] is not None else False
    return {"course": data, "events": events, "timeline": timeline, "script": script,
            "media_verified": records["film"] is not None, "media_path": records["film"],
            "media_metrics_verified": metrics_verified}
