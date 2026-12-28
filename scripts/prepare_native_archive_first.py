"""Stage and package an explicitly pinned native archive's first course Release.

The source program is a literal projection of the archived recipe, not a
reconstruction of historical authoring callsites. Fresh replay, captures and
movie are mandatory; historical reports bind identity only, not new pixels.
This offline utility never publishes a Release or edits releases.index.json.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import math
import re
from pathlib import Path
import shutil
import stat
import struct
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "workbench/arachne-course")]
from prepare_native_archive_release import (
    FPS, LEAD, REPO, ca, ri, file, meta, read, require, digest, release_assets,
    match, verify_preview, verify_pts, zip_evidence, make_cover, build_player,
)
from engine.procedural_contract import chapter_record, file_record, load_bound

# A reviewed source allow-list, never a second publication registry.
_config = read(ROOT / "scripts/native_first_source_pins.json")
require(_config.get("schema") == "bams-approved-first-source-pins-v1"
        and isinstance(_config.get("courses"), dict), "invalid approved source pins")
PINS = _config["courses"]
DEFAULT_COURSE = "n24-native-radio"
SOURCE_ZIP = "original-archive-source.zip"
CORE_MEMBERS = {
    "source-manifest.json", "final.arcd", "final.glb", "source-proof.json",
    "source-recipe.json", "recipe.py", "native-report.json", "replay-report.json",
    "author-report.json", "checkpoint-comparison.json", "film-report.json",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rec(data):
    return {"size": len(data), "sha256": sha(data)}


def dump(path, data):
    Path(path).write_bytes((json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def pin_for(course):
    require(isinstance(course, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", course)
            and course in PINS, "unreviewed first archive source")
    pin = PINS[course]
    require(pin.get("bundle") == f"workbench/arachne-course/source-recovery/{course}-V1.zip"
            and all(isinstance(pin.get(k), str) and re.fullmatch(r"[0-9a-f]{64}", pin[k])
                    for k in ("sha256", "manifestSha256"))
            and all(type(pin.get(k)) is int and pin[k] > 0 for k in ("size", "unpacked", "operations"))
            and all(isinstance(pin.get(k), str) and pin[k].strip() and "\n" not in pin[k]
                    and "\r" not in pin[k] for k in ("title", "subtitle", "category"))
            and isinstance(pin.get("chapters"), list), "invalid approved first source pin")
    return pin


ENDPOINT_KIND = "archive-endpoints-fresh-camera-v1"
HISTORICAL_KIND = "historical-camera-film-v1"
ENDPOINT_MEMBERS = {
    "final.arcd", "final.glb", "source-recipe.json", "recipe.py", "source-manifest.json",
    "author-report.json", "weighted-v2-annotated-report.json", "prior-v1-replay-report.json",
    "prior-v1-source-proof.json", "prior-v1-checkpoint-comparison.json",
    "weighted-normal-qa.json", "endpoint-checkpoints.json",
}


def evidence_kind(pin):
    kind = pin.get("evidenceKind", HISTORICAL_KIND)
    require(kind in (HISTORICAL_KIND, ENDPOINT_KIND), "unreviewed first source evidence kind")
    return kind


def camera_profile(pin):
    return "fitted-oblique" if evidence_kind(pin) == ENDPOINT_KIND else "archive-camera-report"


def members_for(course):
    """Pin the exact allowed ZIP members for each approved course."""
    pin = pin_for(course)
    names = pin["members"]
    require(isinstance(names, list) and len(names) == len(set(names))
            and (set(names) == ENDPOINT_MEMBERS if evidence_kind(pin) == ENDPOINT_KIND else CORE_MEMBERS <= set(names))
            and all(isinstance(n, str) and not n.startswith("/")
                    and "\\" not in n and all(x not in ("", ".", "..") for x in n.split("/"))
                    and ":" not in n for n in names),
            "invalid approved first source member list")
    return frozenset(names)


def course_for_tag(tag):
    """Only an explicitly pinned V1 identity may enter first production."""
    matches = [course for course in PINS if ri.tag_name(course, "V1") == tag]
    require(len(matches) == 1, "unreviewed first archive tag")
    return matches[0]


def comparison_rows(blobs, pin, manifest):
    """Normalize only known, explicitly pinned historical schemas.

    Raw reports remain exact evidence in the approved ZIP. A new comparison
    never substitutes for the real, fresh byte-exact official replay.
    """
    c = json.loads(blobs["checkpoint-comparison.json"])
    count = manifest["states"]
    kind = pin["comparisonSchema"]
    if kind == "legacy-two-way-v1":
        require(c["originalStateCount"] == c["replayStateCount"] == count
                and c["expectedIndices"] == list(range(count))
                and c["missingStates"] == c["extraStates"] == []
                and c["allByteExact"] is True and c["allDecodedExact"] is True
                and c["authorAndReplayReportsBound"] is True
                and c["authorNativeStackLength"] == count-1
                and c["actualFinalRegistrationGlbSha256"] == c["blindReplaySourceGlbSha256"] == manifest["glbSha256"]
                and all(row["decodedExact"] is True and row["differences"] == [] for row in c["states"]),
                "legacy comparison does not prove all checkpoints")
        return {"sourceArchiveSha256": c["actualArchiveSha256"], "allByteExact": c["allByteExact"],
                "states": [{"index": row["state"], "actualSha256": row["aSha256"],
                            "replaySha256": row["bSha256"], "byteExact": row["byteExact"]}
                           for row in c["states"]]}
    if kind == "derived-author-hashes-v1":
        raw_summary, raw_hashes = blobs["original-comparison.json"], blobs["original-author-checkpoint-hashes.json"]
        summary, hashes = json.loads(raw_summary), json.loads(raw_hashes)
        require(c["schema"] == "bams-derived-native-checkpoint-comparison-v1"
                and c["status"] == summary["status"] == "passed"
                and c["sourceSummarySha256"] == sha(raw_summary)
                and c["authorCheckpointHashesSha256"] == sha(raw_hashes)
                and summary["sourceArchiveSha256"] == manifest["archiveSha256"]
                and summary["states"] == summary["authorAndReplayExact"] == count
                and summary["mismatches"] == []
                and summary["replayReportHash"] == sha(blobs["replay-report.json"])
                and len(hashes) == len(c["states"]) == count
                and all(h["index"] == row["index"] == i and h["sha256"] == row["actualSha256"]
                        for i, (h, row) in enumerate(zip(hashes, c["states"], strict=True))),
                "derived comparison is not bound to original hashes and replay")
        return c
    require(kind == "canonical-v1", "unreviewed checkpoint comparison schema")
    return c


def endpoint_events(blobs, m, recipe, literals, lines, archive_manifest, pin):
    """Verify prior V1 replay and original V2 author endpoints, not a V2 historical replay."""
    count = m["operations"]
    prior_count = count - 2
    require(pin.get("comparisonSchema") == "endpoint-v1"
            and m.get("evidenceKind") == ENDPOINT_KIND and m.get("originalFilm", False) is None
            and prior_count > 0, "invalid endpoint-only source identity")
    a, r, comparison, proof, annotation, qa, expected = [json.loads(blobs[k]) for k in (
        "author-report.json", "prior-v1-replay-report.json", "prior-v1-checkpoint-comparison.json",
        "prior-v1-source-proof.json", "weighted-v2-annotated-report.json", "weighted-normal-qa.json",
        "endpoint-checkpoints.json")]
    editable = json.loads(archive_manifest)
    require(editable["revision"] == len(annotation["steps"]) and editable["geometry"]["modelSha256"] == m["glbSha256"]
            and proof["status"] == r["status"] == "passed"
            and proof["sourceOnly"] is proof["sourceUnchanged"] is r["sourceOnly"] is True
            and r["finalByteExact"] is r["registeredRecipeFinalByteExact"] is True
            and proof["nativeArchiveRevision"] == prior_count == a["nativeStackLength"]
            and len(a["steps"]) == prior_count and len(r["states"]) == len(comparison) == prior_count+1
            and proof["sourceArchiveSha256"] == r["sourceArchiveSha256"] == a["finalArchiveSha256"]
                == annotation["originalArchiveSHA256"]
            and proof["registeredGLBSha256"] == r["sourceGLBSha256"] == a["finalGlbSha256"]
                == r["states"][-1]["sha256"]
            and annotation["newArchiveSHA256"] == expected["source_archive_sha256"] == m["archiveSha256"]
            and annotation["newGlbSHA256"] == expected["source_glb_sha256"] == m["glbSha256"]
            and annotation["reopenedGLBExact"] is True and annotation["nativeStackLength"] == count
            and len(annotation["steps"]) == 2 and len(expected["states"]) == count+1
            and expected["official_version"] == "0.4.0"
            and expected["historical_runtime_cli_sha256"] == proof["cliSha256"]
            and expected["historical_runtime_evaluator_sha256"] == r["nativeEvaluatorOriginalSha256"]
            and expected["historical_adapter_sha256"] == r["nativeEvaluatorAdapterSha256"],
            "endpoint archive lineage or prior replay differs")
    states = expected["states"]
    require(all(row["index"] == i and re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                for i, row in enumerate(states)),
            "endpoint state index inventory differs")
    initial = a["initialSha256"]
    require(initial == r["states"][0]["sha256"] == states[0]["sha256"]
            and comparison[0] == {"state": 0, "exact": True, "sha256": initial},
            "prior empty endpoint differs")
    events = []
    for i, (op, literal, author, old_r, comp, endpoint) in enumerate(zip(
            recipe["steps"][:prior_count], literals.elts[:prior_count], a["steps"],
            r["states"][1:], comparison[1:], states[1:prior_count+1], strict=True), 1):
        require(author["index"] == author["revision"] == old_r["index"] == comp["state"] == endpoint["index"] == i
                and author["operation"] == op["type"] and old_r["nativeNormalizedTail"] == op
                and author["sha256"] == old_r["sha256"] == comp["sha256"] == endpoint["sha256"]
                and comp["exact"] is True and author["nativeMeshCount"] == old_r["geometry"]["meshNodes"],
                f"prior V1 endpoint differs: {i}")
        events.append({"index": i-1, "name": author["label"], "line": literal.lineno,
            "parts": author["nativeMeshCount"], "triangles": old_r["geometry"]["triangleCount"],
            "nativeStateIndex": i, "nativeRevision": i, "nativeType": op["type"],
            "checkpointSha256": endpoint["sha256"], "sourceText": lines[literal.lineno-1],
            "sourceLineOrigin": "archived native recipe literal; not historical Python callsite"})
    # QA is the previously recorded endpoint-only comparison. The two final
    # actual triangle counts are still read from fresh replay/capture below.
    require(qa["all_nodes_exact"] is qa["all_oriented_triangle_corner_positionUV_multisets_exact"]
            is qa["all_materials_face_groups_exact"] is True
            and len(qa["parts"]) == events[-1]["parts"]
            and len(qa["changed_normal_nodes"]) == 2
            and len(set(qa["changed_normal_nodes"])) == 2
            and {x["node"] for x in qa["parts"]} == set(range(events[-1]["parts"]))
            and sum(x["triangleCount"] for x in qa["parts"]) == events[-1]["triangles"]
            and {x["node"] for x in qa["parts"] if x["normal_changed_corner_count"] > 0} == set(qa["changed_normal_nodes"])
            and all(x["oriented_triangle_corner_positionUV_multiset_exact"] is True
                    and x["material_equal"] is True and x["face_groups_equal"] is True for x in qa["parts"]),
            "weighted endpoint QA differs")
    nodes = []
    for i, (op, literal, step, endpoint) in enumerate(zip(recipe["steps"][prior_count:],
            literals.elts[prior_count:], annotation["steps"], states[prior_count+1:], strict=True), prior_count+1):
        require(step["index"] == endpoint["index"] == i
                and step["operation"] == op["type"] == "weightedNormals"
                and step["node"] == op["node"] and step["node"] in qa["changed_normal_nodes"]
                and step["sha256"] == endpoint["sha256"], f"original V2 endpoint differs: {i}")
        nodes.append(step["node"])
        events.append({"index": i-1, "name": f"加权法线 · 部件 {step['node']}", "line": literal.lineno,
            "parts": events[-1]["parts"], "triangles": None,
            "nativeStateIndex": i, "nativeRevision": i, "nativeType": op["type"],
            "checkpointSha256": endpoint["sha256"], "sourceText": lines[literal.lineno-1],
            "sourceLineOrigin": "archived native recipe literal; not historical Python callsite",
            "triangleCountSource": "fresh archive replay/capture required"})
    require(set(nodes) == set(qa["changed_normal_nodes"])
            and events[-1]["checkpointSha256"] == m["glbSha256"]
            and annotation["steps"][-1]["archiveSha256"] == m["archiveSha256"],
            "final weighted endpoint differs")
    return events, initial


def unpack(bundle, course):
    pin = pin_for(course)
    members = members_for(course)
    require(rec(bundle) == {"size": pin["size"], "sha256": pin["sha256"]}, "pinned original archive source differs")
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        infos = z.infolist()
        require(len(infos) == len(members) and {i.filename for i in infos} == members
                and sum(i.file_size for i in infos) == pin["unpacked"] and z.testzip() is None,
                "invalid first-source ZIP inventory / size / CRC")
        for i in infos:
            require(i.orig_filename == i.filename and not i.is_dir() and not i.flag_bits & 1
                    and stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG), "unsafe first-source ZIP member")
        blobs = {i.filename: z.read(i) for i in infos}
    manifest_bytes = blobs["source-manifest.json"]
    require(sha(manifest_bytes) == pin["manifestSha256"], "first-source manifest differs from pin")
    m = json.loads(manifest_bytes)
    require(m["schema"] == "bams-pinned-native-first-source-v1" and m["course"] == course
            and m["operations"] == pin["operations"] and m["states"] == pin["operations"] + 1
            and m["files"] == {n: rec(b) for n, b in blobs.items() if n != "source-manifest.json"},
            "first-source manifest identity differs")
    raw, archive = blobs["final.glb"], blobs["final.arcd"]
    require(sha(raw) == m["glbSha256"] and sha(archive) == m["archiveSha256"],
            "registered archive/GLB digest differs")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        require(len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None
                and z.read("registration/model.glb") == raw, "archive's registered GLB differs")
        archive_manifest = z.read("editable/manifest.json")
    size, kind = struct.unpack_from("<II", raw, 12)
    require(raw[:4] == b"glTF" and kind == 0x4e4f534a and size + 20 <= len(raw), "invalid registered GLB")
    glb = json.loads(raw[20:20+size])
    recipe = glb["asset"]["extras"]["arachneHardSurface"]
    exported = json.loads(blobs["source-recipe.json"])
    require(recipe["steps"] == exported["steps"] and recipe.get("frames") == exported["frames"] == []
            and len(recipe["steps"]) == m["operations"], "archived literal recipe differs")
    script = blobs["recipe.py"].decode("utf-8")
    tree = ast.parse(script)
    require(len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef)
            and tree.body[0].name == "archived_recipe" and len(tree.body[0].body) == 1
            and isinstance(tree.body[0].body[0], ast.Return)
            and isinstance(tree.body[0].body[0].value, ast.List), "recipe projection is not literal data")
    literals = tree.body[0].body[0].value
    require(ast.literal_eval(literals) == recipe["steps"], "Python recipe projection differs")
    if evidence_kind(pin) == ENDPOINT_KIND:
        events, initial = endpoint_events(blobs, m, recipe, literals, script.splitlines(), archive_manifest, pin)
        return blobs, m, recipe, events, initial
    require(m.get("evidenceKind", HISTORICAL_KIND) == HISTORICAL_KIND and isinstance(m.get("originalFilm"), dict),
            "historical camera/film evidence missing")
    n, r, a, proof, historical_film = [json.loads(blobs[x]) for x in (
        "native-report.json", "replay-report.json", "author-report.json",
        "source-proof.json", "film-report.json")]
    c = comparison_rows(blobs, pin, m)
    require(proof["status"] == "passed" and proof["sourceOnly"] is True and proof["sourceUnchanged"] is True
            and proof["sourceArchiveSha256"] == c["sourceArchiveSha256"] == n["sourceArchiveSha256"]
                == r["sourceArchiveSha256"] == a["finalArchiveSha256"] == m["archiveSha256"]
            and proof["registeredGLBSha256"] == n["sourceGLBSha256"] == r["sourceGLBSha256"]
                == a["finalGlbSha256"] == m["glbSha256"]
            and proof["manifestSha256"] == sha(archive_manifest)
            and n["replayReportSha256"] == sha(blobs["replay-report.json"])
            and n["sourceOnly"] is True and n["status"] == "passed"
            and r["finalByteExact"] is True and c["allByteExact"] is True
            and historical_film["videoSha256"] == m["originalFilm"]["sha256"]
            and historical_film["videoBytes"] == m["originalFilm"]["bytes"]
            and historical_film["frames"] == m["originalFilm"]["frames"]
            and historical_film["fps"] == m["originalFilm"]["fps"]
            and historical_film["nativeReportSha256"] == sha(blobs["native-report.json"]),
            "historical archive/source reports differ")
    require(len(n["frames"]) == len(r["states"]) == len(c["states"]) == m["states"]
            and len(a["steps"]) == m["operations"] and n["frames"][0]["empty"] is True,
            "historical state inventory differs")
    initial = a["initialSha256"]
    require(initial == n["frames"][0]["inputSha256"] == r["states"][0]["sha256"]
            == c["states"][0]["actualSha256"] == c["states"][0]["replaySha256"]
            and c["states"][0]["byteExact"] is True, "empty historical source differs")
    events = []
    lines = script.splitlines()
    for i, (op, literal, old_n, old_r, author, comp) in enumerate(zip(
            recipe["steps"], literals.elts, n["frames"][1:], r["states"][1:],
            a["steps"], c["states"][1:], strict=True), 1):
        require(all(x["index"] == i for x in (old_n, old_r, author, comp))
                and author["revision"] == i and author["operation"] == op["type"]
                and old_r["nativeNormalizedTail"] == op
                and old_n["inputSha256"] == old_r["sha256"] == author["sha256"]
                    == comp["actualSha256"] == comp["replaySha256"]
                and comp["byteExact"] is True and old_n["nativeTriangleInventoryMatchesReplay"] is True
                and author["nativeMeshCount"] == old_r["geometry"]["meshNodes"]
                and old_n["geometry"]["triangles"] == old_r["geometry"]["triangleCount"],
                f"historical operation/checkpoint/inventory differs: {i}")
        # Parsed from the actual archive projection, not inferred old callsites.
        events.append({"index": i-1, "name": author["label"], "line": literal.lineno,
                       "parts": author["nativeMeshCount"], "triangles": old_n["geometry"]["triangles"],
                       "nativeStateIndex": i, "nativeRevision": i, "nativeType": op["type"],
                       "checkpointSha256": old_r["sha256"], "sourceText": lines[literal.lineno-1],
                       "sourceLineOrigin": "archived native recipe literal; not historical Python callsite"})
    require(events[-1]["checkpointSha256"] == m["glbSha256"], "historical final state differs")
    return blobs, m, recipe, events, initial


def stage(originals, *, root=ROOT, course=DEFAULT_COURSE):
    originals = Path(originals).resolve()
    bundle = file(root, pin_for(course)["bundle"]).read_bytes()
    blobs, *_ = unpack(bundle, course)
    require(not originals.exists(), "expected fresh originals directory")
    originals.mkdir(parents=True)
    for name, data in blobs.items():
        target = originals / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(data)
    (originals / SOURCE_ZIP).write_bytes(bundle)
    validate_originals(originals, course, root=root)


def validate_originals(originals, course, *, root=ROOT):
    bundle = file(originals, SOURCE_ZIP).read_bytes()
    require(bundle == file(root, pin_for(course)["bundle"]).read_bytes(), "staged source ZIP differs")
    data = unpack(bundle, course)
    paths = list(Path(originals).rglob("*"))
    require(not any(p.is_symlink() for p in paths)
            and {p.relative_to(originals).as_posix() for p in paths if p.is_file()}
            == members_for(course) | {SOURCE_ZIP}, "staged source inventory differs")
    for name, b in data[0].items():
        require(file(originals, name).read_bytes() == b, f"staged historical source differs: {name}")
    return data


def make_course(work, originals, preview, course, *, root=ROOT):
    """Create source-clock sidecars from the fresh archive-only plan, not the old film."""
    pin = pin_for(course)
    blobs, manifest, recipe, events, initial = validate_originals(originals, course, root=root)
    at = lambda name: file(preview, name)
    p, r, n = (read(at(name)) for name in ("plan.json", "replay.json", "native/capture.json"))
    body = at("film/lesson-geometry.mp4")
    count = pin["operations"]
    new_camera = evidence_kind(pin) == ENDPOINT_KIND
    require(p["status"] == "passed", "invalid plan status")
    require(r["finalByteExact"] is True and n["status"] == "passed"
            and p.get("sourceTiming") is None and p.get("referencePacing") is None
            and p["sourceArchiveSha256"] == manifest["archiveSha256"]
            and r["sourceGLBSha256"] == n["sourceGLBSha256"] == p["sourceGLBSha256"] == manifest["glbSha256"]
            and p["recipeOperations"] == r["recipeOperations"] == count
            and p["storedMatrixFrames"] == r["storedMatrixFrames"] == 0
            and len(p["rows"]) == len(r["rows"]) == len(n["rows"]) == count
            and n["profile"] == camera_profile(pin)
            and (new_camera or (n["cameraPlan"]["sourceNativeReportSha256"] == sha(blobs["native-report.json"])
                 and n["cameraPlan"]["sourceArchiveSha256"] == manifest["archiveSha256"]))
            and (p["width"], p["height"], p["fps"]) == (960, 540, FPS),
            "fresh archive-only render does not bind all original states")
    prior, cursor = initial, 0
    frames = [{"index": 0, "empty": True, "inputSha256": initial, "nativeCaptureSha256": None}]
    shots, comparisons = [], [{"index": 0, ("originalEndpointSha256" if new_camera else "historicalSha256"): initial, "freshSha256": initial, "byteExact": True}]
    for i, (event, op, planned, state, capture) in enumerate(zip(
            events, recipe["steps"], p["rows"], r["rows"], n["rows"], strict=True), 1):
        require(state["index"] == capture["index"] == planned["state"] == i
                and state["before"] == prior and state["operation"] == op == recipe["steps"][i-1]
                and planned["recipeStep"] == i and planned["committedMeshOperation"] is True
                and planned["eventIndex"] == i-1 and planned["nativeType"] == event["nativeType"]
                and digest(at("states/" + state["file"])) == state["sha256"] == capture["inputSha256"]
                    == planned["checkpointSha256"] == event["checkpointSha256"]
                and digest(at("native/" + capture["file"])) == capture["nativeCaptureSha256"]
                    == planned["nativeCaptureSha256"]
                and state["nodes"] == event["parts"]
                and (capture["triangleCount"] == event["triangles"] or (new_camera and event["triangles"] is None
                     and i > count-2 and capture["triangleCount"] == events[count-3]["triangles"]))
                and planned["sourceFrame"] == cursor and type(planned["hold"]) is int and planned["hold"] > 0,
                f"fresh replay/capture/plan differs from historical state {i}")
        if new_camera and event["triangles"] is None:
            event["triangles"] = capture["triangleCount"]
            event["triangleCountSource"] = "fresh archive replay/capture"
        frames.append({"index": i, "empty": False, "inputSha256": state["sha256"],
                       "nativeCaptureSha256": capture["nativeCaptureSha256"], "camera": capture["camera"],
                       "nativeTriangleInventoryMatchesReplay": True,
                       "geometry": {"triangles": capture["triangleCount"], "meshCount": capture["meshCount"]}})
        shots.append({**{k: event[k] for k in ("name", "line", "parts", "triangles", "nativeStateIndex")},
                      "shot": i-1, "step": i-1, "frame": cursor,
                      "nativeCaptureSha256": capture["nativeCaptureSha256"]})
        comparisons.append({"index": i, ("originalEndpointSha256" if new_camera else "historicalSha256"): event["checkpointSha256"],
                            "freshSha256": state["sha256"], "byteExact": True})
        prior = state["sha256"]
        cursor += planned["hold"]
    require(cursor == p["sourceFrames"] and prior == manifest["glbSha256"], "fresh clock or final state differs")
    course_dir = Path(work) / "courses" / course
    course_dir.mkdir(parents=True)
    script = course_dir / f"{course}_build.py"
    script.write_bytes(blobs["recipe.py"])
    fresh_comparison = course_dir / "checkpoint-comparison.json"
    dump(fresh_comparison, {"schema": "bams-native-first-checkpoints-v1", "status": "passed",
                            "sourceArchiveSha256": manifest["archiveSha256"], "states": comparisons})
    native_report = course_dir / "native-report.json"
    dump(native_report, {"status": "passed", "sourceOnly": True,
                         "scope": "Normalized fresh archive-only capture; empty state is replay evidence, not a rendered frame.",
                         "sourceArchiveSha256": manifest["archiveSha256"], "sourceGLBSha256": manifest["glbSha256"],
                         "replayReportSha256": digest(at("replay.json")),
                         "rawCaptureReportSha256": digest(at("native/capture.json")),
                         "freshRuntimeBindingSha256": digest(at("runtime-binding.json")),
                         **({"cameraBasis": "fresh fitted-oblique camera; no historical camera report"} if new_camera
                            else {"historicalNativeReportSha256": sha(blobs["native-report.json"])}),
                         "runtimeVersion": n["runtime"]["version"], "runtimeCommit": n["runtime"]["sourceCommit"],
                         "width": n["width"], "height": n["height"], "frames": frames})
    proof = json.loads(blobs["prior-v1-source-proof.json" if new_camera else "source-proof.json"])
    build_seconds = r["wallMs"] / 1000
    require(math.isfinite(build_seconds) and build_seconds >= 0, "fresh replay time unavailable")
    ep, tp = course_dir / "events.json", course_dir / "timeline.json"
    dump(ep, {"events": events, "parts": events[-1]["parts"], "triangles": events[-1]["triangles"],
              "buildSeconds": build_seconds, "sourceSha256": digest(script),
              "scope": "archived native recipe literal projection; historical author Python callsite not recorded; GUI unverified",
              "sourceArchiveSha256": manifest["archiveSha256"],
              ("priorAuthorReportSha256" if new_camera else "authorReportSha256"): sha(blobs["author-report.json"]),
              "replayReportSha256": digest(at("replay.json")),
              ("priorReplayReportSha256" if new_camera else "historicalReplayReportSha256"): sha(blobs["prior-v1-replay-report.json" if new_camera else "replay-report.json"]),
              "nativeEvidence": {"archiveSha256": manifest["archiveSha256"], "registeredGlbSha256": manifest["glbSha256"],
                  "runtimeVersion": n["runtime"]["version"], "runtimeCommit": n["runtime"]["sourceCommit"],
                  "nativeCliSha256": proof["cliSha256"],
                  "nativeCliSha256Scope": ("prior V1 CLI; fresh V2 runtime independently bound below" if new_camera
                      else "historical archive authoring CLI; fresh runtime independently bound below"),
                  "freshRuntimeBindingSha256": digest(at("runtime-binding.json")), "checkpointCount": count+1,
                  "sourceOnlyReplay": True, "allCheckpointsByteExact": True,
                  "captureReportSha256": digest(native_report), "checkpointComparisonSha256": digest(fresh_comparison)}})
    timeline = {"fps": FPS, "frames": cursor, "seconds": cursor/FPS, "shots": shots,
                "nativeReportSha256": digest(native_report), "sourcePlanSha256": digest(at("plan.json")),
                **({} if new_camera else {"historicalFilmReportSha256": sha(blobs["film-report.json"])}),
                "scope": ("Fresh archive-only film clock and newly fitted camera. No historical film or camera is claimed." if new_camera
                          else "Fresh archive-only film clock. Historical film clock is retained separately as evidence.")}
    dump(tp, timeline)
    chapters = []
    next_step = 0
    for start, end, title in pin["chapters"]:
        require(start == next_step <= end < count, "invalid chapter coverage")
        recd = chapter_record(events, shots[start:end+1], start, end, FPS)
        chapters.append({**recd, "title": title})
        next_step = end+1
    require(next_step == count, "incomplete chapter coverage")
    evidence = {"version": 1}
    for role, path in (("script", script), ("events", ep), ("timeline", tp)):
        evidence[role] = file_record(path, path.relative_to(work).as_posix())
    evidence["film"] = file_record(body, f"build/{course}/output/{course}/lesson.mp4")
    source = course_dir / f"{course}.json"
    title, subtitle = pin["title"], pin["subtitle"]
    dump(source, {"kind": "procedural", "title": title, "subtitle": subtitle,
                  "summary": f"{count} 次真实原生事务；源码区显示存档配方的逐行数据投影，而非历史 Python 调用或 GUI 录屏。",
                  "closing": title,
                  "source": {"script": evidence["script"]["file"], "entry": "archived_recipe",
                             "parts": events[-1]["parts"], "triangles": events[-1]["triangles"],
                             "steps": count, "buildSeconds": build_seconds, "observationMs": 0},
                  "film": {"file": "lesson.mp4", "seconds": cursor/FPS, "frames": cursor, "fps": FPS, "shots": count},
                  "evidence": evidence, "chapters": chapters})
    dump(course_dir / "catalog-entry.json", {"category": pin["category"], "status": "experiment",
                  "hidden": False, "display": title, "subtitle": subtitle})
    bound = load_bound(source, media_path=body, require_media=True)
    verify_pts(body, cursor)
    return source, bound


def frozen_zip(source_root, names, destination, existing=None):
    if existing is None:
        zip_evidence(source_root, names, destination)
    else:
        with zipfile.ZipFile(existing) as z:
            require(len(z.namelist()) == len(set(z.namelist())) and set(z.namelist()) == set(names)
                    and z.testzip() is None, "frozen proof ZIP inventory differs")
            for name in names:
                require(z.read(name) == file(source_root, name).read_bytes(), f"frozen proof differs: {name}")
        shutil.copyfile(existing, destination)


def prepare(originals, preview, folder, *, root=ROOT, course=DEFAULT_COURSE, check=False):
    root, originals, preview, folder = (Path(x).resolve() for x in (root, originals, preview, folder))
    require(not any(folder == x or folder.is_relative_to(x) or x.is_relative_to(folder)
                    for x in (originals, preview)), "package must not overlap inputs")
    require(folder.is_dir() if check else not folder.exists(), "expected fresh/frozen output")
    pin = pin_for(course)
    version, tag = "V1", ri.tag_name(course, "V1")
    existing = [e for e in ri.load_index(root / ri.INDEX)["artifacts"] if e["course"] == course]
    require(not existing or (check and len(existing) == 1 and existing[0]["version"] == "V1"),
            "first source already published")
    with tempfile.TemporaryDirectory(prefix="native-archive-first-") as td:
        work = Path(td)
        source, bound = make_course(work, originals, preview, course, root=root)
        body, combined, binding, evidence = verify_preview(
            source, bound, originals, preview, pin["title"], fresh=True,
            archive_camera_report=originals / "native-report.json" if camera_profile(pin) == "archive-camera-report" else None,
            fresh_camera=camera_profile(pin) == "fitted-oblique")
        poster = file(folder, "poster.webp") if check else work / "poster.webp"
        if check:
            file(folder, "poster.webp.json")
        provenance = make_cover(combined, poster, course=course, release=version,
                                source_video_sha256=binding["videoSha256"], frame=0, check=check)
        built = work / "package"
        # Existing historical-camera Releases keep their byte-exact legacy
        # player. Newly introduced endpoint sources use the same archive
        # evidence projection as Pages in both production and revalidation.
        endpoint_player = evidence_kind(pin) == ENDPOINT_KIND
        if endpoint_player:
            from scripts.teaching_facts import archive_replay_context
            require(len(archive_replay_context(source, bound)) == pin["operations"],
                    "endpoint teaching evidence is incomplete")
        report = build_player(source, built, media_path=body, geometry_path=body, geometry_alias=True,
            archive_replay_projection=endpoint_player,
            poster_path=poster, poster_binding=meta(poster), intro_path=combined,
            intro_binding={**meta(combined), "source_sha256": binding["geometrySha256"]}, intro_frames=LEAD,
            display_title=pin["title"], display_subtitle=pin["subtitle"],
            course_index_href="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/index.html",
            source_repo_href=f"https://github.com/{REPO}/tree/master/courses/{course}",
            release_href=f"https://github.com/{REPO}/releases/tag/{tag}")
        require(report["geometry_metrics_verified"] and report["intro"]["metricsVerified"],
                "first-course player verification failed")
        require(not (built / "lesson-geometry.mp4").exists() and digest(file(built, "lesson.mp4")) == binding["geometrySha256"],
                "first-course geometry track must alias one immutable lesson.mp4")
        for name in ("final.arcd", "final.glb", SOURCE_ZIP):
            shutil.copyfile(file(originals, name), built / name)
        shutil.copyfile(poster.with_suffix(".webp.json"), built / "poster.webp.json")
        shutil.copyfile(file(preview, "intro-combined/intro-binding.json"), built / "intro-binding.json")
        source_names = {p.relative_to(work).as_posix() for p in source.parent.iterdir() if p.is_file()}
        for current_root, names, name in ((work, source_names, "source-evidence.zip"),
                    (preview, evidence, "native-presentation-evidence.zip")):
            frozen_zip(current_root, names, built / name, file(folder, name) if check else None)
        if check:
            for name in ("index.html", "course.json"):
                require(file(folder, name).read_text(encoding="utf-8") == file(built, name).read_text(encoding="utf-8"),
                        f"frozen first player differs: {name}")
                shutil.copyfile(file(folder, name), built / name)
        assets = {p.name: meta(p) for p in sorted(built.iterdir())}
        viewer = dict(html="index.html", video="lesson.mp4", geometry="lesson.mp4",
                      intro="lesson-intro.mp4", poster="poster.webp")
        entry = dict(course=course, version=version, source=dict(kind="github-release", repo=REPO, tag=tag),
                     assets=assets, viewer=viewer, attachments=sorted(set(assets) - set(viewer.values())),
                     publication_kind="procedural", course_sha256=digest(source), native_archive_in_release=True,
                     intro_frames=LEAD, intro_source_sha256=binding["geometrySha256"], cover_provenance=provenance)
        ca.validate_manifest({"schema": 1, "artifacts": [entry]})
        if existing:
            require(existing[0] == entry, "existing first release differs")
        if check:
            require(set(assets) == {p.name for p in folder.iterdir()}
                    and all(meta(file(folder, name)) == value for name, value in assets.items()),
                    "frozen first package differs")
        else:
            shutil.copytree(built, folder)
    return entry


def register(stage_root, *, root=ROOT, course=DEFAULT_COURSE):
    """Install frozen course metadata only, leaving the existing registrar in charge of the index."""
    stage_root, root = Path(stage_root).resolve(), Path(root).resolve()
    package = stage_root / "package"
    entry = read(file(stage_root, "entry.json"))
    require(prepare(stage_root / "originals", stage_root / "preview", package,
                    root=root, course=course, check=True) == entry, "registration input differs from verified first package")
    with zipfile.ZipFile(file(package, "source-evidence.zip")) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, "invalid course evidence")
        prefix = f"courses/{course}/"
        expected = {prefix + n for n in (f"{course}.json", f"{course}_build.py", "events.json", "timeline.json",
                    "native-report.json", "checkpoint-comparison.json", "catalog-entry.json")}
        require(set(names) == expected and sha(z.read(prefix + course + ".json")) == entry["course_sha256"],
                "first course source inventory or digest differs")
        target = root / "courses" / course
        if target.exists():
            require({p.relative_to(root).as_posix() for p in target.iterdir()} == expected
                    and all(file(root, n).read_bytes() == z.read(n) for n in names),
                    "existing first course files differ; will not overwrite")
        manifest_path = file(root, "courses/manifest.json")
        manifest = read(manifest_path)
        require(manifest["schema"] == 1 and len(manifest["courses"]) == len(set(manifest["courses"])),
                "invalid course manifest")
        if not target.exists():
            target.mkdir()
            for n in names:
                with (root / n).open("xb") as f:
                    f.write(z.read(n))
        if course not in manifest["courses"]:
            manifest["courses"].append(course)
            dump(manifest_path, manifest)
    load_bound(target / f"{course}.json", media_path=file(package, "lesson.mp4"), require_media=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    describe = commands.add_parser("describe")
    describe.add_argument("--tag", required=True)
    describe.add_argument("--unpublished", action="store_true")
    for action in ("stage", "prepare", "register"):
        p = commands.add_parser(action)
        p.add_argument("--root", type=Path, default=ROOT)
        p.add_argument("--course", choices=PINS, default=DEFAULT_COURSE)
        if action == "stage":
            p.add_argument("--originals", required=True, type=Path)
        elif action == "prepare":
            for name in ("originals", "preview", "folder"):
                p.add_argument(name, type=Path)
            p.add_argument("--entry", required=True, type=Path)
            p.add_argument("--check", action="store_true")
            p.add_argument("--check-release", type=Path)
        else:
            p.add_argument("--stage", required=True, type=Path)
    a = parser.parse_args()
    if a.action == "describe":
        course = course_for_tag(a.tag)
        if a.unpublished:
            index = ri.load_index(ROOT / ri.INDEX)
            require(not any(row["course"] == course for row in index["artifacts"]), "first source already published")
        print(json.dumps({"course": course, "title": pin_for(course)["title"],
                          "cameraProfile": camera_profile(pin_for(course))}, ensure_ascii=True))
    elif a.action == "stage":
        stage(a.originals, root=a.root, course=a.course)
    elif a.action == "register":
        register(a.stage, root=a.root, course=a.course)
    else:
        entry = prepare(a.originals, a.preview, a.folder, root=a.root, course=a.course, check=a.check)
        if a.check:
            require(read(a.entry) == entry, "frozen first registry entry differs")
        else:
            with a.entry.open("x", encoding="utf-8") as f:
                json.dump(entry, f, ensure_ascii=False, indent=2)
                f.write("\n")
        if a.check_release:
            remote = release_assets(read(a.check_release), entry["source"]["tag"])
            require(set(remote) == set(entry["assets"]) and all(match(remote[n], m) for n, m in entry["assets"].items()),
                    "Release inventory or digest differs; never overwrite")
        print(entry["source"]["tag"], "verified first native immutable package", len(entry["assets"]))


if __name__ == "__main__":
    main()
