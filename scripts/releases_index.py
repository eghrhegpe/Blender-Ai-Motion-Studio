"""Maintain releases.index.json: the committed manifest of releases hosted on GitHub Releases.

The manifest is derived data, written only after a release's assets have been uploaded:
`course-release.yml` builds + packs on a self-hosted runner, publishes a GitHub Release, then calls
`releases_index.py add` to register the downloadable asset URLs plus integrity metadata. `site_build.py`
reads the same manifest so GitHub Pages can link online downloads and mirror the interactive viewer,
and `release_check.py` compares each entry's recorded inputs with the current tree to decide whether a
rebuild is needed at all.

Schema 2 (current; schema 1 indexes remain readable, old releases stay downloadable):

    {
      "schema": 2,
      "releases": [
        {
          "course": "goblet",
          "version": "V1",
          "tag": "course-goblet-V1",
          "release_url": "https://github.com/<owner>/<repo>/releases/tag/course-goblet-V1",
          "receipt": true,
          "inputs": {"course_sha256": "...", "engine": {"page.py": "..."}, "pipeline_sha256": "..."},
          "files": {"index.html": "https://github.com/<owner>/<repo>/releases/download/course-goblet-V1/index.html", ...},
          "assets": {"index.html": {"sha256": "...", "size": 123}, ...},
          "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"}
        }
      ]
    }

`assets` covers every name in `files`; `viewer` points at the self-contained interactive lesson
(html + video are required, poster is optional). Schema 1 entries have neither field and are treated as
download-only releases (no online mirroring).

Commands:

    python scripts/releases_index.py add --course goblet --version V1 --repo OWNER/REPO \
        --folder releases/goblet-V1 [--index releases.index.json] [--replace]
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import presentation_identity
from arachne_timing_projection import FPS, FIXED_MERGED, DIRECTED_MERGED, check_duration

ROOT = Path(__file__).resolve().parents[1]
INDEX = "releases.index.json"
SCHEMA = 2
LEGACY_SCHEMA = 1
COURSE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
VERSION = re.compile(r"^V[0-9]+(?:\.[0-9]+)*$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
# Tags a Page artifact may be pinned to. No `latest`, no branch, no movable ref.
RELEASE_TAG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
VIEWER_REQUIRED = ("html", "video")
# Optional roles may be declared; only html and video gate a ready state.
VIEWER_ROLES = ("html", "video", "poster", "geometry")
GALLERY_COVER_FILE = "cover-frame0.png"
MAX_GALLERY_COVER_BYTES = 8 * 1024 * 1024


def gallery_frame_count(row):
    """Validate the registry projection; the released manifest remains authoritative."""
    total = row.get("totalSteps")
    if (type(total) is not int or total <= 0 or type(row.get("renderedSteps")) is not int
            or row["renderedSteps"] != total or type(row.get("fps")) is not int or row["fps"] != FPS):
        raise ValueError("invalid full gallery state/fps count")
    schema = row.get("timingSchema", FIXED_MERGED)
    if schema == FIXED_MERGED:
        count = total * FPS
        if "encodedFrameCount" in row and (type(row["encodedFrameCount"]) is not int or row["encodedFrameCount"] != count):
            raise ValueError("fixed gallery frame count mismatch")
    elif schema == DIRECTED_MERGED:
        count = row.get("encodedFrameCount")
        if type(count) is not int or count < total:
            raise ValueError("invalid directed gallery frame count")
        if not all(isinstance(row.get(k), str) and HEX64.fullmatch(row[k])
                   for k in ("manifestSHA256", "checksumManifestSHA256")):
            raise ValueError("directed gallery requires released manifest/checksum binding")
    else:
        raise ValueError("unsupported gallery timing schema")
    # Historical fixed/body-only records remain readable. Once a production
    # prologue is declared, every role and count is mandatory: no cover from a
    # gallery catalogue or a different video may stand in for frame zero.
    production = {"introFrameCount", "bodyFrameCount", "productionProofSHA256", "cover"}
    if production & row.keys():
        cover = row.get("cover")
        if (not production <= row.keys() or schema != DIRECTED_MERGED
                or type(row["introFrameCount"]) is not int or row["introFrameCount"] != 3 * FPS
                or type(row["bodyFrameCount"]) is not int or row["bodyFrameCount"] < total
                or row["introFrameCount"] + row["bodyFrameCount"] != count
                or not isinstance(row["productionProofSHA256"], str) or not HEX64.fullmatch(row["productionProofSHA256"])
                or not isinstance(cover, dict) or set(cover) != {"file", "bytes", "sha256", "frame", "width", "height"}
                or cover["file"] != GALLERY_COVER_FILE
                or type(cover["bytes"]) is not int or not 0 < cover["bytes"] <= MAX_GALLERY_COVER_BYTES
                or not isinstance(cover["sha256"], str) or not HEX64.fullmatch(cover["sha256"])
                or type(cover["frame"]) is not int or cover["frame"] != 0
                or (cover["width"], cover["height"]) != (row.get("width"), row.get("height"))
                or type(cover["width"]) is not int or type(cover["height"]) is not int
                or (cover["width"], cover["height"]) != ((1280,720) if row.get("format") == "landscape" else (720,1280))):
            raise ValueError("invalid directed production intro/cover/proof binding")
    check_duration(row.get("durationSeconds"), count)
    return count


def gallery_current_tag(index, scene, layout):
    """Return the current single gallery pointer (None for first publication)."""
    matches=[r["tag"] for r in index.get("arachne_full", [])
             if (r["scene"],r["format"])==(scene,layout)]
    if len(matches)>1:
        raise ValueError("duplicate current scene/layout")
    return matches[0] if matches else None


def require_gallery_previous(index, scene, layout, expected):
    current=gallery_current_tag(index,scene,layout)
    if current!=expected:
        raise ValueError("existing gallery layout registered or changed; explicit version migration required")
    return current


def tag_name(course, version):
    return f"course-{course}-{version}"


def version_key(version):
    """V1 < V2 < V10 < V2.1 — numeric tuple, the same ordering as course_library.release_folders."""
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError(f"invalid release version: {version!r}")
    return tuple(int(part) for part in version[1:].split("."))


def empty_index():
    return {"schema": SCHEMA, "releases": []}


def hash_file(path):
    digest = sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_inputs(inputs, origin):
    if not isinstance(inputs, dict):
        raise ValueError(f"{origin}: inputs must be an object")
    if not isinstance(inputs.get("course_sha256"), str) or not HEX64.fullmatch(inputs["course_sha256"]):
        raise ValueError(f"{origin}: inputs.course_sha256 must be a sha256 hex digest")
    if not isinstance(inputs.get("pipeline_sha256"), str) or not HEX64.fullmatch(inputs["pipeline_sha256"]):
        raise ValueError(f"{origin}: inputs.pipeline_sha256 must be a sha256 hex digest")
    presentation_identity.validate(inputs.get("presentation"))
    engine = inputs.get("engine")
    if not isinstance(engine, dict) or not engine:
        raise ValueError(f"{origin}: inputs.engine must be a non-empty object")
    for name, value in engine.items():
        if not isinstance(name, str) or not name or not isinstance(value, str) or not HEX64.fullmatch(value):
            raise ValueError(f"{origin}: inputs.engine[{name!r}] must be a sha256 hex digest")


def _validate_assets(assets, files, origin):
    if not isinstance(assets, dict) or set(assets) != set(files):
        raise ValueError(f"{origin}: assets must describe exactly the files listed in files")
    for name, meta in assets.items():
        if not isinstance(meta, dict):
            raise ValueError(f"{origin}: assets[{name!r}] must be an object")
        digest, size = meta.get("sha256"), meta.get("size")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            raise ValueError(f"{origin}: assets[{name!r}].sha256 must be a sha256 hex digest")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise ValueError(f"{origin}: assets[{name!r}].size must be a non-negative integer")


def _validate_viewer(viewer, files, origin):
    if not isinstance(viewer, dict):
        raise ValueError(f"{origin}: viewer must be an object")
    unknown = set(viewer) - set(VIEWER_ROLES)
    if unknown:
        raise ValueError(f"{origin}: viewer has unknown roles {sorted(unknown)}")
    for role in VIEWER_REQUIRED:
        if not isinstance(viewer.get(role), str) or viewer[role] not in files:
            raise ValueError(f"{origin}: viewer.{role} must name a file listed in files")
    if "poster" in viewer and (not isinstance(viewer["poster"], str) or viewer["poster"] not in files):
        raise ValueError(f"{origin}: viewer.poster must name a file listed in files")


def validate_index(data, origin=INDEX):
    """Strict schema check; raises ValueError with a readable message."""
    if not isinstance(data, dict) or data.get("schema") not in (LEGACY_SCHEMA, SCHEMA):
        raise ValueError(f"{origin}: schema must be {SCHEMA} (legacy {LEGACY_SCHEMA} is still readable)")
    schema = data["schema"]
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
        if schema == SCHEMA:
            _validate_assets(item.get("assets"), files, f"{origin}: {tag}")
            _validate_viewer(item.get("viewer"), files, f"{origin}: {tag}")
            if item["inputs"].get("presentation") and (item["viewer"].get("poster")!="cover-source.png" or not {"shared-render-proof.json","cover-source.png","cover.jpg","silent.mp4"}.issubset(files)):
                raise ValueError(f"{origin}: {tag}: shared release must register exact poster and proof")
    if "artifacts" in data:
        # One authoritative Release index, with typed viewer/evidence records for
        # non-DSL releases and historical viewer-only releases. No fake Blender receipt.
        import course_artifacts
        typed = course_artifacts.validate_manifest({"schema": 1, "artifacts": data["artifacts"]}, origin)
        for item in typed["artifacts"]:
            if item["source"]["kind"] != "github-release":
                raise ValueError(f"{origin}: public artifact must be a GitHub Release")
            if (item["course"], item["version"]) in seen:
                raise ValueError(f"{origin}: duplicate published version across release types")
    if "arachne_full" in data:
        # Gallery films have distinct scene/layout/version semantics, not fake DSL receipts.
        if schema != SCHEMA or not isinstance(data["arachne_full"], list):
            raise ValueError(f"{origin}: arachne_full requires schema 2 and a list")
        gallery_seen = set()
        tags = {r["tag"] for r in rows} | {r["source"]["tag"] for r in data.get("artifacts", [])}
        for item in data["arachne_full"]:
            if not isinstance(item, dict):
                raise ValueError(f"{origin}: invalid gallery release")
            scene, layout, commit = item.get("scene"), item.get("format"), item.get("sourceCommit")
            if not isinstance(scene, str) or not COURSE.fullmatch(scene) or layout not in ("landscape", "portrait") \
                    or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
                raise ValueError(f"{origin}: invalid gallery scene/layout/commit")
            tag = f"arachne-full-v8-{scene}-{layout}-{commit}"
            if item.get("tag") != tag or tag in tags or (scene, layout) in gallery_seen:
                raise ValueError(f"{origin}: duplicate or invalid gallery release {tag}")
            if item.get("complete") is not True or item.get("publicationVerified") is not True:
                raise ValueError(f"{origin}: gallery release not verified {tag}")
            video = item.get("video")
            if not isinstance(video, dict) or video.get("file") != f"{scene}-full-{layout}.mp4" \
                    or type(video.get("bytes")) is not int or video["bytes"] <= 0 \
                    or not isinstance(video.get("sha256"), str) or not HEX64.fullmatch(video["sha256"]):
                raise ValueError(f"{origin}: invalid gallery video identity {tag}")
            gallery_frame_count(item)
            tags.add(tag)
            gallery_seen.add((scene, layout))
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
    """Build one schema-2 manifest entry from a packed release folder (valid build-inputs.json required)."""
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
    if "presentation" in receipt:
        inputs["presentation"] = receipt["presentation"]
    _validate_inputs(inputs, f"{folder.name}/build-inputs.json")
    names = sorted(path.name for path in folder.iterdir() if path.is_file() and not path.is_symlink())
    package = f"{expected_folder}-offline.zip"
    missing = [name for name in ("index.html", "lesson.mp4", package) if name not in names]
    if missing:
        raise ValueError(f"{folder.name}: release is incomplete, missing {', '.join(missing)}")
    tag = tag_name(course, version)
    base = f"https://github.com/{repo}/releases"
    assets = {name: {"sha256": hash_file(folder / name), "size": (folder / name).stat().st_size}
              for name in names}
    viewer = {"html": "index.html", "video": "lesson.mp4"}
    if inputs.get("presentation"):
        need={"shared-render-proof.json","cover-source.png","cover.jpg","lesson.mp4","silent.mp4","index.html"}
        if not need.issubset(assets):
            raise ValueError("shared release lacks exact film/cover evidence")
        proof=json.loads((folder/"shared-render-proof.json").read_text(encoding="utf8"))
        bound=receipt.get("artifacts",{})
        cover=proof.get("cover",{})
        # Shared packs are stamped with the same frozen identity that launched
        # the renderer. Hash agreement alone does not bind the proof to it.
        identity=receipt.get("build_identity")
        source=identity.get("source_commit") if isinstance(identity,dict) else None
        export=proof.get("export",{})
        if (not isinstance(source,str) or not re.fullmatch(r"[0-9a-f]{40}",source)
                or proof.get("sourceCommit")!=source or proof.get("inputSourceCommit")!=source
                or not isinstance(export,dict) or export.get("sourceCommit")!=source):
            raise ValueError("shared release proof source commit disagrees with build identity")
        if not (receipt.get("shared_proof_sha256")==assets["shared-render-proof.json"]["sha256"]
                and proof.get("schema")=="bams.formal.shared.v1"
                and proof.get("verifiedGui") is False
                and proof.get("v8Sha256")==inputs["presentation"]["v8_sha256"]
                and proof.get("lessonSha256")==assets["lesson.mp4"]["sha256"]
                and receipt.get("silent_sha256")==proof.get("silentSha256")==assets["silent.mp4"]["sha256"]
                and cover.get("frame")==0
                and cover.get("sourcePngSha256")==assets["cover-source.png"]["sha256"]
                and cover.get("jpegSha256")==assets["cover.jpg"]["sha256"]
                and all(bound.get(n)==assets[n]["sha256"] for n in need-{"silent.mp4"})):
            raise ValueError("shared release proof disagrees with delivered bytes")
        # One registered poster is the exact decoded video frame and the
        # self-contained HTML must use that same byte-authoritative asset.
        # The JPEG remains an offline compatibility derivative, not a second
        # published poster. Refuse older pilots with only a JPEG viewer.
        html = (folder/"index.html").read_text(encoding="utf8")
        if html.count('poster="cover-source.png"')!=1 or 'poster="cover.jpg"' in html:
            raise ValueError("shared viewer must use the exact registered video-frame poster")
        viewer["poster"]="cover-source.png"
    elif "cover.jpg" in names:
        viewer["poster"] = "cover.jpg"
    return {
        "course": course,
        "version": version,
        "tag": tag,
        "release_url": f"{base}/tag/{tag}",
        "receipt": True,
        "inputs": inputs,
        "files": {name: f"{base}/download/{tag}/{name}" for name in names},
        "assets": assets,
        "viewer": viewer,
    }


def upsert(index, entry, replace=False):
    """Return a new index with entry added (or replacing the same course+version when replace=True)."""
    validate_index(index)
    candidate = {**index, "releases": [*index["releases"]]}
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