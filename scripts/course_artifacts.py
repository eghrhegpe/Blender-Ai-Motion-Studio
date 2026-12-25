"""Pages-consumed course artifacts: declare viewer assets, stage them, verify every byte.

The site is built by CI and can carry course viewer assets directly in the Pages artifact. This
module owns the repository-level `artifacts.index.json` (schema 1), which is independent from
`releases.index.json` (the long-term GitHub Release archive):

    artifacts.index.json  -> what the Pages build consumes (viewer HTML / video / poster)
    releases.index.json   -> what GitHub Releases archive (full offline package + viewer assets)

Each artifact entry names its source and records SHA-256 + size for every viewer file. Staging
never trusts an existing cache key alone: cached files are re-hashed against the manifest, and a
missing / mismatched file is fetched from its declared source, verified again, then moved into
place atomically. Missing sources leave the course in the same explicit degraded states as
`play_mirror.py` (ready / video_missing / unavailable); they never block the rest of the site.

Commands (stdlib only):

    python scripts/course_artifacts.py verify --manifest artifacts.index.json --assets-dir release-assets
    python scripts/course_artifacts.py stage --manifest artifacts.index.json --assets-dir release-assets --root . --git-fetch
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

INDEX = "artifacts.index.json"
SCHEMA = 1
SOURCE_KINDS = ("git-branch", "github-release")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


def _fail(origin, message):
    raise ValueError(f"{origin}: {message}")


def _validate_source(source, origin, index, course=None, version=None):
    if not isinstance(source, dict):
        _fail(origin, f"artifacts[{index}].source must be an object")
    kind = source.get("kind")
    if kind not in SOURCE_KINDS:
        _fail(origin, f"artifacts[{index}].source.kind must be one of {', '.join(SOURCE_KINDS)}")
    if kind == "git-branch":
        ref = source.get("ref")
        path = source.get("path")
        if not isinstance(ref, str) or not REF_RE.fullmatch(ref) or ".." in ref or ref.endswith("/"):
            _fail(origin, f"artifacts[{index}].source.ref is not a valid branch name: {ref!r}")
        if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
            _fail(origin, f"artifacts[{index}].source.path must stay inside the branch: {path!r}")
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
        if not isinstance(viewer.get("video"), str) or not viewer["video"]:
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
        if set(assets) != names:
            _fail(origin, f"{where}.assets keys must match viewer files {sorted(names)}")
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
                        and type(cover["frame"]) is int and 0 <= cover["frame"] < entry["intro_frames"]
                        and (cover["width"],cover["height"])==(1200,675)
                        and cover["resize"]=="Pillow LANCZOS, RGB, 16:9 full-frame"
                        and releases_index.HEX64.fullmatch(cover["pixelSha256"])
                        and cover["coverSha256"]==assets[viewer["poster"]]["sha256"]
                        and cover["sourceVideoSha256"]==assets[viewer["intro"]]["sha256"])
            except (KeyError,TypeError):
                good=False
            if not good:
                _fail(origin, f"{where}.cover_provenance must bind the title frame and exact registered media")
        for name, meta in assets.items():
            if not isinstance(name, str) or "/" in name or name in (".", ".."):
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
    return validate_manifest(data, str(origin or path))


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
        result[course] = {
            "course": entry["course"],
            "version": entry["version"],
            "tag": releases_index.tag_name(entry["course"], entry["version"]),
            "release_url": "",
            "files": {},  # artifacts are consumed by Pages; GitHub Release downloads stay in releases.index.json
            "assets": entry["assets"],
            "viewer": entry["viewer"],
            "source": entry["source"],
            "entry": entry,
            **({"cover_provenance": entry["cover_provenance"]} if "cover_provenance" in entry else {}),
            **({"intro_frames": entry["intro_frames"], "intro_source_sha256": entry["intro_source_sha256"]}
               if "intro" in entry["viewer"] else {}),
            **({"inputs": {"course_sha256": entry["course_sha256"]}}
               if "course_sha256" in entry else {}),
        }
    return result


def _git(root, *args, timeout=120):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=timeout)


def _ref_candidates(ref):
    return (f"refs/remotes/origin/{ref}", ref, f"refs/heads/{ref}")


def _read_from_git(root, ref, path, name):
    rel = f"{path.rstrip('/')}/{name}"
    for candidate in _ref_candidates(ref):
        proc = _git(root, "show", f"{candidate}:{rel}")
        if proc.returncode == 0:
            return proc.stdout
    return None


def _download_release(repo, tag, name, timeout=120):
    """Bytes of one release asset, or None when the release or the asset is absent.

    Public releases need no token; a token is sent when present so a private
    mirror works too. Any 4xx is reported as "missing" rather than raising: the
    caller turns that into the same degraded state a lost git branch produces,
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


