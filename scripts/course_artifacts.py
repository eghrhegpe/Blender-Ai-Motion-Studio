"""Pages-consumed course artifacts: declare viewer assets, stage them, verify every byte.

The site is built by CI and can carry course viewer assets directly in the Pages artifact. This
module reads the typed artifact slice of the single authoritative
`releases.index.json`. The old `artifacts.index.json` is read only during migration;
it cannot coexist with a live unified registry. Every public asset comes from
one pinned GitHub Release; Pages is a verified derived mirror.

Each artifact entry names its source and records SHA-256 + size for every viewer file. Staging
never trusts an existing cache key alone: cached files are re-hashed against the manifest, and a
missing / mismatched file is fetched from its declared source, verified again, then moved into
place atomically. Missing sources leave the course in the same explicit degraded states as
`play_mirror.py` (ready / video_missing / unavailable); they never block the rest of the site.

Commands (stdlib only):

    python scripts/course_artifacts.py verify --assets-dir release-assets
    python scripts/course_artifacts.py stage --assets-dir release-assets --root .
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import play_mirror  # noqa: E402
import releases_index  # noqa: E402
from course_sources import source_preview  # noqa: E402

INDEX = "artifacts.index.json"
SCHEMA = 1
# One publishing channel per course artifact: a pinned GitHub Release. A branch
# used to be accepted as a second source; two channels meant the same course
# could be "released" twice and drift, so it is refused outright now.
SOURCE_KINDS = ("github-release",)
DEFAULT_REPO = "eghrhegpe/Blender-Ai-Motion-Studio"
RETIRED_KIND = "git-branch"
SOURCE_VIEWER_KIND = "source-viewer-v1"
SOURCE_BASE_FILES = {"index.html", "source.json", "course.json", "checksums.json", "LICENSE.upstream"}
SOURCE_ADAPTER_FILES = {
    "opus-park": {"park.html", "audit.json"},
    "opus-atelier": {"lesson.html", "interior.html", "geometry.json", "stages.md"},
}


def source_viewer_roles(version):
    roles = {"html": "index.html"}
    if version != "V1":
        roles["preview"] = source_preview.NAME
    return roles


def source_package_names(course, version):
    return SOURCE_BASE_FILES | SOURCE_ADAPTER_FILES[course] | set(source_viewer_roles(version).values())


def _fail(origin, message):
    raise ValueError(f"{origin}: {message}")


def _validate_source(source, origin, index, course=None, version=None):
    if not isinstance(source, dict):
        _fail(origin, f"artifacts[{index}].source must be an object")
    kind = source.get("kind")
    if kind == RETIRED_KIND:
        _fail(origin, f"artifacts[{index}].source.kind={RETIRED_KIND!r} 已停用：课程产物只有 GitHub Release 一个来源；"
                      f"请把产物发布成 tag course-<course>-<version>，再把 source 改成 github-release 钉住该 tag")
    if kind not in SOURCE_KINDS:
        _fail(origin, f"artifacts[{index}].source.kind must be one of {', '.join(SOURCE_KINDS)}")
    if kind == "github-release":
        # A release source pins one tag. `latest` is refused on purpose: an old
        # course must keep the video it was recorded against.
        repo = source.get("repo")
        tag = source.get("tag")
        if not isinstance(repo, str) or not releases_index.REPO.fullmatch(repo):
            _fail(origin, f"artifacts[{index}].source.repo must be owner/name: {repo!r}")
        if not isinstance(tag, str) or not releases_index.RELEASE_TAG.fullmatch(tag):
            _fail(origin, f"artifacts[{index}].source.tag must pin a release tag: {tag!r}")
        expected = releases_index.tag_name(course, version)
        if tag != expected:
            # A tag that is not this course's own version can be moved or reused by
            # another course; the video would silently change under a frozen page.
            _fail(origin, f"artifacts[{index}].source.tag must be {expected!r}, got {tag!r}")


def validate_manifest(data, origin=INDEX):
    """Strict schema check; returns the validated manifest."""
    if not isinstance(data, dict):
        _fail(origin, "top level must be an object")
    if data.get("schema") != SCHEMA:
        _fail(origin, f"schema must be integer {SCHEMA}")
    items = data.get("artifacts")
    if not isinstance(items, list):
        _fail(origin, "artifacts must be a list")
    seen = set()
    for index, entry in enumerate(items):
        where = f"artifacts[{index}]"
        if not isinstance(entry, dict):
            _fail(origin, f"{where} must be an object")
        course = entry.get("course")
        version = entry.get("version")
        if not isinstance(course, str) or not releases_index.COURSE.fullmatch(course):
            _fail(origin, f"{where}.course is invalid: {course!r}")
        if not isinstance(version, str) or not releases_index.VERSION.fullmatch(version):
            _fail(origin, f"{where}.version is invalid: {version!r}")
        if (course, version) in seen:
            _fail(origin, f"duplicate artifact {course} {version}")
        seen.add((course, version))
        _validate_source(entry.get("source"), origin, index, course, version)
        if "course_sha256" in entry and (not isinstance(entry["course_sha256"], str)
                or not releases_index.HEX64.fullmatch(entry["course_sha256"])):
            _fail(origin, f"{where}.course_sha256 must be a sha256 hex digest")
        viewer = entry.get("viewer")
        if not isinstance(viewer, dict):
            _fail(origin, f"{where}.viewer must be an object")
        if not isinstance(viewer.get("html"), str) or not viewer["html"]:
            _fail(origin, f"{where}.viewer.html is required")
        kind = entry.get("kind")
        if kind not in (None, SOURCE_VIEWER_KIND):
            _fail(origin, f"{where}.kind is unsupported: {kind!r}")
        if kind == SOURCE_VIEWER_KIND:
            if viewer != source_viewer_roles(version):
                _fail(origin, f"{where}: source viewer requires its versioned HTML and preview roles, never film roles")
            if course not in SOURCE_ADAPTER_FILES:
                _fail(origin, f"{where}: no reviewed source adapter for {course!r}")
            if any(key in entry for key in ("course_sha256", "cover_provenance", "publication_kind")):
                _fail(origin, f"{where}: source viewers cannot declare film/course receipt metadata")
        elif "preview" in viewer:
            _fail(origin, f"{where}: source preview role is not a film role")
        elif not isinstance(viewer.get("video"), str) or not viewer["video"]:
            _fail(origin, f"{where}.viewer.video is required")
        if "poster" in viewer and (not isinstance(viewer["poster"], str) or not viewer["poster"]):
            _fail(origin, f"{where}.viewer.poster must be a file name when present")
        if "intro" in viewer:
            if not isinstance(viewer.get("intro"), str) or not viewer["intro"] or not isinstance(viewer.get("geometry"), str) or not viewer["geometry"]:
                _fail(origin, f"{where}.viewer.intro requires a named geometry track")
            if type(entry.get("intro_frames")) is not int or not 0 < entry["intro_frames"] <= 600:
                _fail(origin, f"{where}.intro_frames must be a positive frame count up to 600")
            if not isinstance(entry.get("intro_source_sha256"), str) or not releases_index.HEX64.fullmatch(entry["intro_source_sha256"]):
                _fail(origin, f"{where}.intro_source_sha256 must bind the source geometry track")
        elif "intro_frames" in entry or "intro_source_sha256" in entry:
            _fail(origin, f"{where} intro metadata without a viewer.intro")
        assets = entry.get("assets")
        if not isinstance(assets, dict) or not assets:
            _fail(origin, f"{where}.assets must be a non-empty object")
        names = set(viewer.values())
        attachments = entry.get("attachments", [])
        if (not isinstance(attachments, list) or any(not isinstance(n, str) for n in attachments)
                or len(set(attachments)) != len(attachments) or names & set(attachments)):
            _fail(origin, f"{where}.attachments must name distinct non-viewer release files")
        if set(assets) != names | set(attachments):
            _fail(origin, f"{where}.assets keys must match viewer and attachments")
        if kind == SOURCE_VIEWER_KIND and set(assets) != source_package_names(course, version):
            _fail(origin, f"{where}: source viewer asset inventory does not match reviewed adapter")
        if "intro" in viewer:
            source = assets.get(viewer["geometry"])
            if (viewer["intro"] == viewer["geometry"] or not isinstance(source, dict)
                    or source.get("sha256") != entry["intro_source_sha256"]):
                _fail(origin, f"{where}.intro must refer to a separate track and the registered geometry digest")
        if "cover_provenance" in entry:
            cover = entry["cover_provenance"]
            try:
                good = (isinstance(cover, dict) and cover["schema"]=="bams-film-frame-cover-v1"
                        and cover["course"]==course and cover["release"]==version
                        and type(cover["frame"]) is int and cover["frame"] >= 0
                        and ((cover.get("frame_role", "intro") == "intro"
                              and cover["frame"] < entry["intro_frames"]
                              and cover["sourceVideoSha256"] == assets[viewer["intro"]]["sha256"])
                             or (cover.get("frame_role") == "completion"
                                 and cover["sourceVideoSha256"] == assets[viewer["video"]]["sha256"]))
                        and (cover["width"],cover["height"])==(1200,675)
                        and cover["resize"] in ("Pillow LANCZOS, RGB, 16:9 full-frame",
                                                "Pillow LANCZOS, RGB, full-frame contain 16:9, pad RGB 14,20,24")
                        and releases_index.HEX64.fullmatch(cover["pixelSha256"])
                        and cover["coverSha256"]==assets[viewer["poster"]]["sha256"])
            except (KeyError,TypeError):
                good=False
            if not good:
                _fail(origin, f"{where}.cover_provenance must bind the title frame and exact registered media")
        for name, meta in assets.items():
            if not isinstance(name, str) or "/" in name or "\\" in name or name in (".", ".."):
                _fail(origin, f"{where}.assets has an unsafe file name: {name!r}")
            if not isinstance(meta, dict) or set(meta) != {"sha256", "size"}:
                _fail(origin, f"{where}.assets[{name!r}] must be {{sha256, size}}")
            if not isinstance(meta["sha256"], str) or not releases_index.HEX64.fullmatch(meta["sha256"]):
                _fail(origin, f"{where}.assets[{name!r}].sha256 must be 64 lowercase hex characters")
            if not isinstance(meta["size"], int) or isinstance(meta["size"], bool) or meta["size"] < 0:
                _fail(origin, f"{where}.assets[{name!r}].size must be a non-negative integer")
    return data


def load_manifest(path, origin=None):
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"{path}: cannot read: {error}") from error
    except (UnicodeError, ValueError) as error:
        raise ValueError(f"{path}: invalid JSON: {error}") from error
    if isinstance(data, dict) and "releases" in data and "artifacts" in data:
        # The nested artifact records are a view of the one canonical release index.
        # Validate the complete index first; no independent duplicate record.
        releases_index.validate_index(data, str(origin or path))
        data = {"schema": SCHEMA, "artifacts": data["artifacts"]}
    return validate_manifest(data, str(origin or path))


def load_public_manifest(root):
    root = Path(root)
    canonical = root / releases_index.INDEX
    legacy = root / INDEX
    data = releases_index.load_index(canonical)
    if "artifacts" in data:
        if legacy.is_file() and load_manifest(legacy)["artifacts"]:
            raise ValueError("dual live artifact indexes are forbidden")
        return load_manifest(canonical)
    # Historical repositories and the one-time migration window only.
    return load_manifest(legacy)


def _latest(entries):
    return sorted(entries, key=lambda item: releases_index.version_key(item["version"]))[-1]


def artifact_entries(manifest):
    """course id -> newest artifact entry, shaped like a normalized mirror entry."""
    if not manifest:
        return {}
    grouped = {}
    for entry in manifest["artifacts"]:
        grouped.setdefault(entry["course"], []).append(entry)
    result = {}
    for course, rows in grouped.items():
        entry = _latest(rows)
        source = entry["source"]
        release_url = (f'https://github.com/{source["repo"]}/releases/tag/{source["tag"]}'
                       if source["kind"] == "github-release" else "")
        download = (f'https://github.com/{source["repo"]}/releases/download/{source["tag"]}/'
                    if release_url else "")
        result[course] = {
            "course": entry["course"],
            "version": entry["version"],
            "tag": releases_index.tag_name(entry["course"], entry["version"]),
            "release_url": release_url,
            "files": {name: download + urllib.parse.quote(name) for name in entry["assets"]} if download else {},
            "assets": entry["assets"],
            "viewer": entry["viewer"],
            "source": entry["source"],
            "entry": entry,
            **({"kind": SOURCE_VIEWER_KIND} if entry.get("kind") == SOURCE_VIEWER_KIND else {}),
            **({"cover_provenance": entry["cover_provenance"]} if "cover_provenance" in entry else {}),
            **({"intro_frames": entry["intro_frames"], "intro_source_sha256": entry["intro_source_sha256"]}
               if "intro" in entry["viewer"] else {}),
            **({"inputs": {"course_sha256": entry["course_sha256"]}}
               if "course_sha256" in entry else {}),
        }
    return result


def mirrored_names(entry):
    """Stage viewer roles plus compact registered native teaching input."""
    if entry.get("kind") == SOURCE_VIEWER_KIND:
        return set(entry["assets"])
    names = set(entry["viewer"].values())
    if native_teaching_archive(entry):
        names.add("final.arcd")
    return names


def native_teaching_archive(entry):
    """Only a registered native procedural archive; never mirror large proof ZIPs."""
    record = entry.get("entry") or {}
    return (record.get("publication_kind") == "procedural"
            and record.get("native_archive_in_release") is True
            and {"final.arcd", "final.glb"} <= set(entry.get("assets", {}))
            and bool((entry.get("inputs") or {}).get("course_sha256")))


def _read_unique_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"{path.name}: duplicate JSON key {key!r}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs)


def verify_source_package(root, entry, folder):
    """Validate all registered files, the original source pin, license and page inventory."""
    root, folder = Path(root), Path(folder)
    if entry.get("kind") != SOURCE_VIEWER_KIND:
        raise ValueError("not a source-viewer-v1 artifact")
    cid, assets = entry["course"], entry["assets"]
    if (cid not in SOURCE_ADAPTER_FILES or entry["viewer"] != source_viewer_roles(entry["version"])
            or set(assets) != source_package_names(cid, entry["version"])):
        raise ValueError("unreviewed source package inventory")
    for name, meta in assets.items():
        path = folder / name
        if path.is_symlink() or play_mirror.verify_file(path, meta) != "ok" or meta["size"] <= 0:
            raise ValueError(f"{name}: source package asset missing or mismatched")
    reviewed = root / "scripts/course_sources" / (cid + ".json")
    if (folder / "source.json").read_bytes() != reviewed.read_bytes():
        raise ValueError("source manifest differs from reviewed pin")
    source = _read_unique_json(reviewed)
    if (source.get("adapter"), source.get("license")) != (cid, "MIT") or not source.get("files"):
        raise ValueError("invalid reviewed source adapter/license")
    license_path = root / "workbench/benchmark-to-tutorial/LICENSE.upstream"
    if (folder / "LICENSE.upstream").read_bytes() != license_path.read_bytes():
        raise ValueError("upstream license differs from reviewed copy")
    checksums = _read_unique_json(folder / "checksums.json")
    expected = {name: meta["sha256"] for name, meta in assets.items() if name != "checksums.json"}
    if checksums != expected:
        raise ValueError("source package checksum inventory differs from registry")
    course = _read_unique_json(folder / "course.json")
    if not isinstance(course, dict) or course.get("format") != SOURCE_VIEWER_KIND:
        raise ValueError("invalid source viewer course format")
    pages = course.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("source viewer pages required")
    expected_pages = {name for name in assets if name.endswith(".html") and name != "index.html"}
    actual_pages = []
    for page in pages:
        if (not isinstance(page, dict) or not isinstance(page.get("title"), str)
                or not page["title"].strip() or not isinstance(page.get("file"), str)
                or not isinstance(page.get("steps"), list) or not page["steps"]):
            raise ValueError("invalid source viewer page")
        actual_pages.append(page["file"])
    if len(set(actual_pages)) != len(actual_pages) or set(actual_pages) != expected_pages:
        raise ValueError("source viewer page inventory differs from registered HTML")
    if "preview" in entry["viewer"]:
        source_preview.verify(cid, folder, course)
    elif "preview" in course:
        raise ValueError("historical source viewer cannot declare an unregistered preview")
    return course


def inspect_entries(entries, assets_dir, root=SCRIPT_DIR.parent):
    """Inspect source bundles without applying film readiness to a no-video lesson."""
    report = play_mirror.inspect_entries({cid: row for cid, row in entries.items()
                                         if row.get("kind") != SOURCE_VIEWER_KIND}, assets_dir)
    for cid, row in entries.items():
        if row.get("kind") != SOURCE_VIEWER_KIND:
            continue
        folder = Path(assets_dir) / row["tag"] if assets_dir is not None else None
        roles = {}
        for name, meta in row["assets"].items():
            path = folder / name if folder is not None else None
            status = play_mirror.verify_file(path, meta) if path is not None else "missing"
            role = next((role for role, file in row["viewer"].items() if file == name), name)
            roles[role] = {"name": name, "status": status, **meta,
                           "path": str(path) if status == "ok" else "", "url": row["files"].get(name, "")}
        state, reason = "unavailable", "source lesson assets unavailable"
        if folder is not None:
            try:
                verify_source_package(root, row, folder)
            except (OSError, UnicodeError, ValueError) as error:
                reason = str(error)
            else:
                state, reason = "ready", ""
        report[cid] = {"course": cid, "version": row["version"], "tag": row["tag"],
                       "release_url": row.get("release_url", ""), "entry": row, "state": state,
                       "reason": reason, "roles": roles}
    return report


def _download_release(repo, tag, name, timeout=120):
    """Bytes of one release asset, or None when the release or the asset is absent.

    Public releases need no token; a token is sent when present so a private
    mirror works too. Any 4xx is reported as "missing" rather than raising: the
    caller turns that into the same degraded state a lost release produces,
    and `verify --strict-release` is what makes a published course fail.
    """
    url = f"https://github.com/{repo}/releases/download/{tag}/{urllib.parse.quote(name)}"
    request = urllib.request.Request(url, headers={"User-Agent": "course-artifacts"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code in (403, 404):
            return None
        raise
    except urllib.error.URLError:
        return None


def _write_verified(target, data, meta):
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=target.name + ".", suffix=".part", dir=target.parent)
    try:
        with open(fd, "wb") as handle:
            handle.write(data)
        status = play_mirror.verify_file(tmp, meta)
        if status != "ok":
            Path(tmp).unlink(missing_ok=True)
            return status
        Path(tmp).replace(target)
        return "ok"
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def stage(root, manifest, assets_dir, course=None, log=None):
    """Verify cached files and fetch missing/mismatched ones from their declared source.

    Returns {course: {version, tag, state, reason, roles, actions}} where state matches
    `play_mirror.inspect_entries` and actions maps file names to full|cached|missing|mismatch.
    """
    say = log or (lambda _msg: None)
    root = Path(root)
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    entries = artifact_entries(manifest)
    actions = {}

    # First pass: trust nothing from the cache key; re-hash every file.
    pending = {}
    for cid in sorted(entries):
        if course and cid != course:
            continue
        entry = entries[cid]
        folder = assets_dir / entry["tag"]
        actions[cid] = {}
        pending[cid] = []
        for name in sorted(mirrored_names(entry)):
            status = play_mirror.verify_file(folder / name, entry["assets"][name])
            if status == "ok":
                actions[cid][name] = "cached"
            else:
                if (folder / name).exists():
                    (folder / name).unlink(missing_ok=True)
                actions[cid][name] = status
                pending[cid].append(name)

    # Second pass: materialize only what is missing or mismatched.
    for cid in sorted(pending):
        if not pending[cid]:
            continue
        entry = entries[cid]
        folder = assets_dir / entry["tag"]
        source = entry["source"]
        for name in pending[cid]:
            data = _download_release(source["repo"], source["tag"], name)
            where = f"{source['repo']}@{source['tag']}"
            if data is None:
                actions[cid][name] = "missing"
                say(f"{entry['tag']}/{name}: missing (source {source['kind']}:{where})")
                continue
            status = _write_verified(folder / name, data, entry["assets"][name])
            if status == "ok":
                actions[cid][name] = "fetched + verified"
                say(f"{entry['tag']}/{name}: fetched + verified")
            else:
                actions[cid][name] = status
                say(f"{entry['tag']}/{name}: source bytes {status}; discarded")

    inspected = inspect_entries(entries, assets_dir, root)
    report = {}
    for cid in sorted(inspected):
        info = inspected[cid]
        report[cid] = {
            "version": info["version"],
            "tag": info["tag"],
            "state": info["state"],
            "reason": info["reason"],
            "roles": {role: {key: item.get(key) for key in ("name", "status", "sha256", "size")}
                      for role, item in info["roles"].items()},
            "actions": actions.get(cid, {}),
        }
    return report


VIEWER_FILES = (("html", "index.html", True), ("video", "lesson.mp4", True), ("poster", "cover.jpg", False))


def _file_meta(path):
    data = Path(path).read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def record(manifest, course, version, folder, repo=DEFAULT_REPO, tag=None):
    """Return a manifest with one viewer artifact entry recorded from a local build folder.

    `manifest=None` starts a fresh schema-1 index. Existing entries for the same
    (course, version) are replaced; other entries are kept untouched. The result is validated
    with `validate_manifest` before it can be written, so a bad build folder fails loudly.
    """
    folder = Path(folder)
    if not releases_index.COURSE.fullmatch(course or ""):
        raise ValueError(f"record: invalid course id {course!r}")
    if not releases_index.VERSION.fullmatch(version or ""):
        raise ValueError(f"record: invalid version {version!r}")
    viewer = {}
    assets = {}
    for role, name, required in VIEWER_FILES:
        path = folder / name
        if not path.is_file():
            if required:
                raise ValueError(f"record: missing viewer file {path}")
            continue
        if path.stat().st_size <= 0:
            raise ValueError(f"record: empty viewer file {path}")
        viewer[role] = name
        assets[name] = _file_meta(path)
    entry = {
        "course": course,
        "version": version,
        # One channel: the release tag is derived from course+version, so the same
        # pair can never be served from two places.
        "source": {"kind": "github-release", "repo": repo,
                   "tag": tag or releases_index.tag_name(course, version)},
        "assets": assets,
        "viewer": viewer,
    }
    # Build receipts hash the frozen course and actual output files. Do not
    # record a live worktree source SHA after the build or trust a stale receipt.
    receipt_path = folder / "build-inputs.json"
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict) or type(receipt.get("schema")) is not int or receipt["schema"] != 1:
            raise ValueError("record: invalid build receipt schema")
        hashes = receipt.get("artifacts")
        if not isinstance(hashes, dict) or any(hashes.get(name) != meta["sha256"]
                                               for name, meta in assets.items()):
            raise ValueError("record: viewer assets disagree with build receipt")
        entry["course_sha256"] = receipt.get("course_sha256")
    data = manifest if manifest else {"schema": SCHEMA, "artifacts": []}
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("artifacts"), list):
        raise ValueError("record: manifest must be a schema-1 artifacts object")
    kept = [item for item in data["artifacts"] if (item.get("course"), item.get("version")) != (course, version)]
    kept.append(entry)
    kept.sort(key=lambda item: (item["course"], releases_index.version_key(item["version"])))
    result = {"schema": SCHEMA, "artifacts": kept}
    return validate_manifest(result, "artifacts.index.json")


def write_manifest(path, manifest):
    """Write a validated manifest deterministically (sorted entries, 2-space indent, newline)."""
    validate_manifest(manifest, str(path))
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    Path(path).write_text(text, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Stage and verify Pages course artifacts")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("stage", "verify"):
        sub = commands.add_parser(name)
        sub.add_argument("--manifest", type=Path, default=None,
                         help="explicit historical/fixture manifest; default is canonical public registry")
        sub.add_argument("--assets-dir", type=Path, required=True)
        sub.add_argument("--root", type=Path, default=SCRIPT_DIR.parent)
        sub.add_argument("--course", help="limit to one course id")
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--strict", action="store_true", help="exit 1 if any artifact is not ready")
        sub.add_argument("--strict-release", action="store_true",
                         help="exit 1 if a github-release-sourced artifact is not ready")
        sub.add_argument("--release-only", action="store_true",
                         help="reject any live git-branch publication row")
    rec = commands.add_parser("record", help="record one local build folder in artifacts.index.json")
    rec.add_argument("--manifest", type=Path, default=SCRIPT_DIR.parent / INDEX)
    rec.add_argument("--course", required=True)
    rec.add_argument("--version", required=True)
    rec.add_argument("--folder", type=Path, required=True)
    rec.add_argument("--repo", default=DEFAULT_REPO, help="owner/name that hosts the release")
    args = parser.parse_args(argv)
    if args.command == "record":
        parser.error("standalone artifact registration is retired; use migrate_artifact_releases.py register-release after publishing verified assets")
    try:
        manifest = load_manifest(args.manifest) if args.manifest else load_public_manifest(args.root)
    except ValueError as error:
        parser.error(str(error))
    if args.release_only and any(row["source"]["kind"] != "github-release" for row in manifest["artifacts"]):
        parser.error("public publishing accepts GitHub Release assets only")
    if args.command == "stage":
        report = stage(args.root, manifest, args.assets_dir,
                       course=args.course, log=lambda msg: print(msg, file=sys.stderr))
    else:
        entries = artifact_entries(manifest)
        if args.course:
            entries = {cid: entry for cid, entry in entries.items() if cid == args.course}
        inspected = inspect_entries(entries, args.assets_dir, args.root)
        report = {cid: {"version": info["version"], "tag": info["tag"], "state": info["state"],
                        "reason": info["reason"],
                        "roles": {role: {"name": item["name"], "status": item["status"],
                                         "sha256": item["sha256"], "size": item["size"]}
                                  for role, item in info["roles"].items()}}
                  for cid, info in sorted(inspected.items())}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if not report:
            print("no course artifacts declared")
        for cid, info in report.items():
            extra = f" ({info['reason']})" if info["reason"] else ""
            print(f"{cid}: {info['version']} {info['state']}{extra}")
    if args.strict and any(info["state"] != "ready" for info in report.values()):
        return 1
    if args.strict_release:
        released = {cid for cid, entry in artifact_entries(manifest).items()
                    if entry["source"]["kind"] == "github-release"}
        if args.course:
            released &= {args.course}
        broken = sorted(cid for cid in released
                        if report.get(cid, {}).get("state") != "ready")
        if broken:
            for cid in broken:
                print(f"{cid}: release asset missing or mismatched ({report.get(cid, {}).get('state')})",
                      file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
