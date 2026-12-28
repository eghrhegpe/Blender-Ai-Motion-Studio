#!/usr/bin/env python3
"""N25 native 4→3 blade transfer, retaining all static housing/cage geometry."""
from __future__ import annotations
import argparse, copy, json, math, subprocess, sys, shutil, re, struct
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from radio_array_transfer import (ROOT,HERE,unpack,pin_for,sha,dump,require,
                                  verify_fresh_replay)
from archive_prefix_plan import glb_document,geometry_matrix,object_mesh_binding,verified_duplicate
COURSE="n25-native-fan"
HUB=np.array([0.,.31,0.])
HELPERS=("native_studio.py","native_rows.mjs")
def source():
    blobs,manifest,recipe,events,_=unpack((ROOT/pin_for(COURSE)["bundle"]).read_bytes(),COURSE)
    return blobs,recipe["steps"],events

def rotate(p,degrees):
    x,y,z=np.asarray(p)-HUB
    c,s=math.cos(math.radians(degrees)),math.sin(math.radians(degrees))
    return [round(float(v),9) for v in (c*x-s*y,s*x+c*y+.31,z)]

def derive(ops):
    require(len(ops)==111 and ops[41]["type"]=="loft" and ops[41]["node"]==14
            and ops[41]["position"]==[0,0,.31],"unexpected seed")
    result=copy.deepcopy(ops[:47])
    for i,node,delta in ((44,15,30),(46,16,60)):
        require(result[i-1]["type"]=="duplicateObjects" and result[i-1]["nodes"]==[14]
                and result[i-1]["node"]==14 and result[i-1]["offset"]==[0,0,0] and result[i]["type"]=="vertexPatch"
                and result[i]["node"]==node and len(result[i]["moves"])==320
                and len({j for j,_ in result[i]["moves"]})==320,"unexpected copy/rotation")
        result[i]["moves"]=[[j,rotate(p,delta)] for j,p in result[i]["moves"]]
    require(ops[47]["type"]=="duplicateObjects" and ops[47]["node"]==14 and ops[47]["nodes"]==[14]
            and ops[47]["offset"]==[0,0,0] and ops[48]["type"]=="vertexPatch" and ops[48]["node"]==17
            and len(ops[48]["moves"])==320 and len({j for j,_ in ops[48]["moves"]})==320,"unexpected fourth blade")
    for old in ops[49:]:
        o=copy.deepcopy(old)
        require(o["node"]>=18 and o["type"] in {"addPrimitive","vertexPatch","assignMaterial","autoBevel","loft","duplicateObjects"},"unhandled downstream operation")
        o["node"]-=1
        if o.get("nodeName","").startswith("曲线放样 24"):o["nodeName"]=o["nodeName"].replace("曲线放样 24","曲线放样 23",1)
        if "nodes" in o:
            require(all(n>=18 for n in o["nodes"]),"downstream references deleted blade")
            o["nodes"]=[n-1 for n in o["nodes"]]
        result.append(o)
    return result

def author(ops,events,helpers,runtime,out,variant):
    sys.path.insert(0,str(helpers))
    from native_studio import Studio
    s=Studio(out,runtime)
    try:
        for i,old in enumerate(ops,1):
            o=copy.deepcopy(old);o.pop("nodeName",None)
            if o["type"] in ("addPrimitive","loft"):
                require(o.pop("node")==len(glb_document(s.current)[0].get("nodes",[])),"append order changed")
            label=events[i-1 if not variant or i<=47 else i+1]["name"]
            if i in (45,47) and variant:label=f"绕真实轮毂中心旋转 · {120 if i==45 else 240}°"
            s.op(label,o)
        s.finish()
    finally:s.stop()

def positions(d,b,n):
    # Actual accessor bytes from the established mesh binding reader.
    m=geometry_matrix(d["nodes"][n]); parts=object_mesh_binding(d,b,n)
    ps=[];tri=0
    for mode,mat,idx,attrs in parts:
        require(mode==4,"not triangle primitive");a=dict(attrs)
        p=np.frombuffer(a["POSITION"][-1],dtype="<f4").reshape(-1,3).astype(float)
        ps.append(p@m[:3,:3].T+m[:3,3]);tri+=idx[2]//3
    return np.concatenate(ps),tri