def _fetch_refs(root, refs, log):
    for ref in sorted(refs):
        proc = _git(root, "fetch", "--no-tags", "--depth", "1", "origin",
                    f"+refs/heads/{ref}:refs/remotes/origin/{ref}", timeout=180)
        if proc.returncode == 0:
            log(f"git fetch origin {ref}: ok")
        else:
            detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            log(f"git fetch origin {ref}: failed ({detail[-1] if detail else proc.returncode})")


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


def stage(root, manifest, assets_dir, fetch_refs=False, course=None, log=None):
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
    needed_refs = set()

    # First pass: trust nothing from the cache key; re-hash every file.
    pending = {}
    for cid in sorted(entries):
        if course and cid != course:
            continue
        entry = entries[cid]
        folder = assets_dir / entry["tag"]
        actions[cid] = {}
        pending[cid] = []
        for name in sorted(entry["assets"]):
            status = play_mirror.verify_file(folder / name, entry["assets"][name])
            if status == "ok":
                actions[cid][name] = "cached"
            else:
                if (folder / name).exists():
                    (folder / name).unlink(missing_ok=True)
                actions[cid][name] = status
                pending[cid].append(name)
        if pending[cid] and entry["source"]["kind"] == "git-branch":
            needed_refs.add(entry["source"]["ref"])
    if fetch_refs and needed_refs:
        _fetch_refs(root, needed_refs, say)

    # Second pass: materialize only what is missing or mismatched.
    for cid in sorted(pending):
        if not pending[cid]:
            continue
        entry = entries[cid]
        folder = assets_dir / entry["tag"]
        source = entry["source"]
        for name in pending[cid]:
            data = None
            where = ""
            if source["kind"] == "git-branch":
                data = _read_from_git(root, source["ref"], source["path"], name)
                where = f"{source['ref']}/{source['path']}"
            elif source["kind"] == "github-release":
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

    inspected = play_mirror.inspect_entries(entries, assets_dir)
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


def record(manifest, course, version, folder, source_ref, source_path=None):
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
        "source": {"kind": "git-branch", "ref": source_ref, "path": source_path or f"course-{course}-{version}"},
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
        sub.add_argument("--manifest", type=Path, default=SCRIPT_DIR.parent / INDEX)
        sub.add_argument("--assets-dir", type=Path, required=True)
        sub.add_argument("--root", type=Path, default=SCRIPT_DIR.parent)
        sub.add_argument("--course", help="limit to one course id")
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--strict", action="store_true", help="exit 1 if any artifact is not ready")
        sub.add_argument("--strict-release", action="store_true",
                         help="exit 1 if a github-release-sourced artifact is not ready")
        if name == "stage":
            sub.add_argument("--git-fetch", action="store_true",
                             help="fetch missing git-branch sources from origin before reading")
    rec = commands.add_parser("record", help="record one local build folder in artifacts.index.json")
    rec.add_argument("--manifest", type=Path, default=SCRIPT_DIR.parent / INDEX)
    rec.add_argument("--course", required=True)
    rec.add_argument("--version", required=True)
    rec.add_argument("--folder", type=Path, required=True)
    rec.add_argument("--source-ref", default="ci-artifacts")
    rec.add_argument("--source-path")
    args = parser.parse_args(argv)
    if args.command == "record":
        try:
            base = load_manifest(args.manifest) if args.manifest.is_file() else None
            manifest = record(base, args.course, args.version, args.folder, args.source_ref, args.source_path)
            write_manifest(args.manifest, manifest)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        entry = next(item for item in manifest["artifacts"]
                     if (item["course"], item["version"]) == (args.course, args.version))
        print(f"recorded {args.course} {args.version}: "
              + ", ".join(f"{name} {meta['size']} B {meta['sha256'][:12]}" for name, meta in entry["assets"].items()))
        return 0
    try:
        manifest = load_manifest(args.manifest)
    except ValueError as error:
        parser.error(str(error))
    if args.command == "stage":
        report = stage(args.root, manifest, args.assets_dir, fetch_refs=args.git_fetch,
                       course=args.course, log=lambda msg: print(msg, file=sys.stderr))
    else:
        entries = artifact_entries(manifest)
        if args.course:
            entries = {cid: entry for cid, entry in entries.items() if cid == args.course}
        inspected = play_mirror.inspect_entries(entries, args.assets_dir)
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