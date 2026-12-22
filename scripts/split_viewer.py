#!/usr/bin/env python3
"""Build a split online viewer from the latest player shell and a published course artifact.

No Blender, renderer, or video encoder is invoked. The published lesson.mp4 / cover.jpg are
copied byte-for-byte and checked by SHA-256. Course data is versioned as lesson.data.js and
paired with the latest compatible player bundle under _viewer/<fingerprint>/.
"""
import argparse
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def version_key(value):
    parts = []
    for token in str(value).lstrip("V").split("."):
        parts.append(int(token) if token.isdigit() else 0)
    return tuple(parts)


def release_entry(course, version, root=ROOT):
    path = Path(root) / "releases.index.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf8"))
    candidates = [item for item in data["releases"] if item["course"] == course]
    if version:
        candidates = [item for item in candidates if item["version"] == version]
    if not candidates:
        return None
    return max(candidates, key=lambda item: version_key(item["version"]))


def selected_course_sha(course, version, root=ROOT, entry=None):
    """Source identity belonging to the selected bytes, never just their version label."""
    if entry is None:
        entry = release_entry(course, version, root=root)
    if not entry:
        return None
    expected = (entry.get("inputs") or {}).get("course_sha256")
    if expected:
        return expected
    if not entry.get("source"):
        return None
    # A historical online-only entry may lack source provenance. Borrow a Release
    # receipt only when BOTH selected viewer files match that release exactly.
    archived = release_entry(course, version, root=root)
    if archived:
        def asset(row, role):
            return (row.get("assets") or {}).get((row.get("viewer") or {}).get(role))
        if all(asset(entry, role) and asset(entry, role) == asset(archived, role)
               for role in ("html", "video")):
            return (archived.get("inputs") or {}).get("course_sha256")
    return None