def historical(out,blobs,changes):
    old=blobs["final.glb"];new=(out/"final.glb").read_bytes()
    a,ab=glb_document(old);b,bb=glb_document(new)
    for i in changes:a["asset"]["extras"]["arachneHardSurface"]["steps"][i-1]["uvLayout"]=4
    require(a==b and ab==bb,"historical geometry or metadata differs outside diagnosed autoBevel enum")
    states=json.loads(blobs["replay-report.json"])["states"]
    exact=normalized=0
    for i,h in enumerate(states):
        raw=(out/f"checkpoints/{i:03}.glb").read_bytes()
        n=struct.unpack_from("<I",raw,12)[0];j=raw[20:20+n]
        diagnostic=re.sub(rb'\{"type":"autoBevel"[^{}]*\}',lambda m:m[0].replace(b'"uvLayout":4',b'"uvLayout":2'),j) if changes else j
        exact+=sha(raw)==h["sha256"];normalized+=sha(raw[:20]+diagnostic+raw[20+n:])==h["sha256"]
    require(normalized==112,"historical checkpoint comparison differs")
    return {"rawMatches":exact,"diagnosticMatches":normalized,"enumNormalizationSteps":changes,"historicalBinaryExact":True}

def triangles(d,b,n):
    parts=object_mesh_binding(d,b,n);ps=[];uvs=[];normals=[]
    m=geometry_matrix(d["nodes"][n])
    for mode,mat,idx,attrs in parts:
        require(mode==4,"triangle primitive required");a=dict(attrs)
        dtype={5121:"u1",5123:"<u2",5125:"<u4"}[idx[1]]
        ii=np.frombuffer(idx[-1],dtype=dtype).reshape(-1,3)
        p=np.frombuffer(a["POSITION"][-1],dtype="<f4").reshape(-1,3).astype(float)
        uv=np.frombuffer(a["TEXCOORD_0"][-1],dtype="<f4").reshape(-1,2)
        normal=np.frombuffer(a["NORMAL"][-1],dtype="<f4").reshape(-1,3).astype(float)
        ps.append((p@m[:3,:3].T+m[:3,3])[ii]);uvs.append(uv[ii]);normals.append((normal@m[:3,:3].T)[ii])
    return np.concatenate(ps),np.concatenate(uvs),np.concatenate(normals)

def radial_clearance(seed,other):
    # R-Z map is 1-Lipschitz; bounding each triangle with an R-Z rectangle
    # gives a conservative distance lower bound for the entire swept blade.
    def bounds(tris):
        t=tris-HUB
        lo=t[:,:,:2].min(axis=1);hi=t[:,:,:2].max(axis=1)
        rlo=np.linalg.norm(np.maximum(np.maximum(lo,-hi),0),axis=1)
        rhi=np.linalg.norm(t[:,:,:2],axis=2).max(axis=1)
        return np.stack([rlo,t[:,:,2].min(axis=1)],axis=1),np.stack([rhi,t[:,:,2].max(axis=1)],axis=1)
    lo,hi=bounds(seed);a,b=bounds(other);lo=lo.min(axis=0);hi=hi.max(axis=0)
    return float(np.linalg.norm(np.maximum(np.maximum(a-hi,lo-b),0),axis=1).min()*1000)

