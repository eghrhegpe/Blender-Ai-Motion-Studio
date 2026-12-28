#!/usr/bin/env python3
"""A small transferable N29 exercise, keeping the immutable lesson source intact.

The exercise changes the number of pleats, not the original garment silhouette
profile, native construction route, or palette. Prepare writes a readable
derivative of the five pinned source files; run actually invokes Arachne and
checks the exported GLB, never a substitute mesh. No release is produced.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import struct
import zipfile
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "courses/n29-native-pleated-skirt"
CONTROL_GLB = "27329197614e597d911db32dcd67de8df7af0afbee4cc3e17b0e6e74c6b311d3"
PINS = {
    "create_skirt.py": "58f5b7a536d979ee11cbc17106a3cd5cc790ce65f1df565194a79850374a7ee5",
    "native_studio.py": "2b1f106542d6fcfbd9f3fe250dd1f4573888b7d94e2a7ddc255dc74b0f7234bb",
    "native_rows.mjs": "c9890d3a0a7e8b10fd4cc74fa88d05c9823bf6e4598c939f46a59e215e1e5199",
    "face_rows.mjs": "2b282a6f1a4d71d833a90cfdb9bf7c00caceda5486bbc6b275db99863cf7e0ee",
    "validate_skirt.py": "54d37a1f5f4ccb7a36c024c801c3bb8551ceaf879069b9ccf43f326bf2391bf0",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected one pinned source expression: {old}")
    return source.replace(old, new, 1)


def derived_sources(pleats):
    if type(pleats) is not int or pleats not in (12, 16):
        raise ValueError("Exercise supports 12 pleats and original 16 as a control")
    original = {name: (SOURCE / name).read_bytes() for name in PINS}
    if {name: digest(raw) for name, raw in original.items()} != PINS:
        raise ValueError("N29 original source changed; review this exercise against the new source")
    files = original.copy()
    create = original["create_skirt.py"].decode()
    for old, new in (
        ("PLEATS=16", f"PLEATS={pleats}"),
        ("加深16个真实折返", "加深{PLEATS}个真实折返"),
        ("'加深{PLEATS}个真实折返", "f'加深{PLEATS}个真实折返"),
        ("分配64个实际面组", "分配{SEG}个实际面组"),
        ("'下摆织带：分配{SEG}", "f'下摆织带：分配{SEG}"),
        ("N29 SEABREEZE 海风百褶裙", f"N29 SEABREEZE 海风百褶裙 · {pleats}褶迁移实验"),
    ):
        create = replace_once(create, old, new)
    files["create_skirt.py"] = create.encode()
    verify = original["validate_skirt.py"].decode()
    for old, new in (
        (" p,f,mat=meshes[0];bp,bf,_=meshes[1]",
         " p,f,mat=meshes[0];bp,bf,_=meshes[1]\n pleats=design['pleats'];assert type(pleats) is int and pleats in (12,16) and design['verticesPerPleat']==4\n segments=4*pleats"),
        ("len(design['profile'])*64", "len(design['profile'])*segments"),
        ("(len(design['profile'])-1)*128", "(len(design['profile'])-1)*2*segments"),
        ("mat['Sea-glass braid']==mat['Soft ivory detail']==128", "mat['Sea-glass braid']==mat['Soft ivory detail']==2*segments"),
        ("(np.flatnonzero(adv<0)==np.arange(1,64,4)).all()", "np.array_equal(np.flatnonzero(adv<0),np.arange(1,segments,4))"),
    ):
        verify = replace_once(verify, old, new)
    files["validate_skirt.py"] = verify.encode()
    manifest = {"kind": "source-derivative-not-execution", "original": PINS,
                "pleats": pleats, "verticesPerPleat": 4,
                "derived": {name: digest(raw) for name, raw in files.items()}}
    return files, manifest


def prepare(out, pleats):
    out = out.resolve()
    if out.is_relative_to(SOURCE):
        raise ValueError("Never write derivatives into the immutable original course")
    files, manifest = derived_sources(pleats)
    out.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        (out / name).write_bytes(raw)
    (out / "exercise-source.json").write_text(json.dumps(manifest, indent=2)+"\n")
    return manifest


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_result(out, source, pleats, runtime):
    actual = json.loads((out/"geometry-check.json").read_text())
    report = json.loads((out/"report.json").read_text())
    design = json.loads((out/"design.json").read_text())
    history = json.loads((out/"native-history.json").read_text())
    replay = json.loads((out/"replay.json").read_text())
    final = (out/"final.glb").read_bytes()
    archive = (out/"final.arcd").read_bytes()
    with zipfile.ZipFile(out/"final.arcd") as z:
        require(z.testzip() is None and z.read("registration/model.glb") == final,
                "Archive embedded final GLB differs")
    require(actual["status"] == "pass" and report["nativeStackLength"] == 12
            and actual["foldbacksEachRing"] == [pleats]*11 and design["pleats"] == pleats
            and actual["minSampledSkirtWaistbandClearanceMm"] > 0
            and digest(final) == report["finalGlbSha256"]
            and digest(archive) == report["finalArchiveSha256"]
            and (out/"checkpoints/012.glb").read_bytes() == final
            and digest((out/"checkpoints/000.glb").read_bytes()) == report["initialSha256"],
            "Actual native result does not match exercise")
    require(replay["finalByteExact"] is True and replay["sourceGLBSha256"] == digest(final)
            and replay["recipeOperations"] == 12 and replay["storedMatrixFrames"] == 0
            and len(history) == len(replay["rows"]) == len(report["steps"]) == 12,
            "Actual archive history/replay differs")
    prior = report["initialSha256"]
    for i, (h, r, a) in enumerate(zip(history, replay["rows"], report["steps"], strict=True), 1):
        checkpoint = (out/f"checkpoints/{i:03}.glb").read_bytes()
        require(r["index"] == a["index"] == a["revision"] == i
                and h == r["operation"] and h["type"] == a["operation"]
                and r["before"] == prior and r["sha256"] == a["sha256"] == digest(checkpoint)
                and (out/"states"/f"state-{i:03}.glb").read_bytes() == checkpoint,
                "Actual independently replayed checkpoint differs")
        prior = r["sha256"]
    require(final[:4] == b"glTF", "Invalid final GLB")
    doc = json.loads(final[20:20+struct.unpack_from("<I", final, 12)[0]])
    require(len(doc["nodes"]) == 4 and all(set(n) == {"name", "mesh"} for n in doc["nodes"]),
            "Original validator expects untransformed garment nodes")
    for name, color in design["palette"].values():
        rgba = [m["pbrMetallicRoughness"]["baseColorFactor"] for m in doc["materials"]
                if m.get("name") == name]
        srgb = [int(color[j:j+2],16)/255 for j in (1,3,5)]
        expected = [(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for v in srgb]+[1]
        require(len(rgba)==1 and len(rgba[0])==4 and all(math.isclose(a,b,abs_tol=1e-7)
                    for a,b in zip(rgba[0],expected,strict=True)), "Actual palette differs")
    require(pleats != 16 or digest(final) == CONTROL_GLB, "Original 16-pleat GLB control differs")
    require({name:digest((SOURCE/name).read_bytes()) for name in PINS} == PINS,
            "Original source changed during exercise")
    result = {"kind": "independent-native-experiment", "source": source, "actual": actual,
              "runtime": {"version": runtime["version"], "sourceCommit": runtime["sourceCommit"]},
              "nativeOperations": 12, "replayedCheckpointsByteExact": 12,
              "original16ControlGlbByteExact": pleats == 16,
              "finalGlbSha256": digest(final), "finalArchiveSha256": digest(archive),
              "heroSha256": digest((out/"hero.png").read_bytes()),
              "replayReportSha256": digest((out/"replay.json").read_bytes())}
    (out/"exercise-result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n")
    return result


def run(out, work, runtime, pleats):
    if out.resolve().is_relative_to(SOURCE):
        raise ValueError("Never write results into the immutable original course")
    # The historical source uses assert for its geometry checks; never inherit
    # -O/PYTHONOPTIMIZE into those subprocesses.
    env = {k:v for k,v in os.environ.items() if k != "PYTHONOPTIMIZE"}
    descriptor = json.loads(subprocess.check_output([sys.executable,
        str(ROOT/"scripts/arachne_runtime.py"), "--runtime-dir",str(runtime)], env=env))
    require(descriptor["platform"] == "linux-x64", "Historical N29 authoring helper requires Linux")
    runtime = Path(descriptor["resources"])
    source = prepare(work, pleats)
    subprocess.run([sys.executable, str(work/"create_skirt.py"), "--runtime", str(runtime),
                    "--out", str(out)], check=True, env=env)
    subprocess.run([sys.executable, str(work/"validate_skirt.py"), str(out)], check=True, env=env)
    with (out/"replay.json").open("xb") as f:
        subprocess.run([descriptor["node"], str(Path(__file__).with_name("replay.mjs")),
                        str(runtime), str(out/"final.glb"), str(out/"states")],
                       stdout=f, check=True, env=env)
    verify_result(out, source, pleats, descriptor)
    subprocess.run([descriptor["node"], str(Path(__file__).with_name("capture.mjs")),
                    str(runtime), str(out), "fitted-low-oblique"], check=True, env=env)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pleats", type=int, choices=[12,16], default=12)
    p.add_argument("--source-dir", type=Path, required=True)
    p.add_argument("--runtime", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if bool(args.runtime) != bool(args.out):
        p.error("--runtime and --out must be supplied together")
    if args.runtime:
        run(args.out.resolve(), args.source_dir.resolve(), args.runtime.resolve(), args.pleats)
    else:
        print(json.dumps(prepare(args.source_dir.resolve(), args.pleats), indent=2))
