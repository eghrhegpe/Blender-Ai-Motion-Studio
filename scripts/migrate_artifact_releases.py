#!/usr/bin/env python3
"""One-time, additive migration from historical branch transport to one Release index.

No rebuild, no asset clobber, no deleting tags or branch history. Existing matching
published Releases are adopted. The separate switch command requires a verified
receipt and fresh master index; use only after the old production batch concludes.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import course_artifacts as ca
import releases_index as ri
import arachne_release_index as full
from engine.procedural_contract import load_bound

REPO = "eghrhegpe/Blender-Ai-Motion-Studio"
REF = "refs/remotes/origin/ci-artifacts"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
EXTRAS = {"final.arcd", "final.glb", "hem-section-proof.png", "hero.png",
          "section-proof.png", "bridge-bottom.png", "pleat-proof.png", "topology-proof.png"}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=120)


def meta(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}


def api(tag):
    headers = {"Accept": "application/vnd.github+json", "User-Agent":"BAMS-migration"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def download(tag, name):
    req = urllib.request.Request(f"https://github.com/{REPO}/releases/download/{tag}/{name}",
                                 headers={"User-Agent":"BAMS-migration"})
    with urllib.request.urlopen(req, timeout=120) as response:
        return response.read()


def release_assets(release, tag):
    require(isinstance(release, dict) and release.get("tag_name") == tag
            and type(release.get("draft")) is bool and isinstance(release.get("assets"), list),
            f"{tag}: invalid release response")
    by_name = {}
    for a in release["assets"]:
        require(isinstance(a, dict) and isinstance(a.get("name"), str)
                and a["name"] not in by_name, f"{tag}: duplicate/invalid asset response")
        by_name[a["name"]] = a
    return by_name


def match(asset, expected):
    return (asset.get("state") == "uploaded" and asset.get("size") == expected["size"]
            and asset.get("digest") == "sha256:" + expected["sha256"])


def verify_public(entry, release=None):
    tag = entry["source"]["tag"]
    if release is None:
        release = api(tag)
    require(release is not None and release.get("draft") is False, f"{tag}: not a public release")
    assets = release_assets(release, tag)
    for name, expected in entry["assets"].items():
        require(name in assets and match(assets[name], expected), f"{tag}/{name}: release SHA/size mismatch")
    return release["id"]


def zip_sources(root, cid, target):
    files = sorted((root / "courses" / cid).rglob("*"))
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in files:
            if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                # Everything here is the already-public course directory.
                info = zipfile.ZipInfo(p.relative_to(root).as_posix(), (1980,1,1,0,0,0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())


def add_attachment(entry, name, path):
    data=meta(path)
    if name in entry["assets"]:
        require(entry["assets"][name]==data, f"{name}: existing attachment identity differs")
        return
    entry["assets"][name] = data
    entry.setdefault("attachments", []).append(name)


def prepare_entry(root, original, branch, out):
    from tools.make_course_cover import make_cover
    entry = copy.deepcopy(original)
    cid, version = entry["course"], entry["version"]
    tag = ri.tag_name(cid, version)
    out.mkdir(parents=True, exist_ok=False)
    source = entry["source"]
    require(source["kind"] == "github-release", f"{tag}: publish historical bytes to the single GitHub Release first")
    # Only immutable, verified bytes may enter a Release.
    for name, expected in original["assets"].items():
        require(SAFE_NAME.fullmatch(name), f"{tag}: unsafe asset name")
        require(source["repo"] == REPO and source["tag"] == tag, f"{tag}: wrong public source")
        raw = download(tag, name)
        (out/name).write_bytes(raw)
        require(meta(out/name) == expected, f"{tag}/{name}: original digest mismatch")
    entry["source"] = {"kind":"github-release", "repo":REPO, "tag":tag}
    course_file = root / "courses" / cid / f"{cid}.json"
    course = json.loads(course_file.read_text(encoding="utf-8"))
    # Historical viewer-only Goblet is not presented as a new editable Blender build.
    if course.get("kind") != "procedural":
        entry["publication_kind"] = "archived-viewer-only"
        return entry
    bound = load_bound(course_file, media_path=out/entry["viewer"]["video"], require_media=True)
    entry["course_sha256"] = meta(course_file)["sha256"]
    event_data = json.loads((course_file.parent / "events.json").read_text(encoding="utf-8"))
    native = event_data.get("nativeEvidence", {}) if isinstance(event_data, dict) else {}
    entry["publication_kind"] = "procedural"
    # N26 already has a proven title frame. The remaining native courses can
    # deliver a genuine completion frame now; it is not a claimed title opener.
    if cid.startswith("n") and entry.get("cover_provenance") and entry["cover_provenance"].get("frame_role","intro") == "intro":
        cover = entry["cover_provenance"]
        name = entry["viewer"]["poster"]
        sidecar = out/(name+".json")
        if name+".json" not in entry["assets"]:
            sidecar.write_text(json.dumps(cover,ensure_ascii=False,indent=2)+"\n")
            add_attachment(entry,name+".json",sidecar)
        make_cover(out/entry["viewer"]["intro"],out/name,course=cid,release=version,
                   source_video_sha256=cover["sourceVideoSha256"],frame=cover["frame"],check=True)
    if cid.startswith("n") and not entry.get("cover_provenance"):
        previous = entry["viewer"].get("poster")
        if previous:
            entry["viewer"].pop("poster")
            entry["assets"].pop(previous)
            # The existing historical Release thumbnail stays untouched; it is no longer active.
            (out/previous).unlink()
        filename = "completion-frame.webp"
        proof = make_cover(out/entry["viewer"]["video"], out/filename, course=cid, release=version,
                           source_video_sha256=entry["assets"][entry["viewer"]["video"]]["sha256"],
                           frame=course["film"]["frames"]-1)
        proof["frame_role"] = "completion"
        (out/(filename+".json")).write_text(json.dumps(proof,ensure_ascii=False,indent=2)+"\n")
        entry["viewer"]["poster"] = filename
        entry["assets"][filename] = meta(out/filename)
        entry["cover_provenance"] = proof
        add_attachment(entry, filename+".json", out/(filename+".json"))
    if cid.startswith("n"):
        # Original public native engineering assets, when present and bound.
        branch_names = set(git(root, "ls-tree", "--name-only", f"{branch}:{tag}").decode().splitlines())
        for name in sorted(branch_names & EXTRAS):
            raw = git(root, "show", f"{branch}:{tag}/{name}")
            (out/name).write_bytes(raw)
            if name == "final.arcd":
                expected = native.get("archiveSha256") or event_data.get("sourceArchiveSha256")
                require(expected and meta(out/name)["sha256"] == expected, f"{tag}: native archive mismatch")
            if name == "final.glb":
                expected = native.get("registeredGlbSha256")
                require(expected and meta(out/name)["sha256"] == expected, f"{tag}: GLB mismatch")
            add_attachment(entry, name, out/name)
        zip_sources(root,cid,out/"source-evidence.zip")
        add_attachment(entry,"source-evidence.zip",out/"source-evidence.zip")
        entry["native_archive_in_release"] = "final.arcd" in entry["assets"]
    return entry


def publish(root, entry, folder, execute, commit):
    tag = entry["source"]["tag"]
    release = api(tag)
    require(release is not None and release.get("draft") is False,
            f"{tag}: expected an existing public Release; migration never creates or publishes a new release")
    present = release_assets(release,tag)
    missing=[]
    for name, expected in entry["assets"].items():
        if name in present:
            require(match(present[name],expected),f"{tag}/{name}: existing asset differs; never clobber")
        else:
            require((folder/name).is_file() and meta(folder/name)==expected, f"{tag}/{name}: missing verified local bytes")
            missing.append(str(folder/name))
    if execute and missing:
        subprocess.run(["gh","release","upload",tag,*missing,"--repo",REPO],check=True,timeout=300)
    if execute:
        release=api(tag)
        require(release is not None, f"{tag}: release disappeared")
        actual=release_assets(release,tag)
        for name, expected in entry["assets"].items():
            require(name in actual and match(actual[name],expected), f"{tag}/{name}: uploaded digest mismatch")
        rid=verify_public(entry)
        return {"tag":tag,"action":"verified public","releaseId":rid,"assets":len(entry["assets"])}
    return {"tag":tag,"action":"reuse + add missing verified assets","missing":len(missing),"assets":len(entry["assets"])}


def gallery_legacy(root):
    path = root / full.INDEX
    return full.load(path) if path.is_file() else None


def verify_gallery(root, rows):
    if not rows:
        return
    works = full.load(root / full.BASE / "catalog.json")["works"]
    require(full.validate_rows(root, works, rows) == rows, "gallery source changed; preserve old registry")
    for row in rows:
        release = api(row["tag"])
        require(release is not None, f"{row['tag']}: existing gallery Release missing")
        full.validate_public(row, release)
        assets = release_assets(release, row["tag"])
        for key, name in (("manifestSHA256","frame-manifest.json"),("checksumManifestSHA256","SHA256SUMS")):
            if key in row:
                require(name in assets and assets[name].get("state")=="uploaded"
                        and assets[name].get("digest")=="sha256:"+row[key], f"{row['tag']}: {name} mismatch")


def register_gallery(root, row, *, expected_previous_tag=None):
    """Register an already-published, source-bound gallery film without another index."""
    root = Path(root)
    verify_gallery(root, [row])
    index = ri.load_index(root/ri.INDEX)
    require("arachne_full" in index and not (root/full.INDEX).exists(), "gallery cutover required")
    for i, old in enumerate(index["arachne_full"]):
        if (old["scene"],old["format"]) == (row.get("scene"),row.get("format")):
            if old == row:
                return
            # Compare-and-swap only the single current pointer. Existing Release
            # assets and tags remain immutable and independently downloadable.
            ri.require_gallery_previous(index,row["scene"],row["format"],expected_previous_tag)
            require(row["tag"] != old["tag"], "existing gallery Release tag cannot be overwritten")
            index["arachne_full"][i] = row
            break
    else:
        require(expected_previous_tag is None, "expected previous gallery Release not registered")
        index["arachne_full"].append(row)
    index["arachne_full"].sort(key=lambda r:(r["scene"],r["format"]))
    ri.write_index(root/ri.INDEX,index)


def migrate(root, out, execute=False):
    root,out=Path(root).resolve(),Path(out).resolve()
    legacy=ca.load_manifest(root/ca.INDEX)
    old_gallery=gallery_legacy(root)
    if old_gallery is not None:
        require(old_gallery.get("schema")==1 and isinstance(old_gallery.get("releases"),list), "invalid legacy gallery")
    gallery=old_gallery["releases"] if old_gallery is not None else []
    verify_gallery(root,gallery)
    commit=git(root,"rev-parse","HEAD").decode().strip()
    branch=git(root,"rev-parse",REF).decode().strip()
    out.mkdir(parents=True,exist_ok=False)
    entries=[];actions=[]
    for original in legacy["artifacts"]:
        tag=ri.tag_name(original["course"],original["version"])
        folder=out/tag
        entry=prepare_entry(root,original,branch,folder)
        ca.validate_manifest({"schema":1,"artifacts":[entry]})
        # Preflight the entire batch before making any Release changes.
        actions.append(publish(root,entry,folder,False,commit)); entries.append(entry)
    if execute:
        actions = [publish(root,entry,out/entry["source"]["tag"],True,commit) for entry in entries]
    receipt={"schema":1,"source_commit":commit,"legacy_branch_commit":branch,
             "legacy":legacy,"artifacts":entries,"gallery_legacy":old_gallery,"arachne_full":gallery,"actions":actions,"executed":execute}
    (out/"migration.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n")
    return receipt


def cutover(root, receipt_file):
    root=Path(root)
    receipt=json.loads(Path(receipt_file).read_text())
    require(receipt.get("executed") is True,"dry-run cannot switch the public registry")
    old=ca.load_manifest(root/ca.INDEX)
    require(old == receipt["legacy"],"legacy registry changed during migration; do not overwrite")
    require(gallery_legacy(root)==receipt["gallery_legacy"],"gallery registry changed during migration")
    verify_gallery(root,receipt["arachne_full"])
    rows=receipt["artifacts"]
    for entry in rows:
        verify_public(entry)
        if entry.get("publication_kind")=="procedural":
            cid=entry["course"]; require(meta(root/"courses"/cid/f"{cid}.json")["sha256"]==entry["course_sha256"],
                                       f"{cid}: course source changed after migration")
    index=ri.load_index(root/ri.INDEX)
    require("artifacts" not in index and "arachne_full" not in index,"canonical registry was already switched; inspect instead")
    index["artifacts"]=rows
    index["arachne_full"]=receipt["arachne_full"]
    ri.write_index(root/ri.INDEX,index)
    site=root/"site.json"; config=json.loads(site.read_text());config["artifacts_index"]=ri.INDEX
    site.write_text(json.dumps(config,ensure_ascii=False,indent=2)+"\n")
    # Only the obsolete registry is retired; no historical branch, media or tag is deleted.
    (root/ca.INDEX).unlink()
    (root/full.INDEX).unlink(missing_ok=True)


def register_existing(root, entry):
    """Register a verified procedural or source-only Release into the sole index, never overwrite."""
    root = Path(root)
    ca.validate_manifest({"schema":1,"artifacts":[entry]})
    require(entry["source"]["kind"]=="github-release" and entry["source"]["repo"]==REPO,
            "only published GitHub Release assets can be registered")
    verify_public(entry)
    cid,version=entry["course"],entry["version"]
    if entry.get("kind") == ca.SOURCE_VIEWER_KIND:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ca.mirrored_names(entry):
                path = folder / name
                path.write_bytes(download(entry["source"]["tag"], name))
                require(meta(path) == entry["assets"][name], f"{name}: downloaded asset hash mismatch")
            ca.verify_source_package(root, entry, folder)
    else:
        source=root/"courses"/cid/f"{cid}.json"
        course=json.loads(source.read_text(encoding="utf-8"))
        require(course.get("kind")=="procedural" and entry.get("course_sha256")==meta(source)["sha256"],
                "registry entry must bind the actual procedural course source")
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for name in set(entry["viewer"].values()):
                path=folder/name
                path.write_bytes(download(entry["source"]["tag"],name))
                require(meta(path)==entry["assets"][name],f"{name}: downloaded asset hash mismatch")
            load_bound(source,media_path=folder/entry["viewer"]["video"],require_media=True)
            if "poster" in entry["viewer"]:
                from tools.make_course_cover import decode_frame
                from PIL import Image
                proof=entry.get("cover_provenance")
                require(isinstance(proof,dict),"public poster must be a proven film frame")
                sidecar = entry["viewer"]["poster"] + ".json"
                if sidecar in entry["assets"]:
                    side = folder/sidecar
                    side.write_bytes(download(entry["source"]["tag"], sidecar))
                    require(meta(side)==entry["assets"][sidecar] and json.loads(side.read_text())==proof,
                            "public poster sidecar disagrees with registry proof")
                role="video" if proof.get("frame_role")=="completion" else "intro"
                expected=decode_frame(folder/entry["viewer"][role],proof["frame"],resize=proof["resize"]).tobytes()
                with Image.open(folder/entry["viewer"]["poster"]) as poster:
                    require(poster.size==(1200,675) and poster.convert("RGB").tobytes()==expected
                            and hashlib.sha256(expected).hexdigest()==proof["pixelSha256"],"poster pixels differ from film")
            if "native-presentation-evidence.zip" in entry["assets"]:
                # New native archive presentations retain the actual 72-frame source
                # intro, not merely a duration assertion. Re-read the public assets
                # and verify every decoded intro/body frame before registry mutation.
                from prepare_native_archive_release import verify_sequence
                require(entry.get("native_archive_in_release") is True
                        and entry.get("intro_frames")==72
                        and "intro-binding.json" in entry["assets"]
                        and {"intro","geometry"} <= set(entry["viewer"]),
                        "native presentation missing source-bound three-cut proof")
                for name in ("native-presentation-evidence.zip","intro-binding.json"):
                    path=folder/name
                    path.write_bytes(download(entry["source"]["tag"],name))
                    require(meta(path)==entry["assets"][name],f"{name}: public evidence digest mismatch")
                binding=json.loads((folder/"intro-binding.json").read_bytes())
                with zipfile.ZipFile(folder/"native-presentation-evidence.zip") as evidence:
                    members=evidence.namelist()
                    required_members={"hero-intro/intro.mp4","intro-combined/intro-binding.json"}
                    require(len(members)==len(set(members)) and required_members<=set(members),
                            "native presentation evidence missing/duplicate")
                    require(evidence.read("intro-combined/intro-binding.json")==
                            (folder/"intro-binding.json").read_bytes(), "native binding evidence mismatch")
                    # Never extract arbitrary archive paths.
                    lead=folder/"retained-native-intro.mp4"
                    lead.write_bytes(evidence.read("hero-intro/intro.mp4"))
                verify_sequence(lead,folder/entry["viewer"]["geometry"],
                                folder/entry["viewer"]["intro"],binding,course["film"]["frames"])
            if "recovery.json" in entry["assets"]:
                # Re independently decode the published recovery, not just the
                # frozen local build receipt. Bind all body frames to geometry.
                from scripts.attach_procedural_intro import hashes
                receipt_path=folder/"recovery.json"
                receipt_path.write_bytes(download(entry["source"]["tag"], "recovery.json"))
                require(meta(receipt_path)==entry["assets"]["recovery.json"], "recovery receipt asset mismatch")
                receipt=json.loads(receipt_path.read_text())
                lead=entry.get("intro_frames")
                require(receipt.get("schema")=="bams-procedural-intro-recovery-v1"
                        and receipt.get("leadFrames")==lead
                        and receipt.get("courseSha256")==entry.get("course_sha256")
                        and receipt.get("bodyFrames")==course["film"]["frames"]
                        and receipt.get("fps")==course["film"]["fps"],
                        "recovery receipt source or timeline mismatch")
                intro=hashes(folder/entry["viewer"]["intro"])
                geometry=hashes(folder/entry["viewer"]["geometry"])
                require(len(geometry)==course["film"]["frames"] and len(intro)==lead+len(geometry)
                        and intro[lead:]==geometry
                        and receipt.get("totalFrames")==len(intro)
                        and receipt.get("geometryFramesIdentical")==len(geometry)
                        and receipt.get("decodedBodySha256")==hashlib.sha256(("\n".join(geometry)+"\n").encode("ascii")).hexdigest()
                        and receipt.get("decodedLeadSha256")==hashlib.sha256(("\n".join(intro[:lead])+"\n").encode("ascii")).hexdigest(),
                        "published recovery does not preserve every original geometry frame")
    index=ri.load_index(root/ri.INDEX)
    require("artifacts" in index and not (root/ca.INDEX).exists(),"canonical registry cutover required first")
    for old in index["artifacts"]:
        if (old["course"],old["version"])==(cid,version):
            require(old==entry,"existing version is immutable; publish a new version")
            return
    index["artifacts"].append(entry)
    index["artifacts"].sort(key=lambda r:(r["course"],ri.version_key(r["version"])))
    ri.write_index(root/ri.INDEX,index)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("migrate");p.add_argument("--out",type=Path,required=True);p.add_argument("--execute",action="store_true")
    p=sub.add_parser("cutover");p.add_argument("--receipt",type=Path,required=True)
    p=sub.add_parser("register-release");p.add_argument("--entry",type=Path,required=True)
    p=sub.add_parser("register-arachne-full");p.add_argument("--entry",type=Path,required=True);p.add_argument("--expected-previous-tag")
    a=parser.parse_args()
    if a.action=="migrate":
        result=migrate(a.root,a.out,a.execute)
        print(json.dumps(result["actions"],ensure_ascii=False,indent=2))
    elif a.action=="cutover":cutover(a.root,a.receipt)
    elif a.action=="register-release":register_existing(a.root,json.loads(a.entry.read_text(encoding="utf-8")))
    else:register_gallery(a.root,json.loads(a.entry.read_text(encoding="utf-8")),expected_previous_tag=a.expected_previous_tag)


if __name__=="__main__":
    main()
