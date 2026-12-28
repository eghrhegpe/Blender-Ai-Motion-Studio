"""Read-only verification and staging of the exact historical N28 source bundle.

This recovery is not a new render, a new release, or a replacement for the
registered V1 source. Fresh archive replay remains the production gate.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import math
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COURSE = "n28-native-sailor"
TAG = "course-n28-native-sailor-V1"
ZIP_SHA = "2ebc8e6f955acc4bd3574c8e4d8fdcb500bb5a59ed54357024a961f55a9ac3e8"
MANIFEST_SHA = "2ee69bfed19a5bac55e77afcdba19ad7528ac5af3ce5d1e6b1bbadefa8ac31d8"
ZIP_BYTES = 271262
ZIP_NAME = "historical-recovery.zip"
SUBDIR = "recovery"
MEMBERS = {"recovery-manifest.json", "final.arcd", "final.glb", "native-report.json",
           "checkpoint-comparison.json", "replay-report.json", "source-proof.json", "author-report.json"}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(data):
    return {"size": len(data), "sha256": sha(data)}


def safe_file(root, name):
    root = Path(root).resolve()
    p = root / name
    require(p.is_relative_to(root) and p.resolve() == p and p.is_file() and not p.is_symlink(),
            f"unsafe or missing recovery file {name}")
    return p


def unpack(bundle):
    require(record(bundle) == {"size": ZIP_BYTES, "sha256": ZIP_SHA},
            "historical recovery ZIP differs from pinned original")
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        require(len(names) == len(MEMBERS) and set(names) == MEMBERS
                and sum(i.file_size for i in infos) <= 2_000_000 and z.testzip() is None,
                "recovery ZIP inventory or CRC differs")
        for i in infos:
            require(i.orig_filename == i.filename and not i.is_dir() and not i.flag_bits & 1
                    and stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG), "unsafe recovery ZIP member")
        return {n: z.read(n) for n in names}


def inspect(root, old, originals, bundle):
    root, originals = Path(root).resolve(), Path(originals).resolve()
    require(old["course"] == COURSE and old["version"] == "V1"
            and old["source"] == {"kind": "github-release", "repo": "eghrhegpe/Blender-Ai-Motion-Studio", "tag": TAG}
            and old.get("publication_kind") == "procedural" and old.get("native_archive_in_release") is False
            and old["viewer"]["video"] == "lesson.mp4", "recovery only supports the exact historical N28 V1")
    blobs = unpack(bundle)
    manifest = blobs["recovery-manifest.json"]
    require(sha(manifest) == MANIFEST_SHA, "recovery manifest changed")
    m = json.loads(manifest)
    require(m["schema"] == "bams-private-historical-recovery-v1" and m["course"] == COURSE
            and m["historicalRelease"] == TAG and m["historicalCourseSha256"] == old["course_sha256"]
            and m["historicalAssets"] == old["assets"]
            and m["recovered"] == {n: record(b) for n, b in blobs.items() if n != "recovery-manifest.json"},
            "recovery manifest differs from registered V1")
    for n, expected in old["assets"].items():
        require(record(safe_file(originals, n).read_bytes()) == expected, f"old asset differs: {n}")
    source = root / "courses" / COURSE
    course_bytes = safe_file(source, COURSE + ".json").read_bytes()
    course = json.loads(course_bytes)
    events_bytes, timeline_bytes = (safe_file(source, n).read_bytes() for n in ("events.json", "timeline.json"))
    events, timeline = json.loads(events_bytes), json.loads(timeline_bytes)
    require(sha(course_bytes) == old["course_sha256"]
            and sha(events_bytes) == course["evidence"]["events"]["sha256"] == m["historicalEventsSha256"]
            and sha(timeline_bytes) == course["evidence"]["timeline"]["sha256"] == m["historicalTimelineSha256"]
            and "nativeEvidence" not in events, "historical source or evidence changed")
    e = m["nativeEvidence"]
    archive, glb = blobs["final.arcd"], blobs["final.glb"]
    a, g = sha(archive), sha(glb)
    require(a == events["sourceArchiveSha256"] == e["archiveSha256"]
            and g == events["events"][-1]["checkpointSha256"] == e["registeredGlbSha256"]
            and e["sourceOnlyReplay"] is True and e["allCheckpointsByteExact"] is True
            and e["checkpointCount"] == 40, "recovered archive/GLB differs from historical event hashes")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        require(len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None
                and z.read("registration/model.glb") == glb, "embedded archive GLB differs")
        archive_manifest = z.read("editable/manifest.json")
    native, replay, author, comp, proof = (json.loads(blobs[n]) for n in (
        "native-report.json", "replay-report.json", "author-report.json",
        "checkpoint-comparison.json", "source-proof.json"))
    require(sha(blobs["native-report.json"]) == timeline["nativeReportSha256"] == e["captureReportSha256"]
            and sha(blobs["replay-report.json"]) == events["replayReportSha256"] == native["replayReportSha256"]
            and sha(blobs["author-report.json"]) == events["authorReportSha256"]
            and sha(blobs["checkpoint-comparison.json"]) == e["checkpointComparisonSha256"],
            "historical report digest bindings differ")
    require(proof["sourceArchiveSha256"] == a and proof["registeredGLBSha256"] == g
            and proof["manifestSha256"] == sha(archive_manifest) and proof["cliSha256"] == e["nativeCliSha256"]
            and native["sourceArchiveSha256"] == a and native["sourceGLBSha256"] == g
            and native["runtimeCommit"] == e["runtimeCommit"] and native["runtimeVersion"] == e["runtimeVersion"]
            and replay["finalByteExact"] is True and comp["statesMatched"] == 40,
            "historical report archive identity differs")
    rows, frames, states, comparisons, auth = (events["events"], native["frames"], replay["states"],
                                              comp["comparisons"], author["steps"])
    require(len(rows) == len(comparisons) == len(auth) == 39 and len(frames) == len(states) == 40
            and frames[0]["empty"] is True, "historical state inventory differs")
    for i, (event, frame, state, comparison, step) in enumerate(
            zip(rows, frames[1:], states[1:], comparisons, auth, strict=True), 1):
        require(event["index"] == i-1 and all(r["index"] == i for r in (frame, state, comparison, step))
                and event["nativeStateIndex"] == event["nativeRevision"] == step["revision"] == i
                and event["nativeType"] == step["operation"]
                and event["checkpointSha256"] == frame["inputSha256"] == state["sha256"] == comparison["sha256"] == step["sha256"]
                and frame["nativeTriangleInventoryMatchesReplay"] is True and comparison["match"] is True
                and event["requestSha256"] == comparison["requestSha256"]
                and event["receiptSha256"] == comparison["receiptSha256"]
                and event["line"] == comparison["sourceLine"] and event["name"] == step["label"],
                f"historical checkpoint/receipt/source mismatch: {i}")
        camera = frame["camera"]
        require(camera["projection"] == "orthographic"
                and all(len(camera[k]) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in camera[k])
                        for k in ("eye", "target", "up"))
                and math.isfinite(camera["orthoHeight"]) and camera["orthoHeight"] > 0
                and math.isfinite(camera["fov"]), f"invalid historical camera: {i}")
    require(timeline["fps"] == 24 and timeline["frames"] == 615 and len(timeline["shots"]) == 39,
            "historical source clock differs")
    return blobs


def validate(root, old, originals):
    originals = Path(originals).resolve()
    bundle = safe_file(originals, ZIP_NAME).read_bytes()
    blobs = inspect(root, old, originals, bundle)
    recovery = originals / SUBDIR
    require(recovery.is_dir() and not recovery.is_symlink() and recovery.resolve() == recovery
            and {p.name for p in recovery.iterdir()} == MEMBERS, "staged recovery inventory differs")
    for n, b in blobs.items():
        require(safe_file(recovery, n).read_bytes() == b, f"staged recovery changed: {n}")
    for n in ("final.arcd", "final.glb"):
        require(safe_file(originals, n).read_bytes() == blobs[n], f"staged archive changed: {n}")
    return recovery


def stage(root, old, zip_path, originals):
    originals = Path(originals).resolve()
    require(originals.is_dir(), "expected originals directory")
    zip_path = Path(zip_path)
    require(zip_path.stat().st_size == ZIP_BYTES, "historical archive recovery size differs")
    bundle = zip_path.read_bytes()
    blobs = inspect(root, old, originals, bundle)
    for name in (ZIP_NAME, SUBDIR, "final.arcd", "final.glb"):
        p = originals / name
        require(not p.exists() and not p.is_symlink(), "recovery destination already exists")
    recovery = originals / SUBDIR
    recovery.mkdir()
    for n, b in blobs.items():
        with (recovery / n).open("xb") as f:
            f.write(b)
    for n, b in ((ZIP_NAME, bundle), ("final.arcd", blobs["final.arcd"]), ("final.glb", blobs["final.glb"])):
        with (originals / n).open("xb") as f:
            f.write(b)
    return validate(root, old, originals)


def old_row(root, tag):
    index = json.loads(safe_file(root, "releases.index.json").read_bytes())
    rows = [r for r in index["artifacts"] if r["source"].get("tag") == tag]
    require(len(rows) == 1, "not uniquely registered historical course")
    return rows[0]


def recover_evidence(course: Path, recovery: Path):
    course, recovery = Path(course).resolve(), Path(recovery).resolve()
    root = course.parents[2]
    require(course == safe_file(root, f"courses/{COURSE}/{COURSE}.json") and recovery.name == SUBDIR,
            "historical recovery source path differs")
    require(validate(root, old_row(root, TAG), recovery.parent) == recovery, "invalid historical recovery source root")
    manifest = safe_file(recovery, "recovery-manifest.json").read_bytes()
    return json.loads(manifest)["nativeEvidence"], safe_file(recovery, "native-report.json"), sha(manifest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["stage", "validate"])
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--old-tag", required=True)
    p.add_argument("--zip", type=Path)
    p.add_argument("--originals", type=Path, required=True)
    a = p.parse_args()
    old = old_row(a.root, a.old_tag)
    if a.action == "stage":
        require(a.zip is not None, "stage requires exact recovery ZIP")
        result = stage(a.root, old, a.zip, a.originals)
    else:
        require(a.zip is None, "validate checks staged ZIP, not caller replacement")
        result = validate(a.root, old, a.originals)
    print(result)


if __name__ == "__main__":
    main()
