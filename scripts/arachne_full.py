#!/usr/bin/env python3
"""Derive an educational part-by-part order from archived native batch records.

No modeling or GUI replay takes place here. The emitted GLB is the original
registration/model.glb; steps use its verified nodes for derived visualizations.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
import math
import re
import shlex
from pathlib import Path, PurePosixPath
import struct
import zipfile

BASE = "docs/media/arachne"
TRAJECTORY = "final/trajectory/"
SCHEMA = "arachne-full-derived-v1"


class EvidenceError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise EvidenceError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def checked_archive(base, work, name):
    path = base / work["id"] / name
    data = path.read_bytes()
    record = work["files"][name]
    require(len(data) == record["size"] and sha(data) == record["sha256"], f"catalog hash/size mismatch: {name}")
    # Parse exactly the bytes checked above, even if the file is replaced.
    archive = zipfile.ZipFile(io.BytesIO(data))
    require(len(archive.namelist()) == len(set(archive.namelist())), f"duplicate archive entries: {name}")
    require(archive.testzip() is None, f"invalid archive CRC: {name}")
    return archive


def read_json(archive, name):
    return json.loads(archive.read(name))


def read_hashed_json(archive, name):
    raw = archive.read(name)
    return json.loads(raw), sha(raw)


def leaf(name):
    require(isinstance(name, str) and PurePosixPath(name).name == name and name not in {".", ".."} and "\\" not in name, "unsafe payload path")
    return name


def parse_glb(data):
    require(len(data) >= 20, "truncated GLB")
    magic, version, size, n, kind = struct.unpack_from("<4sIIII", data)
    require(magic == b"glTF" and version == 2 and size == len(data) and kind == 0x4E4F534A and n <= len(data) - 20, "invalid GLB")
    doc = json.loads(data[20:20 + n])
    return doc, data[20 + n:]


def normal_part(part):
    # Native checkpoint source explicitly fills omitted rotation with zero.
    return {**part, "rotation": part.get("rotation", [0.0, 0.0, 0.0])}


def index_nodes(doc):
    nodes = doc["nodes"]
    roots = doc["scenes"][doc.get("scene", 0)]["nodes"]
    require(len(roots) == len(nodes) and set(roots) == set(range(len(nodes))), "all components must be unique root nodes")
    names = {}
    for i, n in enumerate(nodes):
        require(not n.get("children") and n["name"] not in names, "hierarchical/duplicate component names unsupported")
        require(isinstance(n.get("mesh"), int) and 0 <= n["mesh"] < len(doc["meshes"]), "missing node mesh")
        names[n["name"]] = i
    return names


def pbr_from_source(m):
    color = m["color"]
    require(len(color) == 7 and color.startswith("#"), "unsupported source PBR color")
    def linear(n):
        v = int(n, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return {"baseColorFactor": [linear(color[i:i + 2]) for i in (1, 3, 5)] + [1.0],
            "metallicFactor": m["metallic"], "roughnessFactor": m["roughness"]}


def matches_source_pbr(actual, expected):
    # Platform pow implementations can round the sRGB conversion one float apart.
    rgb = actual.get("baseColorFactor")
    reference = expected["baseColorFactor"]
    if not isinstance(rgb, list) or len(rgb) != 4 or rgb[3] != reference[3]:
        return False
    return (dict(actual, baseColorFactor=reference) == expected
            and all(type(a) in (float, int) and
                    a in (b, math.nextafter(b, 0.0), math.nextafter(b, 1.0))
                    for a, b in zip(rgb[:3], reference[:3])))


def checked_world_matrix(n, expected, name):
    x, y, z, w = n["rotation"]
    r = [[1-2*y*y-2*z*z, 2*x*y-2*z*w, 2*x*z+2*y*w],
         [2*x*y+2*z*w, 1-2*x*x-2*z*z, 2*y*z-2*x*w],
         [2*x*z-2*y*w, 2*y*z+2*x*w, 1-2*x*x-2*y*y]]
    actual = [[r[i][j]*n["scale"][j] for j in range(3)] + [n["translation"][i]]
              for i in range(3)] + [[0, 0, 0, 1]]
    err = max(abs(actual[i][j] - expected[i][j]) for i in range(4) for j in range(4))
    require(err <= 1e-10, f"native world transform mismatch: {name}")
    return err


def map_part(doc, names, part, reopened):
    name = part["name"]
    i = names[name]
    n = doc["nodes"][i]
    source = n["extras"]["arachnePart"]
    expect = {"id": sha(name.encode()), "shape": part["shape"], "size": part["size"], "bevel": part.get("bevel"), "radius": part.get("radius")}
    require(all(source.get(k) == v for k, v in expect.items()), f"source metadata mismatch: {name}")
    require(reopened["sourcePart"] == source and reopened["mesh"] == n["mesh"], f"archived reopen metadata mismatch: {name}")
    require(n["translation"] == part["position"] == reopened["worldPosition"], f"translation mismatch: {name}")
    mids = sorted({p["material"] for p in doc["meshes"][n["mesh"]]["primitives"]})
    require([doc["materials"][m]["name"] for m in mids] == [part["material"]["name"]] == reopened["materials"], f"material mismatch: {name}")
    return i, mids, checked_world_matrix(n, reopened["worldMatrix"], name)


def archived_teaching(tutorial, source, lesson, lesson_sha, steps, chapters, stages, doc, batches):
    """Rejoin the published teaching data, never regenerate candidate operations."""
    guide, guide_sha = read_hashed_json(tutorial, "guide-data.json")
    require(guide.get("sourceLessonSha256") == lesson_sha, "guide/lesson hash mismatch")
    require({k: v for k, v in guide.items() if k not in {"stages", "sourceLessonSha256", "perPartReplayVerified"}}
            == {k: v for k, v in lesson.items() if k != "stages"}, "guide/lesson metadata differs")
    verified = guide.get("perPartReplayVerified")
    require(type(verified) is bool, "missing historical part replay status")
    require(len(guide["stages"]) == len(lesson["stages"]) == len(stages), "teaching stage count mismatch")
    require(lesson["partActions"] == lesson["finalPartCount"] == len(steps), "teaching total mismatch")
    require(lesson["finalNativeGLBSha256"] == stages[-1]["glbSha256"], "teaching geometry hash mismatch")
    require(lesson["guiVerifiedAlternativeStages"] == 0, "unsupported historical GUI proof alternative")
    by_chapter = {}
    for step in steps:
        by_chapter.setdefault(step["chapter"], []).append(step)
    menu_count = 0
    used_micro = set()
    for st, ls, gs, chapter in zip(stages, lesson["stages"], guide["stages"], chapters, strict=True):
        i = chapter["index"]
        require(all(ls[k] == st[k] for k in ("index", "title", "kind", "active", "source", "partCount", "revision"))
                and ls["nativeGLBSha256"] == st.get("glbSha256"), f"teaching chapter binding mismatch: {i}")
        require({k: v for k, v in gs.items() if k != "parts"} == {k: v for k, v in ls.items() if k != "parts"},
                f"guide/lesson chapter differs: {i}")
        cue = st.get("cue", "")
        require(isinstance(cue, str) and gs.get("cue", cue) == cue, f"teaching chapter cue mismatch: {i}")
        chapter["chapterCue"] = cue
        group = by_chapter.get(i, [])
        require(len(group) == len(ls["parts"]) == len(gs["parts"]), f"teaching chapter parts count mismatch: {i}")
        lmap = {x["part"]["name"]: x for x in ls["parts"]}
        gmap = {x["part"]["name"]: x for x in gs["parts"]}
        require(set(lmap) == set(gmap) == {x["name"] for x in group}, f"teaching chapter part names mismatch: {i}")
        for step in group:
            name = step["name"]
            l, g = lmap[name], gmap[name]
            require({k: v for k, v in g.items() if k != "singlePartCLI"} == l, f"guide/lesson part differs: {name}")
            require(l["part"] == step["params"] and l["task"] == "add", f"teaching native params mismatch: {name}")
            node = doc["nodes"][step["node"]]
            prims = doc["meshes"][node["mesh"]]["primitives"]
            geo = {"mesh": node["mesh"],
                   "sourcePart": node["extras"]["arachnePart"],
                   "vertexCount": sum(doc["accessors"][p["attributes"]["POSITION"]]["count"] for p in prims),
                   "triangles": sum(doc["accessors"][p["indices"]]["count"] // 3 for p in prims),
                   "attributes": sorted({a for p in prims for a in p["attributes"]}),
                   "materials": [doc["materials"][p["material"]]["name"] for p in prims]}
            require(l["geometry"] == geo, f"teaching native mesh evidence mismatch: {name}")
            cli = g["singlePartCLI"]
            member = cli["input"]
            require(re.fullmatch(r"micro/[0-9]+\.json", member) is not None and cli["part"] == name and cli["kind"] == "part add"
                    and cli["argv"] == ["--json", "part", "add", "--file", "state.json", "--from", member]
                    and cli["shell"] == "arachne " + shlex.join(cli["argv"]) and member not in used_micro,
                    f"unsafe teaching standalone CLI recipe: {name}")
            used_micro.add(member)
            raw = tutorial.read(member)
            require(sha(raw) == cli["sha256"] and json.loads(raw) == [step["rawParams"]], f"teaching standalone CLI payload mismatch: {name}")
            gui = l["gui"]
            require(gui["status"] == "candidate-not-executed" and "keys" not in gui
                    and gui["material"]["status"] == "not-verified", f"unsupported GUI evidence promotion: {name}")
            menu_count += bool(gui["menu"])
            batch_index = step["provenance"]["batch"]
            # The chapter commands preserve the native per-batch original order;
            # commandIndices must bind this part to that exact native payload.
            ordinal = [j for j, cmd in enumerate(ls["commands"]) if name in cmd["targets"]]
            require(ordinal == l["commandIndices"] and len(ordinal) == 1
                    and batches[batch_index]["chapter"] == i and batches[batch_index]["ordinal"] == ordinal[0], f"teaching native command target mismatch: {name}")
            step["gui"] = gui
            step["chapterCue"] = cue
            step["teaching"] = {"geometry": l["geometry"], "tessellation": l["tessellation"],
                                "singlePartCLI": cli, "commandIndices": ordinal,
                                "perPartReplayVerified": verified, "status": gui["status"]}
    # Historical per-part success is evidence, not a claim in guide-data.
    # Require the exact verified replay report whenever the guide claims success.
    micro, micro_sha = read_hashed_json(tutorial, "micro-lesson.json")
    require(micro["referenceLessonSha256"] == lesson_sha
            and micro["finalReferenceGLBSha256"] == lesson["finalNativeGLBSha256"]
            and micro["nativeCommands"] == len(steps) + 1
            and micro["partAddCommands"] == len(steps)
            and len(micro["stages"]) == len(chapters), "single-part native plan binding mismatch")
    report_name = "micro-replay-report.json"
    report_raw = tutorial.read(report_name) if report_name in tutorial.namelist() else None
    report = json.loads(report_raw) if report_raw is not None else None
    require(verified == bool(report and report.get("status") == "passed"),
            "historical individual replay status lacks matching passed report")
    if verified:
        require(report["lessonSha256"] == lesson_sha and report["microLessonSha256"] == micro_sha
                and report["finalGLBSha256"] == lesson["finalNativeGLBSha256"]
                and report["nativeCommands"] == len(steps) + 1
                and report["finalRevision"] == report["finalPartCount"] == len(steps)
                and report["finalGLBExact"] is True and report["archiveEditableExact"] is True
                and len(report["stages"]) == len(chapters), "historical individual replay report binding mismatch")
        source_copy = "final/micro/micro-replay-report.json"
        if source_copy in source.namelist():
            require(json.loads(source.read(source_copy)) == report, "native micro replay duplicate reports differ")
    seen_parts = 0
    for c, m in zip(chapters, micro["stages"], strict=True):
        i = c["index"]
        require(m["stage"] == i and m["title"] == c["title"] and m["referencePartCount"] == c["endPartCount"],
                f"single-part plan chapter mismatch: {i}")
        if i == 0:
            require(len(m["commands"]) == 1 and m["commands"][0]["kind"] == "project create"
                    and m["commands"][0]["argv"] == lesson["stages"][0]["commands"][0]["argv"], "single-part plan create mismatch")
        else:
            require(m["commands"] == [s["teaching"]["singlePartCLI"] for s in by_chapter[i]],
                    f"single-part plan operation mismatch: {i}")
        if verified:
            r = report["stages"][i]
            require(r["index"] == i and r["title"] == c["title"] and r["revision"] == r["nativePartCount"] == c["endPartCount"]
                    and r["designExactExceptRevision"] is True and len(r["receipts"]) == len(m["commands"]),
                    f"historical individual replay checkpoint mismatch: {i}")
            for j, (cmd, rec) in enumerate(zip(m["commands"], r["receipts"], strict=True)):
                expected = seen_parts + j + (1 if i > 0 else 0)
                require(rec["argv"] == cmd["argv"] and rec["receipt"]["revision"] == rec["receipt"]["partCount"] == expected,
                        f"historical individual replay receipt mismatch: {i}/{j}")
        seen_parts = c["endPartCount"]
    return {"perPartReplayVerified": verified, "menuCandidateCount": menu_count,
            "lessonSha256": lesson_sha, "guideSha256": guide_sha,
            "microLessonSha256": micro_sha, "microReplayReportSha256": sha(report_raw) if report_raw is not None else None}


def archived_scene_settings(archive, glb_sha):
    report = read_json(archive, "project-report.json")
    manifest, manifest_sha = read_hashed_json(archive, "editable/manifest.json")
    registration, registration_sha = read_hashed_json(archive, "registration/registration.json")
    metadata = read_json(archive, "registration/metadata.json")
    require(report["fileSha256"]["editable/manifest.json"] == manifest_sha
            and report["fileSha256"]["registration/registration.json"] == registration_sha
            and report["registration"]["files"]["registration/model.glb"] == glb_sha
            and manifest["geometry"]["modelSha256"] == metadata["source_sha256"] == glb_sha, "ARCD render metadata binding mismatch")
    paint = manifest["paint"]
    cam, lighting = paint.get("renderCamera"), paint.get("renderLighting")
    require(isinstance(cam, dict) and isinstance(lighting, dict) and lighting.get("lights"), "missing native render settings")
    return {"renderCamera": cam, "renderLighting": lighting,
            "registration": registration,
            "editableManifestSha256": manifest_sha, "registrationSha256": registration_sha}


def safe_scene_id(value):
    """An opaque catalog ID, not a path; use the same guard in CLI/API callers."""
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", value) is not None,
            "invalid scene id")
    return value


def derive(root, scene, out):
    scene = safe_scene_id(scene)
    base = Path(root) / BASE
    catalog = json.loads((base / "catalog.json").read_text(encoding="utf-8"))
    works = [w for w in catalog["works"] if w["id"] == scene]
    require(len(works) == 1, "unknown/duplicate catalog scene")
    work = works[0]
    inputs = {name: work["files"][name] for name in ("source.zip", "scene.arcd", "tutorial.zip")}
    with checked_archive(base, work, "source.zip") as source, checked_archive(base, work, "scene.arcd") as archive:
        glb = archive.read("registration/model.glb")
        glb_sha = sha(glb)
        doc, binary = parse_glb(glb)
        names = index_nodes(doc)
        tr, trajectory_sha = read_hashed_json(source, TRAJECTORY + "trajectory.json")
        stages = tr["stages"]
        require(len(stages) == work["chapters"] + 1 and len(names) == work["parts"], "catalog chapter/part count mismatch")
        opaque_reopen = read_json(source, TRAJECTORY + "verification.json")["reopened"]["receipt"]
        reopened = {p["name"]: p for p in opaque_reopen["parts"]}
        require(len(reopened) == opaque_reopen["partCount"] == len(names) and set(reopened) == set(names), "historical reopen names/part count mismatch")
        # Earlier published archive N19 has no source cumulative design snapshots.
        # Its companion tutorial includes them and binds itself to this exact trajectory.
        needs_tutorial = any(TRAJECTORY + leaf(st["designFile"]) not in source.namelist() for st in stages)
        tutorial = checked_archive(base, work, "tutorial.zip")
        try:
            lesson, lesson_sha = read_hashed_json(tutorial, "lesson.json")
            require(lesson["referenceTrajectorySha256"] == trajectory_sha and len(lesson["stages"]) == len(stages), "tutorial trajectory binding mismatch")
            steps = []
            max_transform_error = 0.0
            cumulative = []
            seen = set()
            batches = []
            chapters = []
            revision = -1
            for i, st in enumerate(stages):
                require(st["index"] == i and st["kind"] == ("empty" if i == 0 else "add"), f"unsupported native stage: {i}")
                active = []
                for ci, c in enumerate(st["commands"]):
                    revision += 1
                    a = c["argv"]
                    receipt = c["receipt"]
                    require(receipt["revision"] == revision and c.get("reply", receipt) == receipt, f"native receipt mismatch: {i}/{ci}")
                    batch = {"chapter": i, "ordinal": ci, "record": f"{TRAJECTORY}trajectory.json#/stages/{i}/commands/{ci}", "argv": a, "receipt": receipt}
                    if i == 0:
                        require(ci == 0 and a[:3] == ["--json", "project", "create"] and receipt["partCount"] == 0, "invalid create")
                    else:
                        require(len(a) == 7 and a[:3] == ["--json", "part", "add"] and a[3:6] == ["--file", "room.json", "--from"], f"unsupported native command: {i}/{ci}")
                        file = TRAJECTORY + leaf(a[-1])
                        parts, payload_sha = read_hashed_json(source, file)
                        require(isinstance(parts, list) and parts, f"empty batch: {file}")
                        if lesson:
                            alt = lesson["stages"][i]["commands"][ci]
                            require(alt["sourceArgv"] == a and alt["expectedReceipt"] == receipt and alt["inputs"][0]["sha256"] == payload_sha, "tutorial batch/source receipt mismatch")
                        batch.update(payload=file, payloadSha256=payload_sha, partCount=len(parts))
                        for r, part in enumerate(parts):
                            name = part["name"]
                            require(name not in seen, f"duplicate native payload name: {name}")
                            seen.add(name)
                            active.append(name)
                            cumulative.append(normal_part(part))
                            node, mats, transform_error = map_part(doc, names, part, reopened[name])
                            max_transform_error = max(max_transform_error, transform_error)
                            steps.append({"node": node, "chapter": i, "chapterTitle": st["title"], "name": name,
                                          "params": normal_part(part), "rawParams": part, "materialIndices": mats,
                                          "provenance": {"batch": len(batches), "row": r, "source": file, "historicalRevision": revision},
                                          "status": "derived-from-native-batch; not original individual capture or verified GUI"})
                    require(receipt["partCount"] == len(steps), "native cumulative part count mismatch")
                    batches.append(batch)
                require(active == st["active"] and len(steps) == st["partCount"] and revision == st["revision"], f"native stage mismatch: {i}")
                snapshot_member = TRAJECTORY + leaf(st["designFile"])
                snapshot_archive = source
                snapshot_name = "source.zip"
                if snapshot_member not in source.namelist():
                    require(lesson is not None, f"missing checkpoint: {i}")
                    alt = lesson["stages"][i]
                    require(alt["index"] == i and alt["revision"] == revision and alt["active"] == active and alt["partCount"] == len(steps) and alt["nativeGLBSha256"] == st.get("glbSha256"), f"tutorial checkpoint binding mismatch: {i}")
                    snapshot_member = alt["expectedDesign"]
                    require(snapshot_member == f"expected/{i:03d}.json", "unsafe checkpoint path")
                    snapshot_archive = tutorial
                    snapshot_name = "tutorial.zip"
                sd = snapshot_archive.read(snapshot_member)
                snapshot = json.loads(sd)
                require(snapshot["revision"] == revision and snapshot["parts"] == cumulative, f"native cumulative snapshot differs: {i}")
                chapters.append({"index": i, "title": st["title"], "partCount": len(active), "endPartCount": len(steps),
                                 "revision": revision, "sourceSnapshot": f"{snapshot_name}:{snapshot_member}",
                                 "sourceSnapshotSha256": sha(sd), "historicalGLBSha256": st.get("glbSha256")})
            require(len(steps) == len(names) == work["parts"] and seen == set(names), "unmapped final native nodes")
            require(len({s["node"] for s in steps}) == len(names), "duplicate node mapping")
            # Geometry is the actual original GLB, not rebuilt from the recipe.
            annex = None
            if "final/derived-glass-proof.json" in source.namelist():
                p = read_json(source, "final/derived-glass-proof.json")
                require(p["sourceGLBSha256"] == stages[-1]["glbSha256"] and p["derivedGLBSha256"] == glb_sha and p["archiveSha256"] == work["files"]["scene.arcd"]["sha256"] and p["binaryChunkSha256"] == sha(binary), "derived glass hash mismatch")
                require(p["geometryAndTransformsUnchanged"] and p["nativeArchiveRegistrationExact"] and p["nativeSourcePartMetadataPresent"] and p["nativeARCDReopenedParts"] == len(steps) and p["changedMaterialSlots"] == 1, "glass derivation proof insufficient")
                slots = [m for m, v in enumerate(doc["materials"]) if v["name"] == p["glassSlot"]]
                require(len(slots) == 1, "ambiguous glass material")
                slot = slots[0]
                material = doc["materials"][slot]
                ext = material["extensions"]["KHR_materials_transmission"]["transmissionFactor"]
                require(ext == p["transmission"] and material["pbrMetallicRoughness"]["roughnessFactor"] == p["roughness"], "derived glass material mismatch")
                affected = [s for s in steps if slot in s["materialIndices"]]
                require(affected and len(affected) == chapters[-1]["partCount"] and all(s["chapter"] == chapters[-1]["index"] for s in affected), "glass parts not last source stage")
                # The exact earlier PBR color source and roughness are available in parts.
                opaque = affected[0]["params"]["material"]
                require(all(s["params"]["material"] == opaque for s in affected), "mixed opaque glazing material")
                final_reopen = read_json(source, "final/glass-reopen-parts.json")
                by_name = {x["name"]: x for x in final_reopen["parts"]}
                require(final_reopen["partCount"] == len(steps) and by_name == reopened, "derived and opaque native reopen metadata differs")
                annex = {"chapter": len(stages), "chapterTitle": "玻璃透射派生与原生导入", "kind": "material-transform-not-native-part-add",
                         "materialIndex": slot, "nodeIndices": [s["node"] for s in affected], "opaqueMaterial": opaque, "opaqueMaterialPbrLinear": pbr_from_source(opaque),
                         "derivedMaterial": material, "proof": p, "status": "single-slot glTF derivation then native import; not verified UI material edit"}
            else:
                require(glb_sha == stages[-1]["glbSha256"], "final native GLB does not match trajectory")
            # Compare numeric PBR, not only material name for all opaque original
            # slots. Exactly one documented material derivation is exempt.
            for s in steps:
                expected_pbr = pbr_from_source(s["params"]["material"])
                for mi in s["materialIndices"]:
                    if annex and mi == annex["materialIndex"]:
                        continue
                    actual_pbr = doc["materials"][mi]["pbrMetallicRoughness"]
                    require(matches_source_pbr(actual_pbr, expected_pbr), f"source numeric PBR mismatch: {s['name']}")
            teaching = archived_teaching(tutorial, source, lesson, lesson_sha, steps, chapters, stages, doc, batches)
            settings = archived_scene_settings(archive, glb_sha)
            proof = {"schema": SCHEMA, "scene": scene, "catalogInputs": inputs,
                     "glbSha256": glb_sha, "trajectorySha256": trajectory_sha,
                     "parts": len(steps), "chapters": len(chapters) - 1, "nativeBatches": len(batches) - 1,
                     "sourceSnapshotsVerified": len(chapters), "snapshotFallback": needs_tutorial,
                     "shapeCounts": dict(Counter(s["params"]["shape"] for s in steps)),
                     "allOriginalNodeMappingsVerified": True, "worldTransformMaxAbsoluteError": max_transform_error,
                     "allNonDerivedNumericPBRVerified": True, "glassAnnex": annex is not None,
                     "individualReplayPerformed": False, "individualHistoricalFramesAvailable": False,
                     "teaching": teaching, "nativeRenderMetadata": {k: settings[k] for k in ("editableManifestSha256", "registrationSha256")},
                     "note": "Source batch order and original geometry validated; derived reveal not native historical individual recording."}
            data = {"schema": SCHEMA, "title": work["title"], "scene": scene, "coordinateFrame": tr["coordinateFrame"],
                    "steps": steps, "chapters": chapters, "batches": batches, "glassAnnex": annex,
                    "perPartReplayVerified": teaching["perPartReplayVerified"],
                    "sourceArchive": {"path": f"{BASE}/{scene}/scene.arcd", "sha256": inputs["scene.arcd"]["sha256"]},
                    "renderCamera": settings["renderCamera"], "renderLighting": settings["renderLighting"],
                    "registration": settings["registration"]}
        finally:
            if tutorial is not None:
                tutorial.close()
    for name, expected in inputs.items():
        raw = (base / scene / name).read_bytes()
        require(sha(raw) == expected["sha256"] and len(raw) == expected["size"], f"input changed during derivation: {name}")
    output = Path(out)
    # Never overwrite source directories, or even place derived files within them.
    media = base.resolve()
    require(not output.resolve().is_relative_to(media), "output must not be inside original gallery assets")
    output.mkdir(parents=True, exist_ok=True)
    (output / "model.glb").write_bytes(glb)
    (output / "steps.json").write_bytes(json_bytes(data))
    proof["stepsSha256"] = sha((output / "steps.json").read_bytes())
    (output / "proof.json").write_bytes(json_bytes(proof))
    return proof


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--scene", required=True, type=safe_scene_id, help="unique published catalog scene id")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(derive(a.root, a.scene, a.out), ensure_ascii=False))


if __name__ == "__main__":
    main()
