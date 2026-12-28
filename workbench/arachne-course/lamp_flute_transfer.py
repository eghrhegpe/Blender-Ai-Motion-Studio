#!/usr/bin/env python3
"""N23: periodic shade profile and matching independent brass trim."""
from __future__ import annotations
import argparse,copy,json,math,subprocess,sys,shutil,struct,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from radio_array_transfer import ROOT,HERE,unpack,pin_for,sha,dump,require,verify_fresh_replay
from archive_prefix_plan import glb_document,geometry_matrix,object_mesh_binding
from fan_radial_transfer import positions,triangles
COURSE="n23-native-lamp"
FLUTES=8
AMPLITUDE=.010
TUBE_SCALE=1.075

def source():
    blobs,_,recipe,events,_=unpack((ROOT/pin_for(COURSE)["bundle"]).read_bytes(),COURSE)
    helper,_,_,_,_=unpack((ROOT/pin_for("n25-native-fan")["bundle"]).read_bytes(),"n25-native-fan")
    return blobs,recipe["steps"],events,helper["original-authoring/native_studio.py"]

def profile(p, *, tube_scale=None):
    x,y,z=p;r=math.hypot(x,z);require(r>0,"radius must be positive")
    delta=AMPLITUDE*math.cos(FLUTES*math.atan2(z,x))
    rr=r+delta if tube_scale is None else .175+(r-.175)*tube_scale+delta
    yy=y if tube_scale is None else round(y*tube_scale,9)
    return [round(x*rr/r,9),yy,round(z*rr/r,9)]

def derive(ops, *, tube_scale=TUBE_SCALE):
    require(tube_scale in (1.,TUBE_SCALE),"unsupported tube experiment")
    require(len(ops)==37 and ops[21]["type"]=="vertexPatch" and ops[21]["node"]==7
            and len(ops[21]["moves"])==96 and ops[22]["type"]=="deleteElements" and ops[23]["type"]=="solidify"
            and ops[22]["node"]==7 and ops[22]["mode"]=="face"
            and ops[22]["parts"]==[{"primitive":0,"selected":list(range(142,188))}]
            and ops[23]["node"]==7 and ops[23]["mm"]==3 and ops[23]["direction"]=="in" and ops[23]["rim"] is True
            and ops[26]["type"]=="vertexPatch" and ops[26]["node"]==8 and len(ops[26]["moves"])==768,
            "unexpected pinned shade/rim sequence")
    require(all(len({i for i,_ in ops[k]["moves"]})==len(ops[k]["moves"]) for k in (21,26)),"duplicate logical point")
    out=copy.deepcopy(ops)
    require(sum(p[1]==-.078 for _,p in out[21]["moves"])==48 and sum(p[1]==.078 for _,p in out[21]["moves"])==48,"unexpected shade rings")
    out[21]["moves"]=[[i,profile(p) if p[1]<0 else p] for i,p in out[21]["moves"]]
    out[26]["moves"]=[[i,profile(p,tube_scale=tube_scale)] for i,p in out[26]["moves"]]
    return out

def author(ops,events,helpers,runtime,out,variant):
    sys.path.insert(0,str(helpers))
    from native_studio import Studio
    # Reuse the exact previously approved helper; override only project metadata
    # via its normal API call, without modifying any native operation.
    class LampStudio(Studio):
        def api(self,method,path,data=None):
            if method=="POST" and path=="/api/projects":
                data={**data,"name":"N23 Amber Lamp · "+("Eight-flute variant" if variant else "Fresh round control")}
            return super().api(method,path,data)
    s=LampStudio(out,runtime)
    try:
        for i,old in enumerate(ops,1):
            o=copy.deepcopy(old);o.pop("nodeName",None)
            if o["type"]=="addPrimitive":require(o.pop("node")==len(glb_document(s.current)[0].get("nodes",[])),"append order differs")
            label=events[i-1]["name"]
            if variant and i in (22,27):label=("八瓣周期轮廓 · 灯罩" if i==22 else "同相位轮廓 · 黄铜底边")
            s.op(label,o)
        s.finish()
    finally:s.stop()

def topology(t):
    from collections import Counter
    v,idx=np.unique(t.reshape(-1,3),axis=0,return_inverse=True)
    idx=idx.reshape(-1,3)
    edges=Counter();direct=Counter()
    for a,b,c in idx:
        for x,y in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((x,y)))]+=1;direct[(x,y)]+=1
    areas=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)/2
    require(float(areas.min())>1e-12 and all(a!=b for a,b in edges),"degenerate mesh")
    return {"vertices":len(v),"triangles":len(t),"boundary":sum(n==1 for n in edges.values()),
            "nonmanifold":sum(n>2 for n in edges.values()),"inconsistentWinding":sum(n==2 and direct[(a,b)]!=1 for (a,b),n in edges.items()),
            "euler":len(v)-len(edges)+len(t),"minAreaM2":float(areas.min())}

