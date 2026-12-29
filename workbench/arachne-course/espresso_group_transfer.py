#!/usr/bin/env python3
"""N22 group assembly: three individual copies -> one native multi-object copy."""
from __future__ import annotations
import argparse, copy, json, re, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from radio_array_transfer import ROOT,HERE,unpack,pin_for,sha,dump,require,verify_fresh_replay
from archive_prefix_plan import glb_document,geometry_matrix,object_mesh_binding,verified_duplicate
from fan_radial_transfer import positions
COURSE="n22-native-espresso"
HELPERS=("native_studio.py","native_rows.mjs")
SAMPLES=([36,39,42,43,44,45,48],[36,39,42,None,None,43,46])

def source():
    blobs,manifest,recipe,events,_=unpack((ROOT/pin_for(COURSE)["bundle"]).read_bytes(),COURSE)
    require(manifest["glbSha256"]=="40f95b6e55d989ad268710978380856fb8850d76d1b0e48dbbff8165a0999218","wrong source")
    return blobs,recipe["steps"],events

def group_copies(steps,old_count):
    """Only combine independent consecutive copies of preexisting nodes.
    Output ordering is stable; refuse repeated targets and any dependency
    on a node created during the group.
    """
    require(len(steps)>1 and type(old_count) is int and old_count>0,"invalid group")
    sources=[];offset=steps[0].get("offset")
    require(isinstance(offset,list) and len(offset)==3 and all(type(x) in (int,float) and np.isfinite(x) for x in offset),"invalid offset")
    for op in steps:
        nodes=op.get("nodes")
        require(op.get("type")=="duplicateObjects" and set(op)=={"type","node","nodes","offset","nodeName"}
                and isinstance(nodes,list) and nodes and op["node"]==nodes[0] and op["offset"]==offset
                and all(type(n) is int and 0<=n<old_count for n in nodes),"not an independent equal-offset native copy")
        sources.extend(nodes)
    require(len(sources)==len(set(sources)),"repeated source in group")
    return {**copy.deepcopy(steps[0]),"nodes":sources}

def derive(ops):
    require(len(ops)==48 and [o["node"] for o in ops[42:45]]==[11,12,13]
            and [o.get("nodes") for o in ops[42:45]]==[[11],[12],[13]]
            and ops[42]["offset"]==[.32000000000000006,0,0]
            and [o["node"] for o in ops[45:]]==[17,17,17]
            and [o["type"] for o in ops[45:]]==["addPrimitive","vertexPatch","assignMaterial"],"unexpected pinned recipe")
    return copy.deepcopy(ops[:42])+[group_copies(ops[42:45],14)]+copy.deepcopy(ops[45:])

def author(ops,events,helpers,runtime,out,variant):
    sys.path.insert(0,str(helpers))
    from native_studio import Studio
    s=Studio(out,runtime)
    try:
        for i,old in enumerate(ops,1):
            o=copy.deepcopy(old);o.pop("nodeName",None)
            if o["type"]=="addPrimitive":
                require(o.pop("node")==len(glb_document(s.current)[0].get("nodes",[])),"append order differs")
            label=events[i-1 if not variant or i<=43 else i+1]["name"]
            if variant and i==43:label="冲煮头、手柄、控制钮整组复制 · X +320mm"
            s.op(label,o)
        s.finish()
    finally:s.stop()

def run_author(runtime,out):
    require(not out.exists() and not out.is_relative_to(ROOT/"courses") and not sys.flags.optimize,"fresh path / normal Python required")
    blobs,ops,events=source();var=derive(ops)
    desc=json.loads(subprocess.check_output([sys.executable,str(ROOT/"scripts/arachne_runtime.py"),"--runtime-dir",str(runtime)]))
    runtime=Path(desc["resources"]);out.mkdir();helpers=out/"source";helpers.mkdir()
    for name in HELPERS:(helpers/name).write_bytes(blobs["original-authoring/"+name])
    dump(helpers/"original-recipe.json",ops);dump(helpers/"variant-recipe.json",var)
    def one(name,recipe,isvar):
        p=out/name;author(recipe,events,helpers,runtime,p,isvar)
        with (p/"replay.json").open("xb") as f:
            subprocess.run([desc["node"],str(HERE/"replay.mjs"),str(runtime),str(p/"final.glb"),str(p/"states")],stdout=f,check=True)
    with ThreadPoolExecutor(max_workers=2) as ex:
        futures=[ex.submit(one,*args) for args in (("fresh-control",ops,False),("variant",var,True))]
        for f in futures:f.result()
    return desc

