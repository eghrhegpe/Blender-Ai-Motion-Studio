"""Verified Arachne long-film projection of the public Release registry.

The site is pure/offline. Pages stages a receipt from a public GitHub release
and optionally mirrors the exact verified MP4 below a bounded byte budget.
Unverifiable releases are not advertised. Existing short players are untouched.
"""
from argparse import ArgumentParser
from hashlib import sha256, file_digest
from pathlib import Path
import json
import math
import os
import re
import struct
import tempfile
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
import zipfile

import arachne_full_player
import releases_index

INDEX = "docs/media/arachne/full-releases.json"
BASE = "docs/media/arachne"
REPO = "eghrhegpe/Blender-Ai-Motion-Studio"
GITHUB = f"https://github.com/{REPO}"
MAX_LAYOUT_OBSERVATION_BYTES = 16 * 1024 * 1024  # separate bounded derived previews
MAX_MIRROR_BYTES = 64 * 1024 * 1024  # total new media in one Pages build
HEX = re.compile(r"[0-9a-f]{64}")
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def require(value, message):
    if not value:
        raise ValueError(f"Arachne full release: {message}")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(raw):
    return sha256(raw).hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def row_hash(row):
    return digest(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def layout_size(layout):
    return (1280, 720) if layout == "landscape" else (720, 1280)


def read_index(root, works):
    """Validate registered release identity, counts, and original asset binding."""
    root = Path(root)
    path = root / INDEX
    canonical = root / releases_index.INDEX
    if canonical.is_file():
        require(not path.exists(), "dual live gallery registries are forbidden")
        registry = releases_index.load_index(canonical)
        return validate_rows(root, works, registry.get("arachne_full", []))
    if not path.exists():
        return []
    require(not path.is_symlink(), "index cannot be a symlink")
    doc = load(path)
    require(isinstance(doc, dict) and doc.get("schema") == 1 and isinstance(doc.get("releases"), list), "invalid index schema")
    return validate_rows(root, works, doc["releases"])


def validate_rows(root, works, records):
    """Retain the existing source/timeline evidence checks for either schema."""
    require(isinstance(records, list), "invalid gallery records")
    current = {w["id"]: w for w in works}
    rows, seen = [], set()
    for row in records:
        require(isinstance(row, dict), "invalid record")
        scene, layout = row.get("scene"), row.get("format")
        require(scene in current and layout in {"portrait", "landscape"}, "unknown scene or layout")
        require((scene, layout) not in seen, "duplicate scene/layout")
        seen.add((scene, layout))
        commit = row.get("sourceCommit", "")
        require(isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit), "invalid source commit")
        tag = f"arachne-full-v8-{scene}-{layout}-{commit}"
        require(row.get("tag") == tag and row.get("url") == f"{GITHUB}/releases/tag/{tag}", "invalid release tag/URL")
        require(row.get("complete") is True and row.get("publicationVerified") is True, "record is not a verified complete publication")
        vid = row.get("video")
        require(isinstance(vid, dict) and vid.get("file") == f"{scene}-full-{layout}.mp4"
                and isinstance(vid.get("sha256"), str) and HEX.fullmatch(vid["sha256"])
                and type(vid.get("bytes")) is int and vid["bytes"] > 0, "invalid video identity")
        source_bindings = {"sourceZipSha256": "source.zip", "sourceArchiveSha256": "scene.arcd",
                           "sourceTutorialZipSha256": "tutorial.zip"}
        require(all(isinstance(row.get(k), str) and HEX.fullmatch(row[k]) for k in source_bindings),
                "invalid original asset SHA")
        # Older completed films are not promoted after a source, native archive or teaching recipe changes.
        original = current[scene]["files"]
        if any(row[key] != original[role]["sha256"] for key, role in source_bindings.items()):
            continue
        with zipfile.ZipFile(Path(root) / BASE / scene / "source.zip") as source:
            annex = "final/derived-glass-proof.json" in source.namelist()
        total = current[scene]["parts"] + int(annex)
        releases_index.gallery_frame_count(row)
        require(row["totalSteps"] == total
                and (row.get("width"), row.get("height")) == layout_size(layout), "invalid full film timing/extent/source count")
        rows.append(row)
    return rows