def resolve_course_source(course, version, explicit, root=ROOT, entry=None):
    root = Path(root).resolve()
    if explicit:
        path = Path(explicit)
        return path.read_bytes(), f"file:{path}"
    expected = selected_course_sha(course, version, root=root, entry=entry)
    if not expected:
        raise ValueError(f"selected viewer {course} {version or '(latest)'} has no proven course_sha256")
    relative = f"courses/{course}/{course}.json"
    current = root / relative
    if current.is_file():
        blob = current.read_bytes()
        if sha256_bytes(blob) == expected:
            return blob, f"file:{relative}"
    try:
        revisions = subprocess.check_output(
            ["git", "log", "--all", "--format=%H", "--", relative],
            cwd=root, text=True, stderr=subprocess.DEVNULL,
        ).split()
    except (OSError, subprocess.CalledProcessError):
        revisions = []
    for revision in revisions:
        try:
            blob = subprocess.check_output(["git", "show", f"{revision}:{relative}"], cwd=root,
                                           stderr=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError):
            continue
        if sha256_bytes(blob) == expected:
            return blob, f"git:{revision[:12]}:{relative}"
    raise ValueError(
        f"historical course source matching {course} {version or '(latest)'} sha256 was not found; "
        "pass --course-json explicitly")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course", required=True, help="course id, e.g. goblet")
    parser.add_argument("--version", help="published release version, e.g. V3")
    parser.add_argument("--html", required=True, type=Path, help="published monolithic index.html")
    parser.add_argument("--media-dir", type=Path, help="directory with published lesson.mp4/cover.jpg")
    parser.add_argument("--course-json", type=Path, help="historical course JSON for control-table hints")
    parser.add_argument("--out", required=True, type=Path, help="output root (Pages practice layout)")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    timings = {}
    source_html = args.html.resolve()
    media_dir = (args.media_dir or source_html.parent).resolve()
    out = args.out.resolve()
    if not source_html.is_file():
        raise SystemExit(f"published HTML not found: {source_html}")
    for name in ("lesson.mp4", "cover.jpg"):
        if not (media_dir / name).is_file():
            raise SystemExit(f"published media missing: {media_dir / name}")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory must be empty or absent: {out}")

    source_bytes, source_ref = resolve_course_source(args.course, args.version, args.course_json)
    t = time.perf_counter()
    compiled = viewer_split.compile_course_steps(source_bytes, args.course)
    timings["compile_control_table_s"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    html_text = source_html.read_text(encoding="utf8")
    data = viewer_split.extract_legacy_data(html_text, compiled["steps"])
    if compiled.get("materials"):
        data["materials"] = compiled["materials"]
        viewer_split.validate_lesson_data(data)
    if compiled["chapters"] != data["chapters"]:
        raise ValueError("published chapter titles do not match the supplied course source")
    timings["extract_legacy_data_s"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    bundle = viewer_split.player_assets()
    css, js, fingerprint = bundle["css"], bundle["js"], bundle["fingerprint"]
    shared_dir = out / "_viewer" / fingerprint
    shared_dir.mkdir(parents=True, exist_ok=True)
    css_path = shared_dir / "viewer.css"
    js_path = shared_dir / "player.js"
    css_path.write_text(css, encoding="utf8")
    js_path.write_text(js, encoding="utf8")
    course_dir = out / args.course
    course_dir.mkdir(parents=True, exist_ok=True)
    data_path = course_dir / "lesson.data.js"
    data_path.write_text(viewer_shell.lesson_data_js(data), encoding="utf8")
    page_path = course_dir / "index.html"
    page_path.write_text(viewer_split.split_document(data, f"../_viewer/{fingerprint}"), encoding="utf8")

    media_hashes = {}
    for name in ("lesson.mp4", "cover.jpg"):
        src = media_dir / name
        dst = course_dir / name
        shutil.copyfile(src, dst)
        source_sha, output_sha = sha256_file(src), sha256_file(dst)
        if source_sha != output_sha:
            raise RuntimeError(f"{name} changed while copying")
        media_hashes[name] = {"sha256": output_sha, "size": dst.stat().st_size, "unchanged": True}
    timings["render_split_s"] = round(time.perf_counter() - t, 3)
    timings["total_s"] = round(time.perf_counter() - started, 3)

    manifest = {
        "schema": 1,
        "course": args.course,
        "version": args.version or (release_entry(args.course, None) or {}).get("version"),
        "source": {
            "html": str(source_html),
            "html_sha256": sha256_file(source_html),
            "course_source": source_ref,
            "course_sha256": sha256_bytes(source_bytes),
            "media_dir": str(media_dir),
        },
        "player": {
            "fingerprint": fingerprint,
            "css": {"path": f"_viewer/{fingerprint}/viewer.css", "sha256": sha256_file(css_path),
                    "size": css_path.stat().st_size},
            "js": {"path": f"_viewer/{fingerprint}/player.js", "sha256": sha256_file(js_path),
                   "size": js_path.stat().st_size},
        },
        "page": {"path": f"{args.course}/index.html", "sha256": sha256_file(page_path),
                 "size": page_path.stat().st_size},
        "data": {"path": f"{args.course}/lesson.data.js", "sha256": sha256_file(data_path),
                 "size": data_path.stat().st_size, "schema": data["schema"],
                 "chapters": len(data["chapters"]), "steps": len(data["steps"])},
        "media": media_hashes,
        "shared_reuse": {
            "shared_bytes": css_path.stat().st_size + js_path.stat().st_size,
            "inline_page_bytes": page_path.stat().st_size,
            "data_bytes": data_path.stat().st_size,
            "shared_fraction_of_page_plus_shared": round(
                (css_path.stat().st_size + js_path.stat().st_size) /
                (page_path.stat().st_size + css_path.stat().st_size + js_path.stat().st_size), 4),
        },
        "timings_s": timings,
        "external_tools": {"blender": 0, "ffmpeg": 0},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    print(f"[split-viewer] course={args.course} version={manifest['version']} source={source_ref}")
    print(f"[split-viewer] page={page_path.stat().st_size}B data={data_path.stat().st_size}B "
          f"shared={css_path.stat().st_size + js_path.stat().st_size}B fingerprint={fingerprint}")
    print(f"[split-viewer] media reused unchanged: lesson.mp4 sha256={media_hashes['lesson.mp4']['sha256']}")
    print("[split-viewer] external tools: blender=0 ffmpeg=0")
    print(f"[split-viewer] total {timings['total_s']}s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