def no_history(d):
    d=copy.deepcopy(d)
    d["asset"]["extras"]["arachneHardSurface"].pop("steps")
    return d

def compare_geometry(x,y):
    a,ab=glb_document(x);b,bb=glb_document(y)
    require(no_history(a)==no_history(b) and ab==bb,"geometry or non-history metadata changed")
    require(all(object_mesh_binding(a,ab,n)==object_mesh_binding(b,bb,n)
            and np.array_equal(geometry_matrix(a["nodes"][n]),geometry_matrix(b["nodes"][n])) for n in range(len(a["nodes"]))),"node geometry changed")
    return a,ab,b,bb

def validate(out,desc):
    blobs,ops,_=source();var=derive(ops);c=out/"fresh-control";v=out/"variant"
    cr,_,cc=verify_fresh_replay(c,ops,desc["sourceCommit"])
    vr,_,vc=verify_fresh_replay(v,var,desc["sourceCommit"])
    require(cc==vc==[5,9,13,17,21,25,29],"unexpected autoBevel metadata")
    cp=lambda root,i:(root/f"checkpoints/{i:03}.glb").read_bytes()
    require(all(cp(c,i)==cp(v,i) for i in range(43)),"pre-copy states changed")
    for i in range(43,47):compare_geometry(cp(c,i+2),cp(v,i))
    a,ab,b,bb=compare_geometry(cp(c,48),cp(v,46))
    require(len(b["nodes"])==18 and a["materials"]==b["materials"],"part inventory differs")
    _,_,dup=verified_duplicate(vr["rows"][42]["operation"],cp(v,42),cp(v,43))
    require(dup["sourceNodes"]==[11,12,13] and dup["createdNodes"]==[14,15,16],"wrong group")
    # Actual GLB endpoint is the same, with no normalization of geometry.
    old,ob=glb_document(blobs["final.glb"])
    for i in cc:old["asset"]["extras"]["arachneHardSurface"]["steps"][i-1]["uvLayout"]=4
    require(old==a and ob==ab,"historical control differs beyond diagnosed UV enum")
    historical=json.loads(blobs["replay-report.json"])["states"];raw_equal=diagnostic=0
    for i,h in enumerate(historical):
        raw=cp(c,i);n=struct.unpack_from("<I",raw,12)[0]
        j=re.sub(rb'\{"type":"autoBevel"[^{}]*\}',lambda m:m[0].replace(b'"uvLayout":4',b'"uvLayout":2'),raw[20:20+n])
        raw_equal+=sha(raw)==h["sha256"];diagnostic+=sha(raw[:20]+j+raw[20+n:])==h["sha256"]
    require(diagnostic==49,"historical checkpoint diagnostic differs")
    # Rigid relative transforms of all three corresponding assembly nodes.
    mat=[geometry_matrix(b["nodes"][n]) for n in range(11,17)]
    residual=max(float(np.max(np.abs(np.linalg.inv(mat[i])@mat[j]-np.linalg.inv(mat[i+3])@mat[j+3]))) for i in range(3) for j in range(3))
    require(residual<1e-12,"relative assembly position changed")
    pts=[positions(b,bb,n)[0] for n in range(11,17)]
    gap=float(min(np.min(p[:,0]) for p in pts[3:])-max(np.max(p[:,0]) for p in pts[:3]))*1000
    require(gap>0,"two group X intervals overlap")
    focus=[np.min(np.concatenate(pts),axis=0).tolist(),np.max(np.concatenate(pts),axis=0).tolist()]
    ntri=sum(positions(b,bb,n)[1] for n in range(18))
    rejects={}
    for label,change in (("wrongOrder",{"nodes":[12,11,13]}),("missingControl",{"nodes":[11,12]}),("wrongOffset",{"offset":[.31,0,0]})):
        try:verified_duplicate({**var[42],**change},cp(v,42),cp(v,43))
        except ValueError:rejects[label]=True
        else:raise ValueError("negative control accepted: "+label)
    stats={"controlReplayExact":48,"variantReplayExact":46,"transactionsBefore":3,"transactionsAfter":1,
           "all18FinalNodeBindingsExact":True,"fullFinalBinaryExact":True,"correspondingPostGroupStatesExactGeometry":4,
           "copy":dup,"maxRelativeTransformResidualM":residual,"betweenGroupXGapMm":gap,"triangles":ntri,"focusBounds":focus,
           "historicalRawMatches":raw_equal,"historicalDiagnosticMatches":diagnostic,"historicalEnumSteps":cc,"negativeControls":rejects,
           "variantGLBSha256":sha(cp(v,46)),"variantArchiveSha256":sha((v/"final.arcd").read_bytes()),"runtimeCommit":desc["sourceCommit"],
           "scope":"native replay and assembly geometry; equivalence to fresh original, no actual appliance function or GUI proof"}
    dump(out/"experiment-result.json",stats);return stats

