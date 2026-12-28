#!/usr/bin/env python3
"""N24 source-bound repeat-pattern experiment: 8 -> 12 tuning marks.

Only four copy operations build the new 12-mark array. All other parts use
the original native recipe (with explicit downstream node-index relocation).
This is a fresh Arachne CLI authoring experiment, not historical GUI evidence.
"""
from __future__ import annotations
import argparse
import copy
import json
import os
import re
import struct
import shutil
from pathlib import Path
import subprocess
import sys
import zipfile
from importlib import import_module

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from scripts.prepare_native_archive_first import unpack, pin_for, sha, dump, require
from archive_prefix_plan import glb_document, geometry_matrix, object_mesh_binding, verified_duplicate
import numpy as np

COURSE = "n24-native-radio"
ORIGINAL = ROOT/pin_for(COURSE)["bundle"]
ORIGINAL_GLBSHA = "fadc801146ba15d7643be2debcb3a5f2693766eda070c6169770428b9618af42"
START = .034
PITCH = .0095
ORIGINAL_COPY = [(list(range(16,17)),.0155),(list(range(16,18)),.031),(list(range(16,20)),.062)]


def source():
    raw=ORIGINAL.read_bytes()
    blobs,manifest,recipe,events,initial=unpack(raw,COURSE)
    require(manifest["glbSha256"]==ORIGINAL_GLBSHA,"wrong N24 control")
    return blobs,recipe["steps"],events


def derive(ops):
    require(len(ops)==58 and ops[37]["type"]=="addPrimitive" and ops[37]["node"]==16
            and ops[37]["position"][0]==START,"original first mark differs")
    result=copy.deepcopy(ops[:43])
    for j,(nodes,offset) in enumerate(ORIGINAL_COPY,40):
        op=result[j]
        require(op["type"]=="duplicateObjects" and op["nodes"]==nodes
                and op["offset"]==[offset,0,0],"original array pattern differs")
        op["offset"][0]=round(PITCH*len(nodes),7)
    extra=copy.deepcopy(result[42]);extra["offset"][0]=round(PITCH*8,7)
    result.append(extra)
    for original in ops[43:]:
        op=copy.deepcopy(original)
        require(op["type"] in {"addPrimitive","vertexPatch","assignMaterial","duplicateObjects","autoBevel"}
                and set(op)<= {"type","node","nodes","nodeName","shape","position","scale","segments","uvLayout",
                               "primitive","moves","mode","name","color","offset","angle","clampOverlap",
                               "mm","profile","uniqueMaterial"}, "unhandled downstream node reference")
        if op["node"]>=24:op["node"]+=4
        if "nodes" in op:op["nodes"]=[n+4 if n>=24 else n for n in op["nodes"]]
        result.append(op)
    require(len(result)==59 and result[-1]["node"]==0 and result[-1]["type"]=="vertexPatch",
            "pointer correction must be retained")
    return result


def run_cli(ops, events, studio_dir, runtime, out):
    is_variant=len(ops)==59
    # Borrow the already-pinned source authoring helper, without editing it.
    sys.path.insert(0,str(studio_dir))
    Studio=import_module("native_studio").Studio
    s=Studio(out,runtime)
    try:
        for i,original in enumerate(ops,1):
            op=copy.deepcopy(original);op.pop("nodeName",None)
            if op["type"]=="addPrimitive":
                doc,_=glb_document(s.current)
                require(op["node"]==len(doc.get("nodes",[])), "new node append order differs")
                op.pop("node")
            label=(events[i-1]["name"] if not is_variant or i<44 else "批量复制四枚额外刻度" if i==44 else events[i-2]["name"])
            if i in (41,42,43) or (is_variant and i==44):
                label=f"阵列复制 · {len(original['nodes'])} 件 · 偏移 {original['offset'][0]*1000:g} mm"
            s.op(label,op)
        s.finish()
    finally:
        s.stop()


def intervals(doc,bin_data,node):
    # Reuse original GLB bounds verifier in the pinned source bundle.
    v=import_module("verify_radio")
    return v.bounds_of_node(doc,bin_data,node)