def geometry(control,variant):
    a,ab=glb_document(control);b,bb=glb_document(variant)
    require(len(a["nodes"])==42 and len(b["nodes"])==41,"unexpected nodes")
    for n in list(range(15))+list(range(18,42)):
        k=n-(n>=18)
        pa=object_mesh_binding(a,ab,n);pb=object_mesh_binding(b,bb,k)
        require([(x[0],a["materials"][x[1]],x[2:]) for x in pa]==[(x[0],b["materials"][x[1]],x[2:]) for x in pb]
                and np.array_equal(geometry_matrix(a["nodes"][n]),geometry_matrix(b["nodes"][k])),
                f"unrelated mesh/material or transform changed: {n}")
    seed,seed_uv,seed_n=triangles(b,bb,14);require(len(seed)==636,"unexpected seed topology")
    max_error=0;max_normal=0;angles=[]
    for n,angle in ((14,0),(15,120),(16,240)):
        p,uv,normals=triangles(b,bb,n);require(len(p)==len(seed),"blade topology changed")
        rad=math.radians(angle);c,s=math.cos(rad),math.sin(rad)
        rot=np.array([[c,-s,0],[s,c,0],[0,0,1]])
        # Match physical triangles by inverse rotation, not emitted vertex order.
        inv=(p-HUB)@rot+HUB
        ix=np.argmin(np.linalg.norm(inv.mean(1)[:,None,:]-seed.mean(1)[None,:,:],axis=2),axis=1)
        require(len(set(ix))==len(seed),"triangle correspondence not bijective")
        for j,k in enumerate(ix):
            errors=[np.linalg.norm(np.roll(inv[j],-f,axis=0)-seed[k],axis=1).max() for f in range(3)]
            f=int(np.argmin(errors));err=float(errors[f]);require(err<1e-7,"triangle differs after inverse rigid rotation")
            require(np.array_equal(np.roll(uv[j],-f,axis=0),seed_uv[k]),"blade corner UV changed")
            max_normal=max(max_normal,float(np.linalg.norm(np.roll(normals[j]@rot,-f,axis=0)-seed_n[k],axis=1).max()))
            max_error=max(max_error,err)
        angles.append(angle)
    p=seed.reshape(-1,3)-HUB;theta=np.degrees(np.arctan2(p[:,1],p[:,0]));span=float(np.ptp(theta))
    require(span<90,"seed overlaps projected next radial sector")
    hoop=np.concatenate([triangles(b,bb,i)[0] for i in range(19,23)])
    cage=np.concatenate([triangles(b,bb,i)[0] for i in range(23,35)])
    hoop_gap=radial_clearance(seed,hoop);cage_gap=radial_clearance(seed,cage)
    require(hoop_gap>0 and cage_gap>0,"swept blade / static cage clearance not established")
    tris=sum(positions(b,bb,i)[1] for i in range(41));require(tris==14860,"triangle total changed")
    focus=[[-.153,.157,-.08],[.153,.463,.112]]
    head=np.concatenate([positions(b,bb,i)[0] for i in [0,*range(8,37)]])
    head_bounds=[head.min(axis=0).tolist(),head.max(axis=0).tolist()]
    require(np.all(head.min(axis=0)>=focus[0]) and np.all(head.max(axis=0)<=focus[1]),"head outside padded focus region")
    return {"parts":41,"triangles":tris,"unrelatedNodesExact":38,"seedExact":True,"bladeAnglesDegrees":angles,
            "maxRigidPositionErrorMm":max_error*1000,"maxNormalVectorDifference":max_normal,"cornerUVExact":True,
            "seedAngularSpanDegrees":span,"projectedBladeSectorGapDegrees":120-span,"controlProjectedSectorGapDegrees":90-span,
            "sweptBladeCageWireLowerBoundMm":cage_gap,"sweptBladeHoopLowerBoundMm":hoop_gap,"focusBounds":focus,"measuredHeadBounds":head_bounds,"focusBoundsPolicy":"padded measured head enclosure",
            "scope":"static decorative geometry; conservative swept blade separation from cage wires and hoops, not powered-device, root attachment or general collision certification"}

def validate(out,desc):
    blobs,ops,_=source();variant=derive(ops)
    c=out/"fresh-control";v=out/"variant"
    cr,_,cc=verify_fresh_replay(c,ops,desc["sourceCommit"])
    vr,_,vc=verify_fresh_replay(v,variant,desc["sourceCommit"])
    require(all(row["operation"].get("nodeName")==op.get("nodeName") for report,recipe in ((cr,ops),(vr,variant))
                for row,op in zip(report["rows"],recipe,strict=True)),"stored recipe names differ")
    require([r["sha256"] for r in cr["rows"][:43]]==[r["sha256"] for r in vr["rows"][:43]],"pre-array states differ")
    for p,rep,inds in ((c,cr,(44,46,48)),(v,vr,(44,46))):
        for i in inds:verified_duplicate(rep["rows"][i-1]["operation"],(p/f"checkpoints/{i-1:03}.glb").read_bytes(),(p/f"checkpoints/{i:03}.glb").read_bytes())
    result=geometry((c/"final.glb").read_bytes(),(v/"final.glb").read_bytes())
    result.update(controlReplayExact=111,variantReplayExact=109,historicalDiagnostic=historical(c,blobs,cc),variantEnumNormalizationSteps=vc,
                  runtimeCommit=desc["sourceCommit"],variantGLBSha256=sha((v/"final.glb").read_bytes()),variantArchiveSha256=sha((v/"final.arcd").read_bytes()))
    dump(out/"experiment-result.json",result)
    return result