def capture(runtime,out,desc,stats):
    for name,indices in zip(("fresh-control","variant"),SAMPLES):
        subprocess.run([desc["node"],str(HERE/"capture.mjs"),str(runtime),str(out/name),"fitted-low-oblique","--sample-states",
                        ",".join(str(i) for i in indices if i is not None),"--focus-bounds",
                        ",".join(str(x) for p in stats["focusBounds"] for x in p)],check=True)

def worksheet(result,out):
    from native_transfer_worksheet import write_worksheet,bind_sampled_cases
    from scripts.archive_recipe_parameters import recipe_parameter_card
    _,ops,_=source();var=derive(ops)
    specs=[("fresh-control","individual","逐件复制",SAMPLES[0],ops,"original-recipe.json"),
           ("variant","group","整组复制",SAMPLES[1],var,"variant-recipe.json")]
    caps=[json.loads((result/name/"native/capture.json").read_text()) for name,*_ in specs]
    stats=json.loads((result/"experiment-result.json").read_text());require(validate(result,caps[0]["runtime"])==stats,"revalidation failed")
    def describe(name,i,op):
        card=recipe_parameter_card(op);return card["operation"],list(card["parameters"]),json.dumps(op,ensure_ascii=False,separators=(",",":")) if op["type"]=="duplicateObjects" else f"{op['type']} · node {op.get('node')}"
    cases=bind_sampled_cases(result,out,specs,caps,stats,describe,include_hero=True)
    # Exact pixels are verified only for corresponding actual states, never
    # invent an intermediate screenshot for the missing two transactions.
    pairs=[]
    for left,right in zip(cases[0]["rows"],cases[1]["rows"],strict=True):
        if right is None:continue
        require(left is not None,"missing control pair")
        hashes={}
        for key in ("frame","detail"):
            a=(out/"individual"/"frames"/left[key]).read_bytes()
            b=(out/"group"/"frames"/right[key]).read_bytes()
            require(a==b,"corresponding native pixels differ")
            hashes[key]=sha(a)
        pairs.append({"controlStep":left["state"],"variantStep":right["state"],**hashes})
    dump(out/"paired-pixel-proof.json",pairs)
    write_worksheet(out,title="双头咖啡机：从单件复制到整组装配",eyebrow="ARACHNE / 原生知识迁移 · 离线实验",
        intro="两套原生可编辑存档。左侧沿用原始逐件操作，右侧一次复制三个已完成且相互独立的部件；没有删减任何实际零件。",
        cases=cases,stages=["完成冲煮头","完成独立手柄","完成控制钮","逐件复制冲煮头","逐件复制手柄","完成第二组","蒸汽棒与整机"],
        notes=[("减少的是真实操作",["3 次复制合并为 1 次，总建模事务 48 → 46。最终 18 件全部局部网格、材料、位姿及二进制几何精确相同；不是把三个步骤藏起来。五个对应阶段的全景与特写图也各自逐字节一致。"]),
               ("什么时候不能合并",["必须是相同位移、不同且预先存在的零件，不能依赖刚创建的副本。验证器拒绝调换源次序、漏掉控制钮、偏移错误。右侧两个空阶段是真正未发生的事务。"]),
               ("可迁移的知识",[f"两个冲煮组件 X 方向实际最小分离为 {stats['betweenGroupXGapMm']:.2f} mm；共同位移保持内部相对关系。可复用于家具抽屉、左右对称组件、服饰搭扣；这里只验外观几何，不说明真实咖啡机功能。"])],
        original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n22-native-espresso/index.html",default_detail=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--runtime",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--worksheet-out",type=Path);args=p.parse_args()
    out=args.out.resolve();desc=run_author(args.runtime.resolve(),out);stats=validate(out,desc);capture(Path(desc["resources"]),out,desc,stats)
    if args.worksheet_out:worksheet(out,args.worksheet_out.resolve())
    print(json.dumps(stats,ensure_ascii=False,indent=2))