def validate_geometry(control,variant,studio_dir):
    sys.path.insert(0,str(studio_dir))
    a,ab=glb_document(control);b,bb=glb_document(variant)
    # The 4 newly appended marks do not add materials; every retained mesh
    # must have byte-exact position, normal, UV, index and material bindings.
    require(len(a["nodes"])==32 and len(b["nodes"])==36 and len(a["materials"])==len(b["materials"]),
            "unexpected part/material inventory")
    def used(d):
        return {p["material"] for n in d["nodes"] for p in d["meshes"][n["mesh"]]["primitives"]}
    active=used(a)
    require(active==used(b) and all(a["materials"][i]==b["materials"][i] for i in active),
            "actual assigned materials differ")
    # Adding four nodes shifts the automatically named, unused default
    # material for the later foot; the assigned material remains identical.
    renamed=copy.deepcopy(a["materials"])
    if renamed!=b["materials"]:
        require(18 not in active and renamed[18]["name"]=="立方体.024材质"
                and renamed[18]["extras"]["sourceMaterial"]=="立方体.024材质",
                "unexpected unused material rename")
        renamed[18]["name"]=renamed[18]["extras"]["sourceMaterial"]="立方体.028材质"
    require(renamed==b["materials"],"unused material differed beyond expected generated name")
    for old in range(32):
        new=old+4 if old>=24 else old
        if 16<=old<24:continue
        require(object_mesh_binding(a,ab,old)==object_mesh_binding(b,bb,new)
                and np.array_equal(geometry_matrix(a["nodes"][old]),geometry_matrix(b["nodes"][new])),
                f"unrelated part {old} changed")
    for node in range(16,28):
        require(object_mesh_binding(a,ab,16)==object_mesh_binding(b,bb,node),"copied tick geometry changed")
        expected=geometry_matrix(a["nodes"][16]).copy()
        expected[0,3]+=PITCH*(node-16)
        require(np.allclose(expected,geometry_matrix(b["nodes"][node]),atol=1e-8,rtol=0),
                "tick not translated by designed pitch")
    # glb_document includes a BIN chunk header; the original author's rows()
    # works with the byte payload, as in its own unpack().
    marks=[intervals(b,bb[8:],n) for n in range(16,28)]
    window=intervals(b,bb[8:],15);pointer=intervals(b,bb[8:],0)
    centers=[v["center"][0]*1000 for v in marks]
    gaps=[(v["bboxMin"][0]-u["bboxMax"][0])*1000 for u,v in zip(marks,marks[1:])]
    side=[(marks[0]["bboxMin"][0]-window["bboxMin"][0])*1000,
          (window["bboxMax"][0]-marks[-1]["bboxMax"][0])*1000]
    pointer_gaps=[max(pointer["bboxMin"][0]-v["bboxMax"][0],v["bboxMin"][0]-pointer["bboxMax"][0])*1000 for v in marks]
    require(all(x>0 for x in gaps+side+pointer_gaps) and np.allclose(np.diff(centers),9.5,atol=.002,rtol=0),
            "tick overlap, pointer collision or outside scale window")
    require(all(v["triangles"]==12 and v["degenerateTriangles"]==0 for v in marks),"tick geometry differs")
    all_parts=[intervals(b,bb[8:],n) for n in range(36)]
    require(sum(v["triangles"] for v in all_parts)==2288 and not any(v["degenerateTriangles"] for v in all_parts),
            "unexpected triangle count or degenerate face")
    # Two instructor counterexamples use the same measured source width and
    # pointer AABB; these are predictions, not separately executed geometry.
    old_pitch=15.5; first=centers[0]; half=marks[0]["size"][0]*500;p0,p1=[pointer[x][0]*1000 for x in ("bboxMin","bboxMax")]
    fixed_endpoints=old_pitch*7/11
    reject_endpoints=any(first+k*fixed_endpoints-half<p1 and first+k*fixed_endpoints+half>p0 for k in range(12))
    reject_old_pitch=first+11*old_pitch+half>window["bboxMax"][0]*1000
    require(reject_endpoints and reject_old_pitch,"expected teaching counterexamples missing")
    focus_lo=np.min([window["bboxMin"],pointer["bboxMin"]]+[m["bboxMin"] for m in marks],axis=0).tolist()
    focus_hi=np.max([window["bboxMax"],pointer["bboxMax"]]+[m["bboxMax"] for m in marks],axis=0).tolist()
    return {"focusBounds":[focus_lo,focus_hi],"parts":36,"triangles":2288,"unrelatedNodesUnchanged":24,"copiedMarkMeshesExact":12,
            "centersMm":centers,"pitchMm":np.diff(centers).tolist(),"minAdjacentGapMm":min(gaps),
            "windowMarginMm":side,"minPointerXGapMm":min(pointer_gaps),
            "counterexamples":{"sameEndpoints12OverlapsPointer":bool(reject_endpoints),"originalPitch12OutsideWindow":bool(reject_old_pitch)},
            "scope":"actual GLB, exact local mesh attributes and material bindings, disjoint X intervals for ticks and pointer; not general collision certification"}


