#!/usr/bin/env python3
"""Derive an educational part-by-part order from archived native batch records.

No modeling or GUI replay takes place here. The emitted GLB is the original
registration/model.glb; steps use its verified nodes for derived visualizations.
"""
import argparse
from collections import Counter
import hashlib
import json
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
    archive = zipfile.ZipFile(path)
    require(len(archive.namelist()) == len(set(archive.namelist())), f"duplicate archive entries: {name}")
    require(archive.testzip() is None, f"invalid archive CRC: {name}")
    return archive


def read_json(archive, name):
    return json.loads(archive.read(name))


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


def derive(root, scene, out):
    base = Path(root) / BASE
    catalog = json.loads((base / "catalog.json").read_text())
    works = [w for w in catalog["works"] if w["id"] == scene]
    require(len(works) == 1, "unknown/duplicate catalog scene")
    work = works[0]
    inputs = {name: work["files"][name] for name in ("source.zip", "scene.arcd")}
    with checked_archive(base, work, "source.zip") as source, checked_archive(base, work, "scene.arcd") as archive:
        glb = archive.read("registration/model.glb")
        doc, binary = parse_glb(glb)
        names = index_nodes(doc)
        raw_t = source.read(TRAJECTORY + "trajectory.json")
        tr = json.loads(raw_t)
        stages = tr["stages"]
        require(len(stages) == work["chapters"] + 1 and len(names) == work["parts"], "catalog chapter/part count mismatch")
        opaque_reopen = read_json(source, TRAJECTORY + "verification.json")["reopened"]["receipt"]
        reopened = {p["name"]: p for p in opaque_reopen["parts"]}
        require(len(reopened) == opaque_reopen["partCount"] == len(names) and set(reopened) == set(names), "historical reopen names/part count mismatch")
        # Earlier published archive N19 has no source cumulative design snapshots.
        # Its companion tutorial includes them and binds itself to this exact trajectory.
        needs_tutorial = any(TRAJECTORY + leaf(st["designFile"]) not in source.namelist() for st in stages)
        tutorial = checked_archive(base, work, "tutorial.zip") if needs_tutorial else None
        try:
            lesson = read_json(tutorial, "lesson.json") if tutorial else None
            if lesson:
                inputs["tutorial.zip"] = work["files"]["tutorial.zip"]
                require(lesson["referenceTrajectorySha256"] == sha(raw_t) and len(lesson["stages"]) == len(stages), "tutorial trajectory binding mismatch")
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
                        data = source.read(file)
                        parts = json.loads(data)
                        require(isinstance(parts, list) and parts, f"empty batch: {file}")
                        if lesson:
                            alt = lesson["stages"][i]["commands"][ci]
                            require(alt["sourceArgv"] == a and alt["expectedReceipt"] == receipt and alt["inputs"][0]["sha256"] == sha(data), "tutorial batch/source receipt mismatch")
                        batch.update(payload=file, payloadSha256=sha(data), partCount=len(parts))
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
                require(p["sourceGLBSha256"] == stages[-1]["glbSha256"] and p["derivedGLBSha256"] == sha(glb) and p["archiveSha256"] == work["files"]["scene.arcd"]["sha256"] and p["binaryChunkSha256"] == sha(binary), "derived glass hash mismatch")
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
                require(sha(glb) == stages[-1]["glbSha256"], "final native GLB does not match trajectory")
            # Compare numeric PBR, not only material name for all opaque original
            # slots. Exactly one documented material derivation is exempt.
            for s in steps:
                expected_pbr = pbr_from_source(s["params"]["material"])
                for mi in s["materialIndices"]:
                    if annex and mi == annex["materialIndex"]:
                        continue
                    actual_pbr = doc["materials"][mi]["pbrMetallicRoughness"]
                    require(actual_pbr == expected_pbr, f"source numeric PBR mismatch: {s['name']}")
            proof = {"schema": SCHEMA, "scene": scene, "catalogInputs": inputs,
                     "glbSha256": sha(glb), "trajectorySha256": sha(raw_t),
                     "parts": len(steps), "chapters": len(chapters) - 1, "nativeBatches": len(batches) - 1,
                     "sourceSnapshotsVerified": len(chapters), "snapshotFallback": needs_tutorial,
                     "shapeCounts": dict(Counter(s["params"]["shape"] for s in steps)),
                     "allOriginalNodeMappingsVerified": True, "worldTransformMaxAbsoluteError": max_transform_error,
                     "allNonDerivedNumericPBRVerified": True, "glassAnnex": annex is not None,
                     "individualReplayPerformed": False, "individualHistoricalFramesAvailable": False,
                     "note": "Source batch order and original geometry validated; derived reveal not native historical individual recording."}
            data = {"schema": SCHEMA, "title": work["title"], "scene": scene, "coordinateFrame": tr["coordinateFrame"],
                    "steps": steps, "chapters": chapters, "batches": batches, "glassAnnex": annex}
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
    p.add_argument("--scene", required=True, choices=["n19", "n20", "n21"])
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(derive(a.root, a.scene, a.out), ensure_ascii=False))


if __name__ == "__main__":
    main()
