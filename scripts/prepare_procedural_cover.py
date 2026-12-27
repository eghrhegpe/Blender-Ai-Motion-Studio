"""Create a new procedural Release using an unchanged verified movie's final frame."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import course_artifacts as ca
import releases_index as ri
from migrate_artifact_releases import REPO, download, match, meta, release_assets, require, verify_public
from engine.procedural_contract import load_bound
from tools.make_course_cover import make_cover, decode_frame
from PIL import Image


def prepare(old_tag, version, folder, *, root=ROOT, check=False):
    root, folder = Path(root), Path(folder)
    idx = ri.load_index(root / ri.INDEX)
    old_rows = [r for r in idx["artifacts"] if r["source"].get("tag") == old_tag]
    require(len(old_rows) == 1, "old tag must uniquely identify a registered Release")
    old = old_rows[0]
    cid = old["course"]
    require(ri.VERSION.fullmatch(version) and ri.version_key(version) > ri.version_key(old["version"]),
            "new version must be higher than original")
    tag = ri.tag_name(cid, version)
    require(old.get("publication_kind") == "procedural" and not old.get("kind")
            and "poster" not in old["viewer"] and "intro" not in old["viewer"],
            "only existing procedural packages without a poster/intro are eligible")
    require(not any(r["course"] == cid and r["version"] != version
                    and ri.version_key(r["version"]) > ri.version_key(old["version"])
                    for r in idx["artifacts"]), "old tag is no longer the latest source version")
    source = root / "courses" / cid / f"{cid}.json"
    require(meta(source)["sha256"] == old["course_sha256"], "course changed: rebuild required")
    course = json.loads(source.read_text(encoding="utf-8"))
    require(course["kind"] == "procedural", "wrong course kind")
    verify_public(old)
    if not check:
        folder.mkdir(parents=True, exist_ok=False)
        for name in old["assets"]:
            (folder / name).write_bytes(download(old_tag, name))
    for name, expected in old["assets"].items():
        path = folder / name
        require(path.is_file() and not path.is_symlink() and meta(path) == expected,
                f"{name}: original asset checksum mismatch")
    video = folder / old["viewer"]["video"]
    load_bound(source, media_path=video, require_media=True)
    frame = course["film"]["frames"] - 1
    img, side = folder / "completion-frame.webp", folder / "completion-frame.webp.json"
    require(img.name not in old["assets"] and side.name not in old["assets"], "poster file collision")
    if not check:
        proof = make_cover(video, img, course=cid, release=version,
                           source_video_sha256=meta(video)["sha256"], frame=frame)
        proof["frame_role"] = "completion"
        side.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    proof = json.loads(side.read_text(encoding="utf-8"))
    raw = decode_frame(video, frame).tobytes()
    with Image.open(img) as im:
        require(im.size == (1200, 675) and im.convert("RGB").tobytes() == raw,
                "poster differs from selected final frame")
    expected_proof = dict(schema="bams-film-frame-cover-v1", course=cid, release=version,
                          sourceVideoSha256=meta(video)["sha256"], frame=frame, width=1200, height=675,
                          resize="Pillow LANCZOS, RGB, 16:9 full-frame", coverSha256=meta(img)["sha256"],
                          pixelSha256=hashlib.sha256(raw).hexdigest(), frame_role="completion")
    require(proof == expected_proof, "poster provenance mismatch")
    new = copy.deepcopy(old)
    new.update(version=version, source=dict(kind="github-release", repo=REPO, tag=tag),
               cover_provenance=proof)
    new["viewer"]["poster"] = img.name
    new.setdefault("attachments", []).append(side.name)
    new["assets"].update({img.name: meta(img), side.name: meta(side)})
    require(set(new["assets"]) == {p.name for p in folder.iterdir()}
            and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),
            "package asset inventory mismatch")
    ca.validate_manifest({"schema": 1, "artifacts": [new]})
    for row in idx["artifacts"]:
        if row["course"] == cid and row["version"] == version:
            require(row == new, "existing version is immutable")
    return new


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_tag")
    p.add_argument("version")
    p.add_argument("folder", type=Path)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-release", type=Path)
    a = p.parse_args()
    entry = prepare(a.old_tag, a.version, a.folder, check=a.check)
    if a.check:
        require(json.loads(a.entry.read_text(encoding="utf-8")) == entry,
                "frozen entry differs from recomputed package")
    else:
        a.entry.write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if a.check_release:
        remote = release_assets(json.loads(a.check_release.read_text(encoding="utf-8")), entry["source"]["tag"])
        require(set(remote) == set(entry["assets"]) and all(match(remote[n], m) for n, m in entry["assets"].items()),
                "Release file set or digest mismatch; never clobber")
    print(entry["source"]["tag"], entry["cover_provenance"]["frame"], len(entry["assets"]))


if __name__ == "__main__":
    main()
