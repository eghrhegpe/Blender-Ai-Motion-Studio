#!/usr/bin/env python3
"""Build a portable two-variant exercise from actual Arachne captures.

This is an experiment worksheet, not another production renderer or release.
The original course's film and release registry remain unchanged.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys

from skirt_transfer import ROOT, digest, require, verify_result, derived_sources, PINS, CONTROL_GLB
sys.path.insert(0, str(ROOT))
from scripts.archive_recipe_parameters import recipe_parameter_card
from native_transfer_worksheet import write_worksheet


def load_case(root, source_dir, n, out):
    manifest = json.loads((source_dir/"exercise-source.json").read_text())
    expected, expected_manifest = derived_sources(n)
    require(manifest == expected_manifest and all(
                (source_dir/name).read_bytes() == raw for name, raw in expected.items()),
            "Derivative source mismatch")
    cap = json.loads((root/"native/capture.json").read_text())
    result = verify_result(root, manifest, n, cap["runtime"])
    rep = json.loads((root/"report.json").read_text())
    replay = json.loads((root/"replay.json").read_text())
    require(cap["status"] == "passed" and cap["profile"] == "fitted-low-oblique"
            and cap["sourceGLBSha256"] == result["finalGlbSha256"]
            and len(cap["rows"]) == 12, "Capture source mismatch")
    out.mkdir()
    (out/"frames").mkdir()
    (out/"source").mkdir()
    for name in (*PINS, "exercise-source.json"):
        shutil.copyfile(source_dir/name, out/"source"/name)
    for name in ("final.arcd","final.glb","design.json","geometry-check.json","exercise-result.json",
                 "replay.json","native-history.json","hero.png","report.json"):
        shutil.copyfile(root/name, out/name)
    shutil.copyfile(root/"native/capture.json", out/"capture.json")
    # Store every independently bound native PNG and its exact authoring
    # checkpoint. No reconstruction by hiding final geometry.
    (out/"checkpoints").mkdir()
    shutil.copyfile(root/"checkpoints/000.glb", out/"checkpoints/000.glb")
    rows = []
    lines = (source_dir/"create_skirt.py").read_text().splitlines()
    for i,(capture, step, saved) in enumerate(zip(cap["rows"],replay["rows"],rep["steps"],strict=True),1):
        name = f"state-{i:03}.png"
        native = root/"native"/name
        checkpoint = root/f"checkpoints/{i:03}.glb"
        require(capture["index"] == step["index"] == saved["index"] == i
                and capture["file"] == name and digest(native.read_bytes()) == capture["nativeCaptureSha256"]
                and capture["inputSha256"] == step["sha256"] == digest(checkpoint.read_bytes()),
                "Captured frame is not linked to the exact checkpoint")
        require(saved["sourceFile"] == "create_skirt.py" and 1 <= saved["sourceLine"] <= len(lines),
                "Author source line unavailable")
        shutil.copyfile(native,out/"frames"/name)
        shutil.copyfile(checkpoint,out/"checkpoints"/checkpoint.name)
        line=saved["sourceLine"]
        card=recipe_parameter_card(step["operation"])
        parameters=card["parameters"] if card else []
        parts=step["operation"].get("parts")
        if step["operation"]["type"]=="assignMaterial" and parts:
            parameters.append("选区三角记录 "+str(sum(len(p["selected"]) for p in parts)))
        context=[f"{item['line']}: {lines[item['line']-1]}" for item in saved["sourceCallStack"]
                 if item["file"]=="create_skirt.py" and item["function"]!="<module>"]
        rows.append({"state":i,"label":saved["label"],"sourceLine":line,"source":context,
                     "parameters":parameters,"triangles":capture["triangleCount"],"frame":name})
    return {"directory":f"v{n}","label":f"{n} 褶","sourceHref":f"v{n}/source/create_skirt.py","pleats":n,"rows":rows,"geometry":result["actual"],
            "finalGlbSha256":result["finalGlbSha256"]}



def build(out, result16, source16, result12, source12):
    out.mkdir(parents=True,exist_ok=False)
    cameras=[json.loads((p/"native/capture.json").read_text())["cameraPlan"]["camera"]
             for p in (result16,result12)]
    require(cameras[0]==cameras[1], "Comparison requires the same fitted camera")
    cases=[load_case(root,src,n,out/f"v{n}") for n,root,src in
           ((16,result16,source16),(12,result12,source12))]
    require(cases[0]["finalGlbSha256"]==CONTROL_GLB,"16 pleat control differs")
    write_worksheet(out,title="同一件裙子，为什么可以有 12 或 16 褶？",
        eyebrow="ARACHNE / 原生建模知识迁移 · 离线实验",
        intro="两种版本都从空工程实际执行了12次原生事务。16褶控制最终GLB与公开原作品逐字节一致；两组共用同一低角度相机。每一步都是实际独立回放后的原生视口。",
        cases=cases,stages=[r["label"] for r in cases[0]["rows"]],
        notes=[("先自己计算：12褶需要多少逻辑点与三角面？",
                ["11道截面，每褶4点，环间10条面带。48×11=528裙身逻辑点；10×48×2=960三角面，两条真实织带各96三角面。腰头圆周分段也随之变化。",
                 "第1步看放样分段；第3步看折返；第5、6步看真实选区。"]),
               ("为什么这不是假百褶？",["每褶有一个沿环反向推进的边段，不只是半径起伏。两组11环的实际折返、70环间截面、25重叠截面均验证；采样最小腰部间隙3.228 / 3.154mm。非连续碰撞、人体适配或GUI实测证明。"])],
        original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n29-native-pleated-skirt/index.html")
    (out/"README.txt").write_text("解压全部目录后打开 index.html。实际原生步骤与源码、可编辑ARCD、GLB、独立回放证据一起保存。\n",encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ("out","result16","source16","result12","source12"):
        p.add_argument("--"+flag, type=Path, required=True)
    a=p.parse_args()
    build(**vars(a))
