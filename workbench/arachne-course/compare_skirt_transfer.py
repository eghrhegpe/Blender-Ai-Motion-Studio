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
        rows.append({"label":saved["label"],"sourceLine":line,"source":context,
                     "parameters":parameters,"triangles":capture["triangleCount"],"frame":name})
    return {"pleats":n,"rows":rows,"geometry":result["actual"],
            "finalGlbSha256":result["finalGlbSha256"]}


TEMPLATE = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>海风百褶裙 · 12 褶迁移实验</title><style>
*{box-sizing:border-box}body{margin:0;background:#101a20;color:#eaf0ee;font:16px/1.6 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:24px}h1{font-size:clamp(24px,4vw,38px);margin:8px 0}
h2{color:#a6d8cd;margin:0;font-size:20px}small,.muted{color:#a7b8bb}a{color:#a6d8cd}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card,details{border:1px solid #344a50;border-radius:12px;padding:14px;background:#17262c}
img{width:100%;background:#22343d;display:block;object-fit:contain;aspect-ratio:16/9;border-radius:6px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 monospace;min-height:70px;color:#ebd4a4}
button,select{font:inherit;color:#eaf0ee;background:#29494d;border:1px solid #4d7475;padding:7px 13px;border-radius:6px}
button:disabled{opacity:.4}.controls{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0}
details{margin:12px 0}summary{cursor:pointer;color:#a6d8cd}
@media(max-width:600px){main{padding:12px}.grid{grid-template-columns:1fr}}
</style><main><small>ARACHNE / 原生建模知识迁移 · 离线实验</small>
<h1>同一件裙子，为什么可以有 12 或 16 褶？</h1>
<p>两种版本都从空工程实际执行了 12 次 Arachne 原生事务。16 褶控制组最终 GLB 与公开原作品逐字节一致。左侧为控制组，右侧为迁移结果；每一步均使用独立回放后实际捕获的原生视口图，两组共用同一低角度相机。</p>
<div class="controls"><button id="prev">← 上一步</button><select id="step" aria-label="选择实际操作"></select><button id="next">下一步 →</button><span id="counter"></span></div>
<div class="grid"><article id="v16" class="card"></article><article id="v12" class="card"></article></div>
<details><summary>先自己计算：12 褶需要多少逻辑点与三角面？</summary>
<p>原模型 11 道截面，每褶 4 个顶点，环之间有 10 条面带。改变褶数后，<strong>48 点/环 × 11 = 528 个裙身逻辑点</strong>；10 × 48 × 2 = 960 个裙身三角面。两条真实赋材织带各 96 个三角面。腰头的圆周采样也从 64 降至 48，截面轮廓参数保持不变。</p>
<p>在第 1 步查看放样分段；第 3 步观察折返；第 5、6 步查看真实选区。不是从终态裁切出步骤。</p></details>
<details><summary>为什么这不是假百褶？</summary><p>每个褶皱有一个沿环反向推进的边段；仅让半径正弦变化无法产生同样的折返。两组都对最终 GLB 的 11 道环进行点位匹配，实际反向边数量分别为 16 和 12，并对 70 个环间截面、25 个腰部重叠截面做 proper crossing 检查。采样最小腰部间隙分别约 3.228 / 3.154 mm。该检查不等于连续碰撞证明，也未做人体适配和真实 GUI 键鼠操作验证。</p></details>
<p><a href="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n29-native-pleated-skirt/index.html">原版正式课程（在线）</a> · 本页不是正式 Release，不修改原始课程。</p></main>
<script type="application/json" id="evidence">__DATA__</script>
<script>
const cases=JSON.parse(document.getElementById('evidence').textContent), el=id=>document.getElementById(id), step=el('step');
let current=0;
for(let i=0;i<12;i++){const opt=document.createElement('option');opt.value=i;opt.textContent=(i+1)+' · '+cases[0].rows[i].label;step.append(opt)}
function render(){
 for(const c of cases){const row=c.rows[current], dir='v'+c.pleats, card=el(dir);card.replaceChildren();
  const heading=document.createElement('h2');heading.textContent=c.pleats+' 褶 · '+row.triangles.toLocaleString()+' 三角面';
  const img=document.createElement('img');img.src=dir+'/frames/'+row.frame;img.alt=c.pleats+'褶第'+(current+1)+'次原生事务后的实际视口';
  const p=document.createElement('p');p.textContent=row.label+' · '+row.parameters.join(' · ');
  const pre=document.createElement('pre');pre.textContent=row.source.join('\n');
  const link=document.createElement('a');link.href=dir+'/source/create_skirt.py';link.textContent='完整构建源码';
  const arcd=document.createElement('a');arcd.href=dir+'/final.arcd';arcd.textContent='可编辑 ARCD';arcd.download='';
  const glb=document.createElement('a');glb.href=dir+'/final.glb';glb.textContent='最终 GLB';glb.download='';
  card.append(heading,img,p,pre,link,' · ',arcd,' · ',glb);
 }step.value=current;el('counter').textContent=(current+1)+' / 12 次真实原生操作';el('prev').disabled=current===0;el('next').disabled=current===11;
}
step.addEventListener('change',()=>{current=Number(step.value);render()});el('prev').onclick=()=>{if(current>0){current--;render()}};el('next').onclick=()=>{if(current<11){current++;render()}};render();
</script></html>"""


def build(out, result16, source16, result12, source12):
    out.mkdir(parents=True,exist_ok=False)
    cameras=[json.loads((p/"native/capture.json").read_text())["cameraPlan"]["camera"]
             for p in (result16,result12)]
    require(cameras[0]==cameras[1], "Comparison requires the same fitted camera")
    cases=[load_case(root,src,n,out/f"v{n}") for n,root,src in
           ((16,result16,source16),(12,result12,source12))]
    require(cases[0]["finalGlbSha256"]==CONTROL_GLB,"16 pleat control differs")
    data=json.dumps(cases,ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
    (out/"index.html").write_text(TEMPLATE.replace("__DATA__",data),encoding="utf8")
    (out/"README.txt").write_text("解压全部目录后打开 index.html。实际原生步骤与源码、可编辑ARCD、GLB、独立回放证据一起保存。\n",encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ("out","result16","source16","result12","source12"):
        p.add_argument("--"+flag, type=Path, required=True)
    a=p.parse_args()
    build(**vars(a))