def verify_fresh_replay(p, ops, runtime_commit):
    v=json.loads((p/"replay.json").read_text());r=json.loads((p/"report.json").read_text())
    require(v["finalByteExact"] is True and len(v["rows"])==len(r["steps"])==len(ops)
            and sha((p/"final.glb").read_bytes())==r["finalGlbSha256"]==v["sourceGLBSha256"]
            and (p/"final.glb").read_bytes()==(p/f"checkpoints/{len(ops):03}.glb").read_bytes()
            and sha((p/"final.arcd").read_bytes())==r["finalArchiveSha256"]
            and sha((p/"checkpoints/000.glb").read_bytes())==r["initialSha256"],
            "fresh final replay differs")
    with zipfile.ZipFile(p/"final.arcd") as z:
        require(z.testzip() is None and z.read("registration/model.glb")== (p/"final.glb").read_bytes(),"archive GLB differs")
    changes=[]
    previous=r["initialSha256"]
    for i,(row,step,op) in enumerate(zip(v["rows"],r["steps"],ops,strict=True),1):
        expected={k:x for k,x in op.items() if k!="nodeName"}
        actual={k:x for k,x in row["operation"].items() if k!="nodeName"}
        # Narrow diagnostic of actual 0.4.0 normalization, never relax
        # the independent fresh byte proof or claim historical equality.
        if actual!=expected and runtime_commit=="33470d940a1320e71ec06b82cf1d9b911e504a4d" and expected.get("type")=="autoBevel" and expected.get("uvLayout")==2:
            expected["uvLayout"]=4;changes.append(i)
        cp=(p/f"checkpoints/{i:03}.glb").read_bytes()
        require(i==row["index"]==step["index"]==step["revision"] and actual==expected
                and row["before"]==previous and sha(cp)==row["sha256"]==step["sha256"]
                and cp==(p/"states"/row["file"]).read_bytes(), f"fresh step {i} differs")
        previous=row["sha256"]
    return v,r,changes


def historical_diagnostic(control, blobs, changes):
    historical=json.loads(blobs["replay-report.json"])["states"]
    old=blobs["final.glb"];new=(control/"final.glb").read_bytes()
    a,ab=glb_document(old);b,bb=glb_document(new)
    old_steps=a["asset"]["extras"]["arachneHardSurface"]["steps"]
    new_steps=b["asset"]["extras"]["arachneHardSurface"]["steps"]
    normalized=copy.deepcopy(a)
    for i in changes: normalized["asset"]["extras"]["arachneHardSurface"]["steps"][i-1]["uvLayout"]=4
    require(normalized==b and ab==bb and len(old_steps)==len(new_steps)==58,
            "historical comparison includes more than the diagnosed UV layout metadata")
    raw_equal=0;normalized_equal=0
    for i,h in enumerate(historical):
        raw=(control/f"checkpoints/{i:03}.glb").read_bytes()
        n=struct.unpack_from("<I",raw,12)[0];j=raw[20:20+n]
        # In-memory diagnostic only: autoBevel metadata enums, one byte each.
        # No modified GLB is retained, rendered, or published.
        normalized_j=re.sub(rb'\{"type":"autoBevel"[^{}]*\}',lambda m:m[0].replace(b'"uvLayout":4',b'"uvLayout":2'),j) if changes else j
        raw_equal+=sha(raw)==h["sha256"]
        normalized_equal+=sha(raw[:20]+normalized_j+raw[20+n:])==h["sha256"]
    require(normalized_equal==59,"historical comparison differs beyond the diagnosed metadata")
    return {"rawHistoricalCheckpointMatches":raw_equal,"diagnosticOnlyHistoricalMatches":normalized_equal,
            "autoBevelUvLayoutEnum2To4Steps":changes,"historicalFinalBinaryExact":True,
            "historicalFinalGlbByteExact":old==new,"freshControlGLBSha256":sha(new)}