def angular_groups(p):
    # All source angular slices are multiples of 7.5 degrees.
    q=np.arctan2(p[:,2],p[:,0])/(2*math.pi/48)
    k=np.rint(q).astype(int)%48
    require(np.max(np.abs(q-np.rint(q)))<1e-5,"off-grid angular sample")
    return [p[k==i] for i in range(48)]

def coupling(outer,trim, *, tube_scale=TUBE_SCALE):
    # Prove the actual outer lower-ring samples lie inside the corresponding
    # actual faceted torus cross-section, not merely inside an analytic circle.
    a=angular_groups(outer);b=angular_groups(trim);margins=[];tube_error=[]
    for i,(ring,section) in enumerate(zip(a,b,strict=True)):
        require(len(ring)>0 and len(section)>0,"missing angular slice")
        q=np.unique(np.round(np.c_[np.linalg.norm(section[:,[0,2]],axis=1),section[:,1]],8),axis=0)
        center=np.array([.175+AMPLITUDE*math.cos(FLUTES*i*2*math.pi/48),.276])
        require(len(q)==16,"unexpected torus section count")
        tube_error.append(float(np.max(np.abs(np.linalg.norm(q-center,axis=1)-.004*tube_scale))))
        order=np.argsort(np.arctan2((q-center)[:,1],(q-center)[:,0]));q=q[order]
        p=np.array([np.linalg.norm(ring[0,[0,2]]),ring[0,1]])
        u=np.roll(q,-1,axis=0)-q;w=p-q
        dist=(u[:,0]*w[:,1]-u[:,1]*w[:,0])/np.linalg.norm(u,axis=1)
        margins.append(float(dist.min()))
    require(min(margins)>0 and max(tube_error)<1e-7,"trim section no longer encloses outer hem samples")
    return {"outerHemSamplesInsideTrim":48,"minimumSectionMarginMm":min(margins)*1000,"tubeRadiusMaxErrorMm":max(tube_error)*1000,"radialPlaneTubeRadiusMm":.004*tube_scale*1000}

def lip_coverage(shade,trim):
    p=np.unique(shade.reshape(-1,3),axis=0)
    rings=(p[np.isclose(p[:,1],.274,atol=1e-7,rtol=0)],p[p[:,1]<.274-1e-7])
    a,b,c=trim.transpose(1,0,2);e=b-a;f=c-a
    n=np.cross(e,f);n/=np.linalg.norm(n,axis=1)[:,None]
    ee=np.sum(e*e,axis=1);ef=np.sum(e*f,axis=1);ff=np.sum(f*f,axis=1);det=ee*ff-ef*ef
    require(np.all(det>0),"degenerate trim surface")
    def signed(q):
        u=a-q;v=b-q;w=c-q
        ul=np.linalg.norm(u,axis=1);vl=np.linalg.norm(v,axis=1);wl=np.linalg.norm(w,axis=1)
        den=ul*vl*wl+np.sum(u*v,axis=1)*wl+np.sum(v*w,axis=1)*ul+np.sum(w*u,axis=1)*vl
        winding=np.arctan2(np.sum(u*np.cross(v,w),axis=1),den).sum()/(2*math.pi)
        require(min(abs(winding),abs(winding-1))<1e-7,"ambiguous trim winding")
        delta=q-a;plane=np.sum(delta*n,axis=1);proj=delta-plane[:,None]*n
        de=np.sum(proj*e,axis=1);df=np.sum(proj*f,axis=1)
        x=(de*ff-df*ef)/det;y=(df*ee-de*ef)/det;inside=(x>=0)&(y>=0)&(x+y<=1)
        distances=[np.where(inside,np.abs(plane),np.inf).min()]
        for x,y in ((a,b),(b,c),(c,a)):
            d=y-x;t=np.clip(np.sum((q-x)*d,axis=1)/np.sum(d*d,axis=1),0,1)
            distances.append(np.linalg.norm(q-(x+t[:,None]*d),axis=1).min())
        return float(min(distances))*(1 if winding>.5 else -1)
    edges={tuple(sorted((tuple(a),tuple(b)))) for t in shade for a,b in zip(t,np.roll(t,-1,axis=0),strict=True)}
    results={}
    for name,ring in zip(("outer","inner"),rings,strict=True):
        require(len(ring)==48,"actual lower rim vertex count differs")
        ring=ring[np.argsort(np.arctan2(ring[:,2],ring[:,0]))]
        next_ring=np.roll(ring,-1,axis=0)
        require(all(tuple(sorted((tuple(a),tuple(b)))) in edges for a,b in zip(ring,next_ring,strict=True)),"sample edge not present in actual mesh")
        points=(ring[:,None,:]+np.arange(11)[None,:,None]/11*(next_ring-ring)[:,None,:]).reshape(-1,3)
        d=np.array([signed(q) for q in points])
        results[name]={"samples":len(d),"inside":int(np.sum(d>0)),"minSignedMarginMm":float(d.min()*1000)}
        # A sufficient, conservative continuous edge bound from adaptive
        # midpoint sampling of the actual straight mesh segments.
        check_cache={}
        def sd(q):
            key=tuple(q)
            if key not in check_cache:check_cache[key]=signed(q)
            return check_cache[key]
        def bound(a,b,da,db,depth=0):
            # signed distance is 1-Lipschitz: every point within L/2 of an endpoint
            low=min(da,db)-np.linalg.norm(b-a)/2
            if low>2.5e-5:return low
            if min(da,db)<=0 or depth==8:return low
            m=(a+b)/2;dm=sd(m)
            return min(bound(a,m,da,dm,depth+1),bound(m,b,dm,db,depth+1))
        if np.all(d>0):
            lower=min(bound(x,y,sd(x),sd(y)) for x,y in zip(ring,next_ring,strict=True))
            results[name]["continuousEdgeLowerBoundMm"]=float(lower*1000)
            results[name]["adaptiveSamples"]=len(check_cache)
    return results