def run(runtime,out):
    require(not out.exists() and not out.is_relative_to(ROOT/"courses"),"fresh experiment output required")
    require(not sys.flags.optimize,"native source requires Python assertions")
    blobs,ops,events=source();variant=derive(ops)
    desc=json.loads(subprocess.check_output([sys.executable,str(ROOT/"scripts/arachne_runtime.py"),"--runtime-dir",str(runtime)]))
    runtime=Path(desc["resources"]);out.mkdir();helpers=out/"source";helpers.mkdir()
    for name in HELPERS:(helpers/name).write_bytes(blobs["original-authoring/"+name])
    dump(helpers/"original-recipe.json",ops);dump(helpers/"variant-recipe.json",variant)
    def one(name,recipe,isvariant):
        p=out/name;author(recipe,events,helpers,runtime,p,isvariant)
        with (p/"replay.json").open("xb") as f:
            subprocess.run([desc["node"],str(HERE/"replay.mjs"),str(runtime),str(p/"final.glb"),str(p/"states")],stdout=f,check=True)
    # Two independent CLI processes operate on isolated projects and data directories.
    with ThreadPoolExecutor(max_workers=2) as ex:
        jobs=[ex.submit(one,*x) for x in (("fresh-control",ops,False),("variant",variant,True))]
        for job in jobs:job.result()
    result=validate(out,desc)
    for p,inds in ((out/"fresh-control","43,45,47,49,111"),(out/"variant","43,45,47,109")):
        subprocess.run([desc["node"],str(HERE/"capture.mjs"),str(runtime),str(p),"fitted-low-oblique","--sample-states",inds,
                        "--focus-bounds",",".join(str(x) for q in result["focusBounds"] for x in q)],check=True)
    return result