def check_results(out, blobs, ops, variant, studio_dir, desc):
    original=out/"fresh-control";p=out/"variant"
    c,cr,cc=verify_fresh_replay(original,ops,desc["sourceCommit"])
    v,r,vc=verify_fresh_replay(p,variant,desc["sourceCommit"])
    require([row["sha256"] for row in c["rows"][:40]]==[row["sha256"] for row in v["rows"][:40]],
            "variant altered operations before the array")
    diagnostic=historical_diagnostic(original,blobs,cc)
    for i in (41,42,43,44):
        verified_duplicate(v["rows"][i-1]["operation"],(p/f"checkpoints/{i-1:03}.glb").read_bytes(),(p/f"checkpoints/{i:03}.glb").read_bytes())
    stats=validate_geometry((original/"final.glb").read_bytes(),(p/"final.glb").read_bytes(),studio_dir)
    stats.update(controlReplayExact=58,variantReplayExact=59,copyOperations=4,copyCounts=[1,2,4,4],
                 historicalDiagnostic=diagnostic,variantUvLayoutNormalizationSteps=vc,
                 originalGLBSha256=ORIGINAL_GLBSHA,variantGLBSha256=r["finalGlbSha256"],
                 variantArchiveSha256=r["finalArchiveSha256"],runtimeCommit=desc["sourceCommit"])
    dump(out/"experiment-result.json",stats)
    return stats


def run(runtime,out):
    require(not out.exists() and not out.is_relative_to(ROOT/"courses"),"fresh experiment path required")
    blobs,ops,events=source();variant=derive(ops)
    env={k:v for k,v in os.environ.items() if k!="PYTHONOPTIMIZE"}
    require(not sys.flags.optimize,"run without Python optimization; native source uses assertions")
    desc=json.loads(subprocess.check_output([sys.executable,str(ROOT/"scripts/arachne_runtime.py"),"--runtime-dir",str(runtime)],env=env))
    require(desc["platform"]=="linux-x64","historical source requires Linux")
    runtime=Path(desc["resources"])
    out.mkdir(parents=True);studio_dir=out/"source";studio_dir.mkdir()
    for name in ("native_studio.py","native_rows.mjs","verify_radio.py"):
        (studio_dir/name).write_bytes(blobs["original-authoring/"+name])
    dump(studio_dir/"original-recipe.json",ops);dump(studio_dir/"variant-recipe.json",variant)
    for name,recipe in (("fresh-control",ops),("variant",variant)):
        p=out/name
        run_cli(recipe,events,studio_dir,runtime,p)
        with (p/"replay.json").open("xb") as f:
            subprocess.run([desc["node"],str(HERE/"replay.mjs"),str(runtime),str(p/"final.glb"),str(p/"states")],stdout=f,check=True,env=env)
    stats=check_results(out,blobs,ops,variant,studio_dir,desc)
    for root,indices in ((out/"fresh-control","40,41,42,43,58"),(out/"variant","40,41,42,43,44,59")):
        subprocess.run([desc["node"],str(HERE/"capture.mjs"),str(runtime),str(root),"fitted-low-oblique","--sample-states",indices,
                        "--focus-bounds",",".join(str(x) for v in stats["focusBounds"] for x in v)],check=True,env=env)
    return stats