def historical(c,blobs,changes):
    old=blobs["final.glb"];new=(c/"final.glb").read_bytes();a,ab=glb_document(old);b,bb=glb_document(new)
    for i in changes:a["asset"]["extras"]["arachneHardSurface"]["steps"][i-1]["uvLayout"]=4
    require(a==b and ab==bb,"historical final differs outside known metadata")
    states=json.loads(blobs["replay-report.json"])["states"];raw_equal=diagnostic=0
    for i,h in enumerate(states):
        raw=(c/f"checkpoints/{i:03}.glb").read_bytes();n=struct.unpack_from("<I",raw,12)[0];j=raw[20:20+n]
        jj=re.sub(rb'\{"type":"(?:inset|extrude|solidify)"[^{}]*\}',lambda m:m[0].replace(b'"uvLayout":4',b'"uvLayout":2'),j)
        raw_equal+=sha(raw)==h["sha256"];diagnostic+=sha(raw[:20]+jj+raw[20+n:])==h["sha256"]
    require(diagnostic==38,"historical checkpoint diagnostic differs")
    return {"rawMatches":raw_equal,"diagnosticMatches":diagnostic,"normalizationSteps":changes,"historicalFinalBinaryExact":True}

def validate(result,desc):
    blobs,ops,_,helper=source();var=derive(ops);c=result/"fresh-control";v=result/"variant"
    cr,_,cc=verify_fresh_replay(c,ops,desc["sourceCommit"],uv_normalization_types=("inset","extrude","solidify"))
    vr,_,vc=verify_fresh_replay(v,var,desc["sourceCommit"],uv_normalization_types=("inset","extrude","solidify"))
    require(cc==vc==[5,6,24],"unexpected historical metadata normalization")
    require(all(row["operation"].get("nodeName")==op.get("nodeName") for report,recipe in ((cr,ops),(vr,var))
            for row,op in zip(report["rows"],recipe,strict=True)),"stored names differ")
    require([r["sha256"] for r in cr["rows"][:21]]==[r["sha256"] for r in vr["rows"][:21]],"pre-shade states differ")
    a,ab=glb_document((c/"final.glb").read_bytes());b,bb=glb_document((v/"final.glb").read_bytes())
    require(len(a["nodes"])==len(b["nodes"])==12 and a["materials"]==b["materials"],"part/material inventory differs")
    for n in set(range(12))-{7,8}:
        require(object_mesh_binding(a,ab,n)==object_mesh_binding(b,bb,n) and np.array_equal(geometry_matrix(a["nodes"][n]),geometry_matrix(b["nodes"][n])),"unrelated node changed")
    def mesh(root,i,n):
        d,buf=glb_document((root/f"checkpoints/{i:03}.glb").read_bytes())
        return triangles(d,buf,n)[0]
    old=mesh(c,22,7);new=mesh(v,22,7)
    outer=np.unique(new.reshape(-1,3)[np.isclose(new.reshape(-1,3)[:,1],.274,atol=1e-7)],axis=0)
    top=lambda t:np.unique(t.reshape(-1,3)[np.isclose(t.reshape(-1,3)[:,1],.430,atol=1e-7)],axis=0)
    require(len(outer)==48 and np.array_equal(top(old),top(new)),"outer upper ring differs")
    lower=np.array([np.linalg.norm(g[0,[0,2]]) for g in angular_groups(outer)])
    expected=.176+AMPLITUDE*np.cos(FLUTES*np.arange(48)*2*math.pi/48)
    require(np.max(np.abs(lower-expected))<1e-7,"actual flute profile differs")
    opened=topology(mesh(v,23,7));shell=topology(mesh(v,24,7));trim=topology(mesh(v,37,8))
    require(opened["triangles"]==142 and opened["boundary"]==48 and opened["euler"]==1 and shell["triangles"]==380
            and shell["boundary"]==0 and shell["euler"]==2 and trim["triangles"]==1536 and trim["boundary"]==0 and trim["euler"]==0
            and all(x["nonmanifold"]==x["inconsistentWinding"]==0 for x in (opened,shell,trim)),"open/solidify/rim mesh topology differs")
    final_outer=positions(b,bb,7)[0];require(all(np.linalg.norm(final_outer-p,axis=1).min()<1e-7 for p in outer),"solidified mesh lost outer hem")
    stats=coupling(outer,positions(b,bb,8)[0])
    coverage=lip_coverage(mesh(v,37,7),mesh(v,37,8))
    require(all(x["inside"]==528 and x.get("continuousEdgeLowerBoundMm",0)>.025 for x in coverage.values()),"corrected trim does not enclose both actual lip edges")
    trial=result/"trial-4mm"
    tr,_,tc=verify_fresh_replay(trial,derive(ops,tube_scale=1.),desc["sourceCommit"],uv_normalization_types=("inset","extrude","solidify"))
    require(tc==cc and [r["sha256"] for r in tr["rows"][:26]]==[r["sha256"] for r in vr["rows"][:26]],"trial not same shade")
    negative=lip_coverage(mesh(trial,37,7),mesh(trial,37,8))
    require(negative["outer"]["inside"]==528 and negative["inner"]["inside"]<528,"4mm negative must expose inner edge")
    stats.update(lipCoverage=coverage,trial4mmCoverage=negative,trial4mmReplayExact=37,trial4mmGLBSha256=tr["sourceGLBSha256"])
    tris=sum(positions(b,bb,i)[1] for i in range(12));require(tris==4632,"triangle inventory differs")
    focus=[[-.192,.265,-.192],[.192,.445,.192]]
    stats.update(parts=12,triangles=tris,nonTargetExact=10,flutes=FLUTES,amplitudeMm=AMPLITUDE*1000,
          outerRadiusRangeMm=[float(lower.min()*1000),float(lower.max()*1000)],topOuterRingExact=True,
          opened=opened,shell=shell,trim=trim,focusBounds=focus,controlReplayExact=37,variantReplayExact=37,
          historicalDiagnostic=historical(c,blobs,cc),runtimeCommit=desc["sourceCommit"],
          variantGLBSha256=sha((v/"final.glb").read_bytes()),variantArchiveSha256=sha((v/"final.arcd").read_bytes()),
          scope="actual faceted trim; conservative adaptive numerical bounds cover both actual lower lip polygon edges, not whole surfaces or electrical/thermal certification")
    dump(result/"experiment-result.json",stats);return stats

