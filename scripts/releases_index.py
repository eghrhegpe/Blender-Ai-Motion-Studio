"""Maintain releases.index.json: the committed manifest of releases hosted on GitHub Releases.

The manifest is derived data, written only after a release's assets have been uploaded:
`course-release.yml` builds + packs on a self-hosted runner, publishes a GitHub Release, then calls
`releases_index.py add` to register the downloadable asset URLs. `site_build.py` reads the same
manifest so GitHub Pages can link online downloads even though `releases/` stays out of Git, and
`release_check.py` compares each entry's recorded inputs with the current tree to decide whether a
rebuild is needed at all.

Schema (schema = 1):

    {
      "schema": 1,
      "releases": [
        {
          "course": "goblet",
          "version": "V1",
          "tag": "course-goblet-V1",
          "release_url": "https://github.com/<owner>/<repo>/releases/tag/course-goblet-V1",
          "receipt": true,
          "inputs": {"course_sha256": "...", "engine": {"page.py": "..."}, "pipeline_sha256": "..."},
          "files": {"index.html": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V1/index.html", ...}
        }
      ]
    }

Commands:

    python scripts/releases_index.py add --course goblet --version V1 --repo OWNER/REPO \
        --folder releases/goblet-V1 [--index releases.index.json] [--replace]
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INDEX = "releases.index.json"
COURSE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
VERSION = re.compile(r"^V[0-9]+(?:\.[0-9]+)*$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def tag_name(course, version):
    return f"course-{course}-{version}"


def version_key(version):
    """V1 < V2 < V10 < V2.1 — numeric tuple, the same ordering as course_library.release_folders."""
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError(f"invalid release version: {version!r}")
    return tuple(int(part) for part in version[1:].split("."))


def empty_index():
    return {"schema": 1, "releases": []}


def _validate_inputs(inputs, origin):
    if not isinstance(inputs, dict):
        raise ValueError(f"{origin}: inputs must be an object")
    if not isinstance(inputs.get("course_sha256"), str) or not HEX64.fullmatch(inputs["course_sha256"]):
        raise ValueError(f"{origin}: inputs.course_sha256 must be a sha256 hex digest")
    if not isinstance(inputs.get("pipeline_sha256"), str) or not HEX64.fullmatch(inputs["pipeline_sha256"]):
        raise ValueError(f"{origin}: inputs.pipeline_sha256 must be a sha256 hex digest")
    engine = inputs.get("engine")
    if not isinstance(engine, dict) or not engine:
        raise ValueError(f"{origin}: inputs.engine must be a non-empty object")
    for name, value in engine.items():
        if not isinstance(name, str) or not name or not isinstance(value, str) or not HEX64.fullmatch(value):
            raise ValueError(f"{origin}: inputs.engine[{name!r}] must be a sha256 hex digest")


def validate_index(data, origin=INDEX):
    """Strict schema check; raises ValueError with a readable message."""
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError(f"{origin}: schema must be 1")
    rows = data.get("releases")
    if not isinstance(rows, list):
        raise ValueError(f"{origin}: releases must be a list")
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError(f"{origin}: every release must be an object")
        course, version, tag = item.get("course"), item.get("version"), item.get("tag")
        if not isinstance(course, str) or not COURSE.fullmatch(course):
            raise ValueError(f"{origin}: invalid course id {course!r}")
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError(f"{origin}: invalid version {version!r}")
        expected_tag = tag_name(course, version)
        if tag != expected_tag:
            raise ValueError(f"{origin}: tag must be {expected_tag!r}, got {tag!r}")
        if (course, version) in seen:
            raise ValueError(f"{origin}: duplicate release {tag}")
        seen.add((course, version))
        release_url = item.get("release_url")
        if not isinstance(release_url, str) or not release_url.startswith("https://github.com/") \
                or not release_url.endswith(f"/releases/tag/{tag}"):
            raise ValueError(f"{origin}: release_url must point at GitHub Releases tag {tag}")
        if not isinstance(item.get("receipt"), bool):
            raise ValueError(f"{origin}: receipt must be true/false")
        _validate_inputs(item.get("inputs"), origin)
        files = item.get("files")
        if not isinstance(files, dict) or not files:
            raise ValueError(f"{origin}: files must be a non-empty object")
        prefix = release_url[:-len(f"/releases/tag/{tag}")] + f"/releases/download/{tag}/"
        for name, url in files.items():
            if not isinstance(name, str) or not name or "/" in name or name in (".", ".."):
                raise ValueError(f"{origin}: invalid asset name {name!r}")
            if not isinstance(url, str) or not url.startswith(prefix) or url[len(prefix):] != name:
                raise ValueError(f"{origin}: asset {name!r} must link to {prefix}{name}")
    return data


def load_index(path):
    """Read + validate; a missing file is an empty index, a broken file raises ValueError."""
    path = Path(path)
    if not path.is_file():
        return empty_index()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"{path}: unreadable releases index ({error})") from error
    return validate_index(data, path.name)


def dump_index(index):
    validate_index(index)
    return json.dumps(index, ensure_ascii=False, indent=2) + "\n"


def write_index(path, index):
    path = Path(path)
    text = dump_index(index)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(text)
        os.replace(handle.name, path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
    return path


def entry_from_folder(folder, course, version, repo):
    """Build one manifest entry from a packed release folder (must contain a valid build-inputs.json)."""
    folder = Path(folder)
    if not isinstance(course, str) or not COURSE.fullmatch(course):
        raise ValueError(f"invalid course id: {course!r}")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError(f"invalid version: {version!r}")
    if not isinstance(repo, str) or not REPO.fullmatch(repo):
        raise ValueError(f"invalid repo (expected OWNER/NAME): {repo!r}")
    expected_folder = f"{course}-{version}"
    if folder.name != expected_folder:
        raise ValueError(f"release folder must be named {expected_folder}, got {folder.name!r}")
    receipt_path = folder / "build-inputs.json"
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"{folder.name}: missing or unreadable build-inputs.json ({error})") from error
    if not isinstance(receipt, dict) or receipt.get("schema") != 1:
        raise ValueError(f"{folder.name}: build-inputs.json schema must be 1")
    inputs = {"course_sha256": receipt.get("course_sha256"), "engine": receipt.get("engine"),
              "pipeline_sha256": receipt.get("pipeline_sha256")}
    _validate_inputs(inputs, f"{folder.name}/build-inputs.json")
    names = sorted(path.name for path in folder.iterdir() if path.is_file() and not path.is_symlink())
    package = f"{expected_folder}-offline.zip"
    missing = [name for name in ("index.html", "lesson.mp4", package) if name not in names]
    if missing:
        raise ValueError(f"{folder.name}: release is incomplete, missing {', '.join(missing)}")
    tag = tag_name(course, version)
    base = f"https://github.com/{repo}/releases"
    return {
        "course": course,
        "version": version,
        "tag": tag,
        "release_url": f"{base}/tag/{tag}",
        "receipt": True,
        "inputs": inputs,
        "files": {name: f"{base}/download/{tag}/{name}" for name in names},
    }


def upsert(index, entry, replace=False):
    """Return a new index with entry added (or replacing the same course+version when replace=True)."""
    validate_index(index)
    candidate = {"schema": 1, "releases": [*index["releases"]]}
    keep = []
    for item in candidate["releases"]:
        if item["course"] == entry["course"] and item["version"] == entry["version"]:
            if not replace:
                raise ValueError(f"{entry['tag']} is already registered (use --replace to overwrite)")
            continue
        keep.append(item)
    keep.append(entry)
    candidate["releases"] = sorted(keep, key=lambda item: (item["course"], version_key(item["version"])))
    return validate_index(candidate)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Register packed releases in releases.index.json")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add one packed release folder")
    add.add_argument("--course", required=True)
    add.add_argument("--version", required=True, help="V1 or V1.2 (must match releases/<course>-<version>/)")
    add.add_argument("--repo", required=True, help="OWNER/NAME on GitHub")
    add.add_argument("--folder", type=Path, required=True, help="packed releases/<course>-<version> directory")
    add.add_argument("--index", type=Path, default=ROOT / INDEX)
    add.add_argument("--replace", action="store_true", help="overwrite an existing entry for the same version")
    args = parser.parse_args(argv)
    try:
        index = load_index(args.index)
        entry = entry_from_folder(args.folder, args.course, args.version, args.repo)
        updated = upsert(index, entry, replace=args.replace)
        write_index(args.index, updated)
    except (OSError, ValueError) as error:
        print(f"releases_index: {error}", file=sys.stderr)
        return 2
    print(f"{args.index}: {len(updated['releases'])} releases ({entry['tag']} registered)")
    return 0


if __name__ == "__main__":
    sys.exit(main())