def worksheet(result,out):
    from native_transfer_worksheet import write_worksheet
    from scripts.archive_recipe_parameters import recipe_parameter_card
    blobs,ops,_=source();variants=derive(ops)
    stats=json.loads((result/"experiment-result.json").read_text())
    specs=[("fresh-control","v4","四叶原型",[43,45,47,49,111],ops,"original-recipe.json"),
           ("variant","v3","三叶迁移",[43,45,47,None,109],variants,"variant-recipe.json")]
    caps=[json.loads((result/name/"native/capture.json").read_text()) for name,*_ in specs]
    require(caps[0]["runtime"]==caps[1]["runtime"] and caps[0]["cameraPlan"]["camera"]==caps[1]["cameraPlan"]["camera"]
            and caps[0]["focusBounds"]==caps[1]["focusBounds"]==stats["focusBounds"],"comparison camera/bounds differ")
    require(validate(result,caps[0]["runtime"])==stats,"worksheet result differs")
    require(all((result/"source"/n).read_bytes()==blobs["original-authoring/"+n] for n in HELPERS),"source helper differs")
    out.mkdir();cases=[];focus=caps[0]["rows"][0]["focusDetail"]["camera"]
    for (name,directory,label,indices,recipe,recipefile),cap in zip(specs,caps,strict=True):
        root=result/name;dest=out/directory;dest.mkdir();(dest/"frames").mkdir();(dest/"checkpoints").mkdir()
        r=json.loads((root/"replay.json").read_text())
        require(json.loads((result/"source"/recipefile).read_text())==recipe,"recipe mismatch")
        require(cap["scope"]=="selected real states only; full replay retained" and cap["sampleIndices"]==[i for i in indices if i]
                and cap["sourceGLBSha256"]==r["sourceGLBSha256"]==sha((root/"final.glb").read_bytes())
                and [f["index"] for f in cap["rows"]]==cap["sampleIndices"],"capture mismatch")
        rec={f["index"]:f for f in cap["rows"]};rows=[]
        for i in indices:
            if i is None:rows.append(None);continue
            f=rec[i];rr=r["rows"][i-1];detail=f["focusDetail"];cp=root/f"checkpoints/{i:03}.glb"
            require(f["inputSha256"]==detail["inputSha256"]==rr["sha256"]==sha(cp.read_bytes())
                    and detail["camera"]==focus and detail["restoredSha256"]==f["nativeCaptureSha256"]
                    and detail["worldBounds"]==stats["focusBounds"],"focus/checkpoint binding differs")
            for entry,digest in ((f,f["nativeCaptureSha256"]),(detail,detail["sha256"])):
                file=root/"native"/entry["file"];require(sha(file.read_bytes())==digest,"capture bytes differ")
                shutil.copyfile(file,dest/"frames"/entry["file"])
            shutil.copyfile(cp,dest/"checkpoints"/cp.name)
            op=rr["operation"];card=recipe_parameter_card(op)
            params=list(card["parameters"]);text=f'{op["type"]} · node {op.get("node")}'
            if i in (45,47,49):
                angle=({45:90,47:180,49:270} if name=="fresh-control" else {45:120,47:240})[i]
                params=[f"绕轮毂中心 (0, 310, 0) mm · {angle}°",f"{len(op['moves'])} 个逻辑顶点"]
                text=f"vertexPatch(node={op['node']}, primitive=0, moves={len(op['moves'])})\n原地复制节点14后，实际等效 +Z 旋转 {angle}°"
            rows.append({"state":i,"label":card["operation"],"parameters":params,"triangles":f["triangleCount"],
                         "frame":f["file"],"detail":detail["file"],"source":[text]})
        for filename in ("final.arcd","final.glb","replay.json","report.json","native-history.json"):
            shutil.copyfile(root/filename,dest/filename)
        shutil.copyfile(root/"native/capture.json",dest/"capture.json")
        shutil.copyfile(result/"source"/recipefile,dest/"recipe.json")
        cases.append({"directory":directory,"label":label,"sourceHref":directory+"/recipe.json","sourceLabel":"完整原生配方（JSON）","rows":rows})
    shutil.copyfile(result/"experiment-result.json",out/"experiment-result.json")
    gap=stats["sweptBladeCageWireLowerBoundMm"];hoop=stats["sweptBladeHoopLowerBoundMm"]
    write_worksheet(out,title="三叶与四叶：绕同一个轮毂的旋转阵列",eyebrow="ARACHNE / 原生建模知识迁移 · 离线实验",
        intro="同一截面放样首件与同一机壳。左为当前运行时重新执行的四叶控制组，右为三叶实测迁移。复制时暂时重叠，随后才用原生顶点操作定位；这里显示定位后的真实状态而不是合成图。",
        cases=cases,stages=["首件：六截面放样","第二叶：90° / 120°","第三叶：180° / 240°","第四叶仅存在于控制组","网罩与完整装配"],
        notes=[("改变数量，不改变原始叶片",["3叶间隔120°，4叶间隔90°。逐面反向旋转对账，保留原始有向三角面与逐角 UV；顶点编辑会重新计算法线，不能说原法线严格不变。"]),
               ("装配边界",["两种型号都只作静态装饰，不评价风量、力学或电气安全。",f"基于实际三角形的 R-Z 保守距离下界：整个旋转范围距罩条 ≥{gap:.2f} mm、距环 ≥{hoop:.2f} mm。轮毂连接区不在此证明内。"]),
               ("为何不逐顶点讲解？",["首件的真实截面与旋转中心一次讲透，之后直接展示阵列定位；底层真实全部操作仍保存在配方与回放记录中。"])],
        original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n25-native-fan/index.html",default_detail=True)

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--runtime",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--worksheet-out",type=Path);args=a.parse_args()
    print(json.dumps(run(args.runtime.resolve(),args.out.resolve()),ensure_ascii=False,indent=2))
    if args.worksheet_out:worksheet(args.out.resolve(),args.worksheet_out.resolve())