def safe_url(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in HOSTS and p.port in (None, 443) and p.username is None


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(safe_url(newurl), "release redirected outside public GitHub hosts")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            # No credentials on any redirect, even back to api.github.com.
            # add_unredirected_header already prevents urllib propagation; this
            # explicit removal protects against future header-creation changes.
            redirected.remove_header("Authorization")
        return redirected


def is_release_metadata_url(url):
    p = urlsplit(url)
    return (p.scheme == "https" and p.netloc == "api.github.com"
            and not p.query and not p.fragment
            and re.fullmatch(r"/repos/" + re.escape(REPO) + r"/releases/tags/[A-Za-z0-9_.-]+", p.path) is not None)


def error_kind(exc):
    # Report status without printing exception URLs (which may contain signed
    # download credentials), response bodies or request headers.
    return f"HTTPError {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__


def open_public(url):
    require(safe_url(url), "invalid public release URL")
    req = Request(url, headers={"User-Agent": "BAMS-Arachne-Pages/1", "Accept": "application/vnd.github+json"})
    # GitHub-hosted runners share anonymous API quotas. Use the workflow's
    # read-only repository token only for release metadata; signed asset
    # redirects and all public download requests must remain unauthenticated.
    if is_release_metadata_url(url):
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            req.add_unredirected_header("Authorization", "Bearer " + token)
    resp = build_opener(Redirects()).open(req, timeout=60)
    require(safe_url(resp.geturl()), "release resolved outside public GitHub hosts")
    return resp


def validate_public(row, release):
    """GitHub public API must bind the actual released asset SHA and bytes."""
    require(release.get("draft") is False and release.get("tag_name") == row["tag"]
            and release.get("html_url") == row["url"], "release not public or tag mismatch")
    assets = [x for x in release.get("assets", []) if x.get("name") == row["video"]["file"]]
    require(len(assets) == 1, "missing or duplicate released MP4")
    asset = assets[0]
    download = f"{GITHUB}/releases/download/{row['tag']}/{row['video']['file']}"
    require(asset.get("state") == "uploaded" and asset.get("size") == row["video"]["bytes"]
            and asset.get("digest") == "sha256:" + row["video"]["sha256"]
            and asset.get("browser_download_url") == download, "released MP4 digest/size/URL differs")
    if row.get("timingSchema") == releases_index.DIRECTED_MERGED:
        for filename, key in (("frame-manifest.json", "manifestSHA256"), ("SHA256SUMS", "checksumManifestSHA256")):
            bound = [x for x in release.get("assets", []) if x.get("name") == filename]
            require(len(bound) == 1 and bound[0].get("state") == "uploaded"
                    and bound[0].get("digest") == "sha256:" + row[key], "directed release evidence missing or mismatched")
    cover = row.get("cover")
    if cover is not None:
        # Only accept the exact canonical published frame-zero asset. The
        # production publisher independently decodes frame zero; Pages stages
        # those immutable PNG bytes, never a new thumbnail composition.
        expected = [(cover["file"], cover["sha256"], cover["bytes"]),
                    ("production-proof.json", row["productionProofSHA256"], None)]
        for filename, digest_sha, size in expected:
            bound = [x for x in release.get("assets", []) if x.get("name") == filename]
            url = f"{GITHUB}/releases/download/{row['tag']}/{filename}"
            require(len(bound) == 1 and bound[0].get("state") == "uploaded"
                    and bound[0].get("digest") == "sha256:" + digest_sha
                    and type(bound[0].get("size")) is int and 0 < bound[0]["size"] <= arachne_full_player.MAX_EVIDENCE_BYTES
                    and (size is None or bound[0]["size"] == size)
                    and bound[0].get("browser_download_url") == url,
                    f"released {filename} digest/size/URL differs")
    require(type(release.get("id")) is int and release["id"] > 0, "invalid public release ID")
    if row.get("releaseId") is not None:
        require(row["releaseId"] == release["id"], "public release ID changed")
    return {"rowSha256": row_hash(row), "releaseId": release["id"], "public": True,
            "videoSha256": row["video"]["sha256"], "videoBytes": row["video"]["bytes"], "download": download,
            **({"coverSha256": cover["sha256"], "coverBytes": cover["bytes"],
                "productionProofSHA256": row["productionProofSHA256"]} if cover is not None else {})}


def stage_navigation(row, release, folder):
    """Optional metadata; an unavailable timeline must never hide a playable MP4."""
    def download_asset(name, expected):
        assets = [a for a in release.get("assets", []) if a.get("name") == name]
        require(len(assets) == 1, f"missing or duplicate {name}")
        asset = assets[0]
        url = f"{GITHUB}/releases/download/{row['tag']}/{name}"
        size = asset.get("size")
        require(asset.get("state") == "uploaded" and asset.get("digest") == "sha256:" + expected
                and type(size) is int and 0 < size <= arachne_full_player.MAX_EVIDENCE_BYTES
                and asset.get("browser_download_url") == url, f"wrong {name} evidence")
        record = {"bytes": size, "sha256": expected}
        target = folder / name
        if valid_file(target, record):
            return target
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                n = 0
                with open_public(url) as resp:
                    while chunk := resp.read(1 << 20):
                        n += len(chunk)
                        require(n <= size, f"{name} exceeds declared size")
                        tmp.write(chunk)
                tmp.flush()
                require(valid_file(temp, record), f"{name} digest/size mismatch")
            except BaseException:
                tmp.close()
                temp.unlink(missing_ok=True)
                raise
        temp.replace(target)
        return target

    manifest_sha = row.get("manifestSHA256")
    require(isinstance(manifest_sha, str) and HEX.fullmatch(manifest_sha), "missing manifest SHA")
    manifest = download_asset("frame-manifest.json", manifest_sha)
    document = arachne_full_player.read_hashed(manifest, manifest_sha)
    step_sha = document["source"]["stepsSha256"]
    require(isinstance(step_sha, str) and HEX.fullmatch(step_sha), "missing step SHA")
    steps = download_asset("steps.json", step_sha)
    return arachne_full_player.navigation(row, manifest, steps)


def stage_layout_observation(row, folder, remaining):
    """Optional Pages derivative of one verified canonical Release; not a new Release."""
    from arachne_layout_observation_media import build_media, verify_media
    directory = folder / "layout-observation"
    require(not directory.is_symlink(), "linked observation directory")
    directory.mkdir(exist_ok=True)
    movie, steps, manifest = (folder / row["video"]["file"], folder / "steps.json",
                              folder / "frame-manifest.json")
    output, proof = directory / "observation.mp4", directory / "receipt.json"
    require(not output.is_symlink() and not proof.is_symlink(), "linked observation output")
    source_bytes, manifest_bytes = steps.read_bytes(), manifest.read_bytes()
    # Each Pages run independently authenticates release metadata and verifies
    # the source film. Cached derivative is independently decode-verified, not
    # just accepted based on its previous filename or public status.
    result = None
    if output.is_file() and proof.is_file() and output.stat().st_size <= remaining:
        try:
            result = verify_media(source_bytes, manifest_bytes, movie, row["manifestSHA256"],
                                  output, load(proof), profile="web")
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            result = None
    if result is None:
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            encoded = Path(temp) / output.name
            result = build_media(source_bytes, manifest_bytes, movie, row["manifestSHA256"], encoded, profile="web")
            require(encoded.stat().st_size <= remaining, "observation exceeds allocated site budget")
            encoded.replace(output)
    require(result["outputVideo"]["bytes"] <= remaining, "observation exceeds allocated site budget")
    proof.write_text(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    return {"receiptSha256": file_hash(proof), "video": result["outputVideo"]}


def inspect_layout_observation(row, folder, record):
    """Recompute the selected-state plan and bind the exact staged receipt/video.

    Actual decoded pixel verification occurs in stage. This pure check neither
    runs ffmpeg nor trusts an unbound extra source registry.
    """
    from arachne_layout_observation import build_observation
    from arachne_layout_observation_media import WEB_MSE_CAP
    if not isinstance(record, dict):
        return None
    directory = folder / "layout-observation"
    if directory.is_symlink():
        return None
    proof = arachne_full_player.read_hashed(directory / "receipt.json", record.get("receiptSha256"))
    require(proof["schema"] == "local-layout-observation-media-v1"
            and proof["publicReleaseEligible"] is False and proof["sourceVideo"] == row["video"],
            "wrong observation source identity")
    plan = build_observation((folder / "steps.json").read_bytes(), (folder / "frame-manifest.json").read_bytes())
    require(plan == proof["plan"] and plan["sourceManifestSha256"] == row["manifestSHA256"]
            and proof["codecProfile"] == "h264-high-yuv420p",
            "wrong observation timing or source digest")
    output = record["video"]
    require(output == proof["outputVideo"] and output["file"] == "observation.mp4"
            and type(output["bytes"]) is int and 0 < output["bytes"] <= MAX_LAYOUT_OBSERVATION_BYTES
            and isinstance(output["sha256"], str) and HEX.fullmatch(output["sha256"]),
            "wrong observation output identity")
    require(valid_file(directory / output["file"], output), "observation file digest mismatch")
    pixels = proof["pixelVerification"]
    def mse_ok(values):
        return (isinstance(values, dict) and set(values) == {"avg", "y", "u", "v"}
                and all(type(v) in (float, int) and math.isfinite(v) and 0 <= v <= WEB_MSE_CAP
                        for v in values.values()))
    require(pixels["kind"] == "decoded-per-frame-420-mse"
            and pixels["framesCompared"] == plan["encodedFrameCount"]
            and pixels["maximumAllowedMse"] == WEB_MSE_CAP
            and mse_ok(pixels["maxDecodedMse"]), "observation mobile codec verification mismatch")
    rows = proof["decodedSamples"]
    require(len(rows) == len(plan["sampledSequence"]), "incomplete observation decoded samples")
    for sample, step in zip(rows, plan["sampledSequence"]):
        require(sample["step"] == step["step"] and sample["sourceFrame"] == step["sourceFrame"]
                and sample["outputFrameRange"] == [step["startFrame"], step["endFrame"]]
                and isinstance(sample["decodedYuvSha256"], str) and HEX.fullmatch(sample["decodedYuvSha256"])
                and mse_ok(sample["maxDecodedMse"]),
                "observation sample binding differs")
    require(pixels["maxDecodedMse"] == {k: max(s["maxDecodedMse"][k] for s in rows) for k in pixels["maxDecodedMse"]},
            "observation pixel maxima mismatch")
    return {"mirror": directory / output["file"], "plan": plan,
            "out": f"arachne/full/{row['scene']}-{row['format']}-observation.mp4",
            "receipt": directory / "receipt.json",
            "receiptOut": f"arachne/full/{row['scene']}-{row['format']}-observation.json"}


def valid_cover(path, record):
    """The publisher verifies actual frame zero; Pages verifies its exact bytes and extent."""
    if not valid_file(path, record):
        return False
    with path.open("rb") as stream:
        header = stream.read(24)
    return (len(header) == 24 and header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
            and struct.unpack(">II", header[16:24]) == (record["width"], record["height"]))


def stage_cover(row, folder):
    record = row["cover"]
    target = folder / record["file"]
    if valid_cover(target, record):
        return
    url = f"{GITHUB}/releases/download/{row['tag']}/{record['file']}"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            n = 0
            with open_public(url) as resp:
                while chunk := resp.read(1 << 20):
                    n += len(chunk)
                    require(n <= record["bytes"], "cover exceeds declared size")
                    tmp.write(chunk)
            tmp.flush()
            require(valid_cover(temp, record), "cover bytes or PNG extent mismatch")
        except BaseException:
            tmp.close()
            temp.unlink(missing_ok=True)
            raise
    temp.replace(target)


def stage(root, assets_dir, *, layout_observation=False):
    works = load(Path(root) / BASE / "catalog.json")["works"]
    rows = read_index(root, works)
    remaining = MAX_MIRROR_BYTES
    observation_remaining = MAX_LAYOUT_OBSERVATION_BYTES
    for row in sorted(rows, key=lambda r: (r["scene"], r["format"])):
        folder = Path(assets_dir) / row["tag"]
        require(folder.resolve().is_relative_to(Path(assets_dir).resolve()) and not folder.is_symlink(), "escaping release cache directory")
        folder.mkdir(parents=True, exist_ok=True)
        proof = folder / "arachne-public-release.json"
        # Cached receipt must never substitute for a fresh public release check.
        proof.unlink(missing_ok=True)
        try:
            with open_public(f"https://api.github.com/repos/{REPO}/releases/tags/{row['tag']}") as resp:
                release = json.load(resp)
            receipt = validate_public(row, release)
        except (OSError, URLError, ValueError) as exc:
            print(f"Arachne {row['scene']} {row['format']}: release not verified; hidden ({error_kind(exc)})")
            continue
        # A production cover is not optional. Never advertise a new directed
        # Release with an unrelated archival image when its frame zero is absent.
        if "cover" in row:
            try:
                stage_cover(row, folder)
            except (OSError, URLError, ValueError) as exc:
                print(f"Arachne {row['scene']} {row['format']}: frame-zero cover unavailable; hidden ({error_kind(exc)})")
                continue
        vid, expected = folder / row["video"]["file"], row["video"]
        mirror_ready = False
        if expected["bytes"] <= remaining:
            try:
                if not valid_file(vid, expected):
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                        temp = Path(tmp.name)
                        try:
                            n = 0
                            with open_public(receipt["download"]) as resp:
                                while chunk := resp.read(1 << 20):
                                    n += len(chunk)
                                    require(n <= expected["bytes"], "mirror exceeds declared byte count")
                                    tmp.write(chunk)
                            tmp.flush()
                            require(valid_file(temp, expected), "mirror SHA/size differs")
                        except BaseException:
                            tmp.close()
                            temp.unlink(missing_ok=True)
                            raise
                    temp.replace(vid)
                remaining -= expected["bytes"]
                mirror_ready = True
            except (OSError, URLError, ValueError) as exc:
                vid.unlink(missing_ok=True)
                print(f"Arachne {row['scene']} {row['format']}: no local mirror; download retained ({error_kind(exc)})")
        elif vid.exists():
            vid.unlink()
        if mirror_ready:
            try:
                timeline = stage_navigation(row, release, folder)
                receipt["navigationManifestSha256"] = row["manifestSHA256"]
                receipt["navigationStepsSha256"] = timeline["stepsSha256"]
                if (layout_observation and observation_remaining > 0
                        and row.get("timingSchema", releases_index.FIXED_MERGED) == releases_index.FIXED_MERGED):
                    try:
                        derived = stage_layout_observation(row, folder, observation_remaining)
                        receipt["layoutObservation"] = derived
                        observation_remaining -= derived["video"]["bytes"]
                        print(f"Arachne {row['scene']} {row['format']}: verified layout observation ready")
                    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, subprocess.SubprocessError) as exc:
                        print(f"Arachne {row['scene']} {row['format']}: layout observation unavailable ({error_kind(exc)})")

            except (OSError, URLError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
                # No navigation receipt this run: stale cached metadata is not advertised.
                print(f"Arachne {row['scene']} {row['format']}: chapter navigation unavailable ({error_kind(exc)})")
        proof.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")


def valid_file(path, record):
    return path.is_file() and not path.is_symlink() and path.stat().st_size == record["bytes"] and file_hash(path) == record["sha256"]


def inspect(root, works, assets_dir):
    """Local pure read: only fresh staged public receipts may enable a link."""
    result = {w["id"]: [] for w in works}
    for row in read_index(root, works):
        if assets_dir is None:
            continue
        folder = Path(assets_dir) / row["tag"]
        if folder.is_symlink() or not folder.resolve().is_relative_to(Path(assets_dir).resolve()):
            continue
        proof = folder / "arachne-public-release.json"
        if not proof.is_file() or proof.is_symlink():
            continue
        try:
            receipt = load(proof)
        except (OSError, ValueError):
            continue
        if not isinstance(receipt, dict):
            continue
        download = f"{GITHUB}/releases/download/{row['tag']}/{row['video']['file']}"
        if (receipt.get("rowSha256") != row_hash(row) or receipt.get("public") is not True
                or receipt.get("videoSha256") != row["video"]["sha256"]
                or receipt.get("videoBytes") != row["video"]["bytes"] or receipt.get("download") != download
                or type(receipt.get("releaseId")) is not int or receipt["releaseId"] <= 0
                or row.get("releaseId", receipt["releaseId"]) != receipt["releaseId"]):
            continue
        cover = None
        if "cover" in row:
            record = row["cover"]
            target = folder / record["file"]
            if (receipt.get("coverSha256") != record["sha256"] or receipt.get("coverBytes") != record["bytes"]
                    or receipt.get("productionProofSHA256") != row["productionProofSHA256"]
                    or not valid_cover(target, record)):
                continue
            cover = target
        vid = folder / row["video"]["file"]
        mirror = vid if valid_file(vid, row["video"]) else None
        timeline = None
        if mirror is not None and receipt.get("navigationManifestSha256") == row.get("manifestSHA256") and row.get("manifestSHA256"):
            try:
                candidate = arachne_full_player.navigation(row, folder / "frame-manifest.json", folder / "steps.json")
                if candidate["stepsSha256"] == receipt.get("navigationStepsSha256"):
                    timeline = candidate
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                pass
        observation = None
        if (timeline is not None and receipt.get("layoutObservation") is not None
                and row.get("timingSchema", releases_index.FIXED_MERGED) == releases_index.FIXED_MERGED):
            try:
                observation = inspect_layout_observation(row, folder, receipt["layoutObservation"])
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                pass
        result[row["scene"]].append({"row": row, "download": download, "mirror": mirror, "navigation": timeline,
                                    "observation": observation,
                                    "out": f"arachne/full/{row['scene']}-{row['format']}.mp4",
                                    **({"cover": cover, "coverOut": f"arachne/full/{row['scene']}-{row['format']}-cover-frame0.png"}
                                       if cover is not None else {})})
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--assets-dir", required=True, type=Path)
    p.add_argument("--layout-observation", action="store_true", help="derive verified bounded chapter previews")
    a = p.parse_args()
    stage(a.root, a.assets_dir, layout_observation=a.layout_observation)
