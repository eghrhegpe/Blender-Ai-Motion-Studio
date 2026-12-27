"""Read-only reuse check: does the current tree still match an existing build receipt?

The build receipt (build-inputs.json, written by `studio.py build`) already records the identity of
every input: course_sha256, per-file hashes of engine/, and pipeline_sha256 (studio.py). `studio.py
pack` refuses a stale receipt. This script answers the same question *without building* — run it
after a rebase or merge to see whether the current tree differs from a build or release that
already exists, so "the source changed" does not automatically mean "rebuild everything".

Rules mirror studio.py:digest / studio.py:engine_hashes:
    course_sha256   = sha256(courses/<id>/<id>.json)
    engine          = {relative posix path: sha256} for every file under engine/,
                      skipping __pycache__ and *.pyc
    pipeline_sha256 = sha256(studio.py)

Candidates checked per course:
    build   build/<id>/output/<id>/build-inputs.json      latest local build
    release releases/<id>-V*/build-inputs.json            every local packed release
    index   releases.index.json entries for that course   releases already on GitHub Releases

Usage:
    python scripts/release_check.py                  # every course
    python scripts/release_check.py goblet chair     # selected courses
    python scripts/release_check.py --json goblet    # machine-readable report
    python scripts/release_check.py --strict         # exit 1 if any course has nothing reusable
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import presentation_identity
import course_catalog  # noqa: E402
import releases_index  # noqa: E402

RECEIPT = "build-inputs.json"
KINDS = {"build": "本地构建 build/", "release": "本机发布 releases/", "index": "线上清单 releases.index.json"}


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def engine_hashes(folder):
    """Mirror of studio.py:engine_hashes without extra exclusions (skip __pycache__ and *.pyc)."""
    result = {}
    folder = Path(folder)
    if not folder.is_dir():
        return result
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if "__pycache__" not in path.parts and path.suffix != ".pyc" and path.is_file():
            result[name] = digest(path)
    return result


def course_ids(root):
    courses = Path(root) / "courses"
    if not courses.is_dir():
        return []
    return sorted(path.stem for path in course_catalog.source_paths(courses))


def current_inputs(root, course):
    root = Path(root)
    source = root / "courses" / course / f"{course}.json"
    studio = root / "studio.py"
    result = {
        "course_sha256": digest(source) if source.is_file() else None,
        "engine": engine_hashes(root / "engine"),
        "pipeline_sha256": digest(studio) if studio.is_file() else None,
    }
    mode=presentation_identity.selected_inputs(root,course)
    if mode is not None:result["presentation"]=mode
    return result


def compare(inputs, identity):
    """Compare current inputs with a receipt-like identity -> {matches, changed{...}}."""
    if not isinstance(identity, dict):
        return {"matches": False, "changed": {"course": True, "pipeline": True,
                "engine_added": [], "engine_removed": [], "engine_modified": [], "receipt": True}}
    engine = identity.get("engine") if isinstance(identity.get("engine"), dict) else {}
    course_ok = bool(inputs["course_sha256"]) and identity.get("course_sha256") == inputs["course_sha256"]
    pipeline_ok = bool(inputs["pipeline_sha256"]) and identity.get("pipeline_sha256") == inputs["pipeline_sha256"]
    added = sorted(set(inputs["engine"]) - set(engine))
    removed = sorted(set(engine) - set(inputs["engine"]))
    modified = sorted(name for name in set(engine) & set(inputs["engine"])
                      if engine[name] != inputs["engine"][name])
    engine_ok = bool(engine) and not (added or removed or modified)
    presentation_ok=inputs.get("presentation")==identity.get("presentation")
    return {
        "matches": bool(course_ok and pipeline_ok and engine_ok and presentation_ok),
        "changed": {"course": not course_ok, "pipeline": not pipeline_ok,
                    "engine_added": added, "engine_removed": removed, "engine_modified": modified,
                    **({"presentation": not presentation_ok} if "presentation" in inputs or "presentation" in identity else {})},
    }


def read_receipt(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != 1:
        return None
    return data


def collect(root, course, releases_dir=None, index_path=None):
    root = Path(root).resolve()
    inputs = current_inputs(root, course)
    candidates = []

    build_receipt = root / "build" / course / "output" / course / RECEIPT
    if build_receipt.is_file():
        receipt = read_receipt(build_receipt)
        if receipt is None:
            candidates.append({"kind": "build", "name": course, "matches": False, "error": "unreadable receipt"})
        else:
            diff = compare(inputs, receipt)
            candidates.append({"kind": "build", "name": course, "matches": diff["matches"], "changed": diff["changed"]})

    releases_dir = Path(releases_dir) if releases_dir else root / "releases"
    folder_pattern = re.compile(rf"^{re.escape(course)}-(?P<version>V[0-9]+(?:\.[0-9]+)*)$")
    if releases_dir.is_dir():
        found = []
        for folder in releases_dir.iterdir():
            match = folder_pattern.fullmatch(folder.name)
            if not match or folder.is_symlink() or not folder.is_dir():
                continue
            receipt = read_receipt(folder / RECEIPT)
            if receipt is None:
                continue
            found.append((releases_index.version_key(match.group("version")), folder.name, receipt))
        for _, name, receipt in sorted(found, reverse=True):
            diff = compare(inputs, receipt)
            candidates.append({"kind": "release", "name": name, "matches": diff["matches"], "changed": diff["changed"]})

    index_file = Path(index_path) if index_path else root / releases_index.INDEX
    if index_file.is_file():
        index = releases_index.load_index(index_file)
        online = [item for item in index["releases"] if item["course"] == course]
        online.sort(key=lambda item: releases_index.version_key(item["version"]), reverse=True)
        for item in online:
            diff = compare(inputs, item["inputs"])
            candidates.append({"kind": "index", "name": f"{course}-{item['version']}", "matches": diff["matches"],
                               "changed": diff["changed"]})

    reusable = None
    for kind in ("index", "release"):
        for candidate in candidates:
            if candidate["kind"] == kind and candidate["matches"]:
                reusable = candidate["name"]
                break
        if reusable:
            break
    return {"course": course, "inputs": inputs, "candidates": candidates, "reusable": reusable}


def describe(candidate):
    if candidate.get("error"):
        return f"无法判断（{candidate['error']}）"
    if candidate["matches"]:
        return "一致（无需重建，可直接复用）"
    change = candidate["changed"]
    reasons = []
    if change["course"]:
        reasons.append("课程源变了")
    if change["pipeline"]:
        reasons.append("studio.py 变了")
    files = ([f"+{name}" for name in change["engine_added"]]
             + [f"-{name}" for name in change["engine_removed"]]
             + [f"~{name}" for name in change["engine_modified"]])
    if files:
        reasons.append("engine: " + ", ".join(files))
    return "不一致（" + "；".join(reasons or ["回执缺少输入字段"]) + "）"


def render_text(report):
    lines = [f"{report['course']}"]
    if not report["candidates"]:
        lines.append("  没有可复用的回执 → 当前源码尚未构建过（需要构建）")
    for candidate in report["candidates"]:
        lines.append(f"  [{KINDS[candidate['kind']]}] {candidate['name']}: {describe(candidate)}")
    if report["reusable"]:
        lines.append(f"  结论：可复用 {report['reusable']}，无需重建")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare current course inputs with existing build receipts (read-only)")
    parser.add_argument("courses", nargs="*", help="course ids (default: every courses/<id>/<id>.json)")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--releases", type=Path, help="local releases directory (default: <root>/releases)")
    parser.add_argument("--index", type=Path, help="releases index (default: <root>/releases.index.json)")
    parser.add_argument("--json", action="store_true", help="print one JSON document")
    parser.add_argument("--strict", action="store_true", help="exit 1 when any course has nothing reusable")
    args = parser.parse_args(argv)
    try:
        known = course_ids(args.root)
        chosen = args.courses or known
        unknown = [course for course in chosen if course not in known]
        if unknown:
            print(f"release_check: unknown course(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        reports = [collect(args.root, course, args.releases, args.index) for course in chosen]
    except ValueError as error:
        print(f"release_check: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"schema": 1, "reports": reports}, ensure_ascii=False, indent=2))
    else:
        print("\n".join(render_text(report) for report in reports))
    if args.strict and any(report["reusable"] is None for report in reports):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
