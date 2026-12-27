"""Recover the reviewed quarry draft's intact intro, without publishing or changing that draft."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import course_artifacts as ca
import releases_index as ri
from migrate_artifact_releases import REPO, meta, release_assets, match, require, verify_public
from engine.procedural_contract import load_bound
from scripts.attach_procedural_intro import hashes, probe
from tools.make_course_cover import make_cover, CONTAIN
from tools.build_procedural_player import build_player

# Pinned by the existing GitHub draft's actual asset digests; not a publish registry.
# The historical poster was intentionally cropped and is never used as the new cover.
DRAFT_TAG = "course-quarry-procedural-V2"
DRAFT_HASHES = {
    "index.html": "7d0267c5f7acb1878b7438cb5e34075b249757a95c238bbf7cf7dd2c643648b5",
    "intro-binding.json": "1d649cd427d31dd3f7f9e5967402b9436e736c67acb452468ea258127e9672ea",
    "lesson-geometry.mp4": "a0764c4d814fd4ac61b795654a5e82c58ec7dd682dfa3a6ddff5ef14745ecd0f",
    "lesson-intro.mp4": "5aa2a6c25952e80893a8f110dbe4a5f5da5dcf72db2be68be02dab4581b0aeee",
    "lesson.mp4": "7d8756a8b921df7b8c849a79f3a73ef03db27cc8f40d7d13ad0caf5c1f50ae8f",
    "poster.webp": "ec4a40d308ace57452158535e4f24389df921ed8df33dc78bc3f3578fb660d5f",
    "poster.webp.json": "9c797ee37b350866f4c23fdfa1aaa7dfe079e5a22decb3f13bc932cf569a907b",
    "source-evidence.zip": "28b0ff33f80e2fa2e28840437a5181e1b400927496254a9ec333e32d6c38d944",
}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify_draft(draft, old, root):
    require(set(DRAFT_HASHES) == {p.name for p in draft.iterdir()}, "unexpected draft asset inventory")
    for name, digest in DRAFT_HASHES.items():
        path = draft / name
        require(path.is_file() and not path.is_symlink() and meta(path)["sha256"] == digest,
                f"draft asset digest mismatch: {name}")
    for name in ("lesson.mp4", "lesson-geometry.mp4"):
        require(meta(draft / name) == old["assets"][name], "draft differs from the original registered movie")
    cid = old["course"]
    source = root / "courses" / cid / f"{cid}.json"
    require(meta(source)["sha256"] == old["course_sha256"], "course source changed")
    bound = load_bound(source, media_path=draft / "lesson.mp4", require_media=True)
    course = bound["course"]
    evidence_names = [source.relative_to(root).as_posix()]
    evidence_names += [course["evidence"][role]["file"] for role in ("script", "events", "timeline")]
    with zipfile.ZipFile(draft / "source-evidence.zip") as archive:
        require(len(archive.namelist()) == len(set(archive.namelist())), "duplicate source evidence")
        for name in evidence_names:
            require(archive.read(name) == (root / name).read_bytes(), f"historical source differs: {name}")
        require(archive.read("intro-binding.json") == (draft / "intro-binding.json").read_bytes(),
                "historical intro binding differs")
    binding = json.loads((draft / "intro-binding.json").read_text(encoding="utf-8"))
    lead, fps, body = 90, course["film"]["fps"], course["film"]["frames"]
    require(binding["schema"] == "bams-procedural-intro-v1" and binding["status"] == "passed"
            and binding["leadFrames"] == lead and binding["fps"] == fps
            and binding["geometryFrames"] == body and binding["totalFrames"] == body + lead
            and binding["geometrySha256"] == meta(draft / "lesson-geometry.mp4")["sha256"]
            and binding["videoSha256"] == meta(draft / "lesson-intro.mp4")["sha256"]
            and binding["videoBytes"] == meta(draft / "lesson-intro.mp4")["size"], "historical binding mismatch")
    original = probe(draft / "lesson-geometry.mp4")
    attached = probe(draft / "lesson-intro.mp4")
    for field in ("codec_name", "width", "height", "pix_fmt", "avg_frame_rate", "time_base"):
        require(original[field] == attached[field], f"intro/geometry stream mismatch: {field}")
    require(int(original["nb_frames"]) == body and int(attached["nb_frames"]) == lead + body,
            "historical frame count differs")
    # Independent fresh decode: no assertion about the missing original standalone
    # intro clip, only the exact prefix recovered and the unchanged original body.
    a, b = hashes(draft / "lesson-intro.mp4"), hashes(draft / "lesson-geometry.mp4")
    require(len(a) == lead + body and len(b) == body and a[lead:] == b,
            "recovered intro does not preserve every original geometry frame")
    return source, binding, {
        "schema": "bams-procedural-intro-recovery-v1",
        "historicalDraftTag": DRAFT_TAG,
        "originalReleaseTag": old["source"]["tag"],
        "draftAssets": {n: meta(draft / n) for n in sorted(DRAFT_HASHES)},
        "courseSha256": old["course_sha256"],
        "fps": fps, "leadFrames": lead, "bodyFrames": body, "totalFrames": len(a),
        "geometryFramesIdentical": len(b),
        "decodedBodySha256": hashlib.sha256(("\n".join(b) + "\n").encode("ascii")).hexdigest(),
        "decodedLeadSha256": hashlib.sha256(("\n".join(a[:lead]) + "\n").encode("ascii")).hexdigest(),
        "introClaim": "historical title prefix preserved; no new geometry rendering or verified standalone intro clip",
    }


def prepare(old_tag, version, draft, folder, *, root=ROOT, check=False):
    root, draft, folder = Path(root), Path(draft), Path(folder)
    idx = ri.load_index(root / ri.INDEX)
    rows = [r for r in idx["artifacts"] if r["source"].get("tag") == old_tag]
    require(len(rows) == 1 and old_tag == "course-quarry-procedural-V1", "expected the reviewed quarry V1")
    old = rows[0]
    cid = old["course"]
    require(ri.VERSION.fullmatch(version) and ri.version_key(version) > ri.version_key("V2"),
            "the historical V2 draft must remain untouched")
    require(not any(r["course"] == cid and r["version"] != version
                    and ri.version_key(r["version"]) > ri.version_key(old["version"])
                    for r in idx["artifacts"]), "refuse to supersede a different current release")
    verify_public(old)
    source, binding, recovery = verify_draft(draft, old, root)
    tag = ri.tag_name(cid, version)
    with tempfile.TemporaryDirectory(prefix="quarry-recovery-") as tmp:
        work = Path(tmp)
        cover = (folder if check else work) / "poster.webp"
        proof = make_cover(draft / "lesson-intro.mp4", cover, course=cid, release=version,
                           source_video_sha256=binding["videoSha256"], frame=0, check=check, resize=CONTAIN)
        built = work / "bundle"
        info = json.loads((source.parent / "catalog-entry.json").read_text(encoding="utf-8"))
        report = build_player(source, built, media_path=draft / "lesson.mp4",
                              geometry_path=draft / "lesson-geometry.mp4", poster_path=cover,
                              poster_binding=meta(cover), intro_path=draft / "lesson-intro.mp4",
                              intro_binding={**meta(draft / "lesson-intro.mp4"), "source_sha256": binding["geometrySha256"]},
                              intro_frames=binding["leadFrames"], display_title=info["display"],
                              display_subtitle=info.get("subtitle"),
                              course_index_href="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/index.html",
                              source_repo_href=f"https://github.com/{REPO}/tree/master/courses/{cid}",
                              release_href=f"https://github.com/{REPO}/releases/tag/{tag}")
        require(report["intro"]["metricsVerified"] and report["geometry_metrics_verified"], "player media verification failed")
        shutil.copyfile(cover.with_suffix(cover.suffix + ".json"), built / "poster.webp.json")
        for name in ("intro-binding.json", "source-evidence.zip"):
            shutil.copyfile(draft / name, built / name)
        write_json(built / "recovery.json", recovery)
        viewer = dict(html="index.html", video="lesson.mp4", geometry="lesson-geometry.mp4",
                      intro="lesson-intro.mp4", poster="poster.webp")
        assets = {p.name: meta(p) for p in sorted(built.iterdir())}
        for name in ("lesson.mp4", "lesson-geometry.mp4", "lesson-intro.mp4", "source-evidence.zip"):
            require(assets[name] == meta(draft / name), f"recovered media changed: {name}")
        entry = dict(course=cid, version=version, source=dict(kind="github-release", repo=REPO, tag=tag),
                     assets=assets, viewer=viewer, attachments=sorted(set(assets) - set(viewer.values())),
                     publication_kind="procedural", course_sha256=old["course_sha256"],
                     intro_frames=binding["leadFrames"], intro_source_sha256=binding["geometrySha256"],
                     cover_provenance=proof)
        ca.validate_manifest({"schema": 1, "artifacts": [entry]})
        for row in idx["artifacts"]:
            if row["course"] == cid and row["version"] == version:
                require(row == entry, "existing version is immutable")
        if check:
            require(set(assets) == {p.name for p in folder.iterdir()}
                    and all(not p.is_symlink() and p.is_file() and meta(p) == assets[p.name]
                            for p in folder.iterdir()), "frozen recovery package differs from regenerated evidence")
        else:
            shutil.copytree(built, folder)
    return entry


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_tag")
    p.add_argument("version")
    p.add_argument("draft", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-release", type=Path)
    a = p.parse_args()
    entry = prepare(a.old_tag, a.version, a.draft, a.folder, check=a.check)
    if a.check:
        require(json.loads(a.entry.read_text(encoding="utf-8")) == entry, "frozen registry entry differs")
    else:
        write_json(a.entry, entry)
    if a.check_release:
        remote = release_assets(json.loads(a.check_release.read_text(encoding="utf-8")), entry["source"]["tag"])
        require(set(remote) == set(entry["assets"]) and all(match(remote[n], m) for n, m in entry["assets"].items()),
                "Release asset set or digest mismatch; never clobber")
    print(entry["source"]["tag"], "historical intro and every original body frame verified", len(entry["assets"]))


if __name__ == "__main__":
    main()