def run_author(runtime,out):
    require(not out.exists() and not out.is_relative_to(ROOT/"courses"),"fresh path required")
    require(not sys.flags.optimize,"native helper uses asserts")
    blobs,ops,events,helper=source();var=derive(ops)
    desc=json.loads(subprocess.check_output([sys.executable,str(ROOT/"scripts/arachne_runtime.py"),"--runtime-dir",str(runtime)]))
    runtime=Path(desc["resources"]);out.mkdir();helpers=out/"source";helpers.mkdir()
    (helpers/"native_studio.py").write_bytes(helper);dump(helpers/"original-recipe.json",ops);dump(helpers/"variant-recipe.json",var);trial=derive(ops,tube_scale=1.);dump(helpers/"trial-recipe.json",trial)
    def one(name,recipe,isvar):
        p=out/name;author(recipe,events,helpers,runtime,p,isvar)
        with (p/"replay.json").open("xb") as f:subprocess.run([desc["node"],str(HERE/"replay.mjs"),str(runtime),str(p/"final.glb"),str(p/"states")],stdout=f,check=True)
    with ThreadPoolExecutor(max_workers=2) as ex:
        jobs=[ex.submit(one,*x) for x in (("fresh-control",ops,False),("trial-4mm",trial,True))]
        for j in jobs:j.result()
    one("variant",var,True)
    return desc