def worksheet(result,out):
    from native_transfer_worksheet import write_worksheet
    from scripts.archive_recipe_parameters import recipe_parameter_card
    stats=json.loads((result/"experiment-result.json").read_text())
    specs=[("fresh-control","v8","8 枚控制组",[40,41,42,43,None,58],"original-recipe.json"),
           ("variant","v12","12 枚迁移版",[40,41,42,43,44,59],"variant-recipe.json")]
    caps=[json.loads((result/name/"native/capture.json").read_text()) for name,*_ in specs]
    require(caps[0]["runtime"]==caps[1]["runtime"] and caps[0]["cameraPlan"]["camera"]==caps[1]["cameraPlan"]["camera"] and
            caps[0]["focusBounds"]==caps[1]["focusBounds"]==stats["focusBounds"],
            "comparison cameras or measured bounds differ")
    blobs,ops,_=source()
    helpers=result/"source"
    require(json.loads((helpers/"original-recipe.json").read_text())==ops
            and json.loads((helpers/"variant-recipe.json").read_text())==derive(ops),
            "worksheet downloadable recipe differs")
    require(all((helpers/name).read_bytes()==blobs["original-authoring/"+name]
                for name in ("native_studio.py","native_rows.mjs","verify_radio.py")),
            "worksheet source helper differs")
    require(check_results(result,blobs,ops,derive(ops),helpers,caps[0]["runtime"])==stats,
            "worksheet reported geometry differs from actual verified outputs")
    focus=caps[0]["rows"][0]["focusDetail"]["camera"]
    out.mkdir(parents=True,exist_ok=False);cases=[]
    for spec,cap in zip(specs,caps,strict=True):
        name,directory,label,indices,recipe=spec
        root=result/name;dest=out/directory;dest.mkdir();(dest/"frames").mkdir();(dest/"checkpoints").mkdir()
        r=json.loads((root/"replay.json").read_text())
        require(cap["scope"]=="selected real states only; full replay retained" and cap["sampleIndices"]==[i for i in indices if i]
                and cap["sourceGLBSha256"]==r["sourceGLBSha256"]==sha((root/"final.glb").read_bytes())
                and [f["index"] for f in cap["rows"]]==cap["sampleIndices"],"actual sampled captures differ")
        records={f["index"]:f for f in cap["rows"]};rows=[]
        for i in indices:
            if i is None:rows.append(None);continue
            f=records[i];rr=r["rows"][i-1];detail=f["focusDetail"]
            cp=root/f"checkpoints/{i:03}.glb"
            require(f["inputSha256"]==detail["inputSha256"]==rr["sha256"]==sha(cp.read_bytes())
                    and detail["camera"]==focus and detail["restoredSha256"]==f["nativeCaptureSha256"]
                    and detail["worldBounds"]==stats["focusBounds"],"focused state/camera binding differs")
            for entry,digest in ((f,f["nativeCaptureSha256"]),(detail,detail["sha256"])):
                file=root/"native"/entry["file"];require(sha(file.read_bytes())==digest,"capture bytes differ")
                shutil.copyfile(file,dest/"frames"/entry["file"])
            shutil.copyfile(cp,dest/"checkpoints"/cp.name)
            op=rr["operation"];card=recipe_parameter_card(op)
            text=(f"duplicateObjects(nodes={op['nodes']}, offset={op['offset']})" if op["type"]=="duplicateObjects"
                  else f"{op['type']} · node {op.get('node')}")
            rows.append({"state":i,"label":card["operation"],"parameters":card["parameters"],
                         "triangles":f["triangleCount"],"frame":f["file"],"detail":detail["file"],
                         "source":[text]})
        for filename in ("final.arcd","final.glb","replay.json","native-history.json","report.json","hero.png"):
            shutil.copyfile(root/filename,dest/filename)
        shutil.copyfile(root/"native/capture.json",dest/"capture.json")
        shutil.copyfile(result/"source"/recipe,dest/"recipe.json")
        cases.append({"directory":directory,"label":label,"sourceHref":directory+"/recipe.json","sourceLabel":"完整原生配方（JSON）","rows":rows})
    shutil.copyfile(result/"experiment-result.json",out/"experiment-result.json")
    write_worksheet(out,title="从一个刻度到十二个：倍增复制与装配空间",
        eyebrow="ARACHNE / 原生建模知识迁移 · 离线实验",
        intro="左为当前运行时重新执行的8枚控制组，右为12枚迁移版。每组完整原生回放通过；以下只展示11个真正拍摄的代表状态。默认看原生相机特写，可随时切换完整全景。",
        cases=cases,stages=["首件真实刻度","第一次复制：2枚","第二次复制：4枚","第三次复制：8枚","额外复制：12枚","最终装配与指针"],
        notes=[("先预测：为什么不直接沿用旧间距？",["旧节距15.5mm，12枚会越过窗口。把原首末端点简单等分则会与白色指针的实际横向包围盒相交。这两项是由真实旧几何计算的反例，不是另行生成的作品。"]),
               ("新路线：减少间距，保持首件",["由实际窗口、指针与刻度宽度求出可用9.5mm节距，依次复制1、2、4、4枚，偏移9.5、19、38、76mm。实际相邻间隙7.3mm，指针最小横向间隙2.15mm。24个非刻度节点的网格与变换未改变。"]),
               ("历史兼容性边界",["新旧最终几何BIN、实际材质与所有节点数据相同，但当前0.4.0把8处autoBevel的uvLayout元数据2规范化为4。原档不改；新控制和新变体在同一运行时独立回放58/58和59/59逐字节一致。没有真实GUI键鼠操作或一般碰撞证明。"])],
        original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n24-native-radio/index.html",default_detail=True)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--runtime",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a.add_argument("--worksheet-out",type=Path)
    args=a.parse_args()
    print(json.dumps(run(args.runtime.resolve(),args.out.resolve()),ensure_ascii=False,indent=2))
    if args.worksheet_out:worksheet(args.out.resolve(),args.worksheet_out.resolve())