def capture(runtime, result, desc):
    for name in ("fresh-control","variant"):
        subprocess.run([desc["node"],str(HERE/"capture.mjs"),str(runtime),str(result/name),"fitted-oblique",
            "--sample-states","22,23,24,28,37","--focus-bounds","-.192,.265,-.192,.192,.445,.192"],check=True)

def worksheet(result,out):
    from native_transfer_worksheet import write_worksheet,bind_sampled_cases
    from scripts.archive_recipe_parameters import recipe_parameter_card
    _,ops,_,helper=source();var=derive(ops);trial=derive(ops,tube_scale=1.)
    stats=json.loads((result/"experiment-result.json").read_text())
    specs=[("fresh-control","round","圆形原型",[22,23,24,28,37],ops,"original-recipe.json"),
           ("variant","fluted","八瓣灯罩",[22,23,24,28,37],var,"variant-recipe.json")]
    caps=[json.loads((result/name/"native/capture.json").read_text()) for name,*_ in specs]
    require((result/"source/native_studio.py").read_bytes()==helper and
            json.loads((result/"source/trial-recipe.json").read_text())==trial,"source/negative recipe differs")
    require(validate(result,caps[0]["runtime"])==stats,"worksheet verification differs")
    def describe(name,i,op):
        card=recipe_parameter_card(op);params=list(card["parameters"]);text=f'{op["type"]} · node {op.get("node")}'
        if i==22:params=["48 方位 · 顶环固定",("底环半径176mm" if name=="fresh-control" else "底环半径166–186mm · 8瓣")]
        if i==24:params=["向内实体化 3mm","保留敞口、封边"]
        if i==28:params=["独立黄铜包边",("径向截面半径4mm" if name=="fresh-control" else "同相位轮廓 · 截面半径4.3mm")]
        return card["operation"],params,text
    cases=bind_sampled_cases(result,out,specs,caps,stats,describe,include_hero=True)
    trialdir=out/"trial-4mm";trialdir.mkdir()
    for filename in ("final.arcd","final.glb","replay.json","report.json"):
        shutil.copyfile(result/"trial-4mm"/filename,trialdir/filename)
    shutil.copyfile(result/"source/trial-recipe.json",trialdir/"recipe.json")
    write_worksheet(out,title="八瓣灯罩：从周期轮廓到真正装配",eyebrow="ARACHNE / 原生建模知识迁移 · 离线实验",
        intro="从服饰的重复轮廓迁移到独立灯罩与黄铜包边。左右均为真实 Arachne 新执行的原生存档，保留原底座和灯柱等十个部件。",
        cases=cases,stages=["轮廓：固定顶环、改变下环","删除底盖：真实敞口","内向增厚：3mm薄壳","独立包边：跟随轮廓","最终装配"],
        notes=[("不要只看外观",["初次八瓣原生试验沿用4mm径向截面半径，外缘528/528在包边内，而内缘只有184/528；最深采样露出0.106mm。试验存档保存在 trial-4mm 目录。"]),
               ("修正后的真实结果",["包边截面半径4.3mm后，内外缘各528/528通过；对实际连续直线边还有保守自适应数值距离下界。不是整面交互或灯具安全认证。"]),
               ("如何迁移到其他物件",["与裙褶一样，用一个周期函数控制重复轮廓；独立的合配部件必须使用同一相位，而不是只改变其中一件。改变截面后，重新验证薄壳和包边。"])],
        original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n23-native-lamp/index.html",default_detail=True)

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--runtime",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a.add_argument("--worksheet-out",type=Path);args=a.parse_args()
    result=args.out.resolve();desc=run_author(args.runtime.resolve(),result);stats=validate(result,desc)
    capture(Path(desc["resources"]),result,desc)
    if args.worksheet_out:worksheet(result,args.worksheet_out.resolve())
    print(json.dumps(stats,ensure_ascii=False,indent=2))
