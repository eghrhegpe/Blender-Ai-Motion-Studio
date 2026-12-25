#!/usr/bin/env python3
"""Adapt verified native transaction captures to the existing, pinned V8 visual.
No native project edits, no new renderer, no historical key/menu claims.
Source evidence remains immutable. The plan is explicitly a new presentation
timeline (existing discrete holds; hero is separate), never a replacement for the old
hash-bound procedural player's timeline.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
from collections import Counter
import numpy as np
from PIL import Image

V8_BLOB = "590ad52aaef95db5e66cc5150ce9d190803174a6"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_bytes())


def safe_file(root, relative):
    root = Path(root).resolve()
    path = root / relative
    p = path.resolve(strict=True)
    require(path == p and p.is_file() and p.is_relative_to(root), "unsafe evidence path")
    return p


def unit(v):
    v = np.asarray(v, dtype=float)
    norm = np.linalg.norm(v)
    require(np.isfinite(v).all() and norm > 1e-12, "invalid camera basis")
    return v / norm


def projection(camera, width, height):
    require(camera.get("projection") == "orthographic", "only verified orthographic captures supported")
    target = np.asarray(camera["target"], dtype=float)
    back = unit(np.asarray(camera["eye"], dtype=float) - target)
    right = unit(np.cross(camera["up"], back))
    up = unit(np.cross(back, right))
    scale = height / float(camera["orthoHeight"])
    require(np.isfinite(target).all() and math.isfinite(scale) and scale > 0, "invalid camera extent")
    def project(points):
        p = np.asarray(points) - target
        return np.stack((p @ right * scale + width / 2, -p @ up * scale + height / 2, p @ back), axis=-1)
    return project, right, up


def geometry(raw, evidence):
    """Read exact GLB accessors and report-verified world matrices for ray tests.
    Unsupported layouts fail closed rather than producing a guessed location.
    """
    require(raw[:4] == b"glTF" and struct.unpack_from("<I", raw, 8)[0] == len(raw), "invalid GLB")
    length, typ = struct.unpack_from("<II", raw, 12)
    require(typ == 0x4E4F534A, "missing GLB JSON")
    d = json.loads(raw[20:20+length])
    blen, btyp = struct.unpack_from("<II", raw, 20+length)
    b = raw[28+length:]
    require(btyp == 0x004E4942 and blen == len(b), "missing GLB BIN")
    dtypes = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
    def accessor(i, components):
        a = d["accessors"][i]
        v = d["bufferViews"][a["bufferView"]]
        require(not a.get("sparse") and not a.get("normalized") and v.get("buffer", 0) == 0
                and a["type"] == ("VEC3" if components == 3 else "SCALAR"), "unsupported GLB accessor")
        dtype = np.dtype(dtypes[a["componentType"]])
        require((components == 3) == (dtype.kind == "f"), "unexpected GLB component type")
        offset = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride", dtype.itemsize * components)
        x = np.ndarray((a["count"], components), dtype=dtype, buffer=b,
                       offset=offset, strides=(stride, dtype.itemsize))
        require(np.isfinite(x).all(), "nonfinite GLB")
        return x
    faces, owners, opaque, double = [], [], [], []
    require(evidence["axis"] == "glTF right-handed Y up", "unexpected geometry coordinate frame")
    for n in evidence["nodes"]:
        if not n.get("visible", True):
            continue
        node = d["nodes"][n["node"]]
        require(node["mesh"] == n["mesh"], "GLB node evidence mismatch")
        m = np.asarray(n["worldMatrix"]).reshape(4, 4, order="F")
        for i, p in enumerate(d["meshes"][node["mesh"]]["primitives"]):
            require(p.get("mode", 4) == 4 and "indices" in p, "not an indexed triangle primitive")
            v = accessor(p["attributes"]["POSITION"], 3).astype(float)
            idx = accessor(p["indices"], 1).ravel()
            require(len(idx) % 3 == 0 and len(idx) and idx.max() < len(v), "invalid indices")
            require(n["primitives"][i]["triangleCount"] == len(idx)//3, "primitive inventory mismatch")
            world = v @ m[:3,:3].T + m[:3,3]
            ff = world[idx.reshape(-1,3)]
            material = d.get("materials", [])[p["material"]] if "material" in p else {}
            pbr = material.get("pbrMetallicRoughness", {})
            solid = (material.get("alphaMode", "OPAQUE") == "OPAQUE"
                     and pbr.get("baseColorFactor", [1,1,1,1])[3] >= .999
                     and not material.get("extensions", {}).get("KHR_materials_transmission", {}).get("transmissionFactor", 0))
            faces.extend(ff)
            owners.extend([n["node"]]*len(ff))
            opaque.extend([solid]*len(ff)); double.extend([material.get("doubleSided", False)]*len(ff))
    require(len(faces) == evidence["triangleCount"], "triangle inventory mismatch")
    return np.asarray(faces), np.asarray(owners), np.asarray(opaque), np.asarray(double)


def visible_anchor(projected, owners, opaque, double, selected, alpha):
    """Ray-depth comparison in the capture's exact orthographic camera.
    Occlusion, ambiguous depth, non-opaque hits and missing target all fail closed.
    Alpha additionally binds the projected location to actual captured pixels.
    """
    if not selected:
        return None
    a,b,c = projected.transpose(1,0,2)
    ab,ac = b-a,c-a
    det = ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0]
    area = abs(det)
    take = np.isin(owners, list(selected))
    allowed = take & opaque & (double | (det < 0)) & (area > .15)
    candidates = np.flatnonzero(allowed)
    if not len(candidates):
        return None
    centers = projected[candidates].mean(axis=1)
    center = projected[take].reshape(-1,3).mean(axis=0)
    order = np.argsort(np.linalg.norm(centers[:,:2]-center[:2],axis=1))
    # At most 96 interior triangle samples; no inference from object naming.
    for j in candidates[order[:96]]:
        q = projected[j].mean(axis=0)
        px,py = map(math.floor,q[:2]); x,y=px+.5,py+.5
        if not (2 <= px < alpha.shape[1]-2 and 2 <= py < alpha.shape[0]-2 and alpha[py,px] >= 250):
            continue
        dx,dy = x-a[:,0], y-a[:,1]
        safe = np.where(area > 1e-9, det, 1)
        u = (dx*ac[:,1]-dy*ac[:,0])/safe
        v = (ab[:,0]*dy-ab[:,1]*dx)/safe
        hits = (area>1e-9)&(u>=-1e-7)&(v>=-1e-7)&(u+v<=1.0000001)
        if not np.any(hits):
            continue
        depth = a[:,2]+ab[:,2]*u+ac[:,2]*v
        nearest = hits & (depth >= np.max(depth[hits])-1e-7)
        if np.all(take[nearest] & opaque[nearest]) and np.any(nearest & allowed):
            return [x,y]
    return None


def target_nodes(state):
    typ=state["operation"]["type"]
    diff=state.get("visibleDifference",{})
    selected=state.get("selection") or {}
    if typ in {"loft","addPrimitive","duplicateObjects","duplicate","extrude"} and diff.get("added"):
        active=diff["added"]
    elif diff.get("changedInventory"):
        active=diff["changedInventory"]
    else:
        active=selected.get("nodes") or ([selected["node"]] if type(selected.get("node")) is int else [])
    actual={n["node"] for n in state["geometry"]["nodes"] if n.get("visible",True)}
    active=set(active)
    require(active <= actual, "target is absent from verified state")
    source=set(state["operation"].get("nodes",[])) if typ in {"duplicateObjects","duplicate"} else set()
    return active, (source & actual)-active


def semantic(event,state):
    op=state["operation"]
    typ=op["type"]
    detail=""
    if typ=="loft":
        cue=f"{len(op['sections'])} 截面 · {op['segments']} 分段 · "+("封盖" if op.get("cap") else "开口")
    elif typ=="vertexPatch":
        cue=f"调整 {len(op['moves'])} 个实际顶点"
    elif typ=="assignMaterial":
        cue="材质 · "+str(op.get("name",""))
        detail=op.get("color","")
    elif typ=="duplicateObjects":
        cue=f"复制 {len(state.get('visibleDifference',{}).get('added', []))} 个部件"
        if isinstance(op.get("offset"), list):
            detail="原生位移 "+", ".join(f"{0 if abs(x)<1e-7 else x:.3g}" for x in op["offset"])
    elif typ=="addPrimitive":
        names={"cube":"立方体","cylinder":"圆柱","torus":"圆环","sphere":"球体"}
        cue=f"添加{names.get(op['shape'],op['shape'])} · {op.get('segments','?')} 分段"
    else:
        cue=f"原生事务 · {typ}"
    return {"title":str(event["name"]),"status":"原生事务回放 · GUI 未核验",
            "keys":[],"cue":cue,"detail":detail}


def read_bound(course, replay, author, checkpoints, archive):
    course=Path(course).resolve()
    replay=Path(replay).resolve(); author=Path(author).resolve(); checkpoints=Path(checkpoints).resolve()
    c=load(course); epath=course.parent/"events.json"; tpath=course.parent/"timeline.json"
    ep, tp=load(epath), load(tpath)
    for key,p in [("events",epath),("timeline",tpath)]:
        require(sha(p)==c["evidence"][key]["sha256"], f"course {key} digest mismatch")
    script=course.parent/Path(c["source"]["script"]).name
    require(sha(script)==c["evidence"]["script"]["sha256"],"script digest mismatch")
    npath=replay/"native/native-report.json"; rpath=replay/"replay/replay-report.json"
    native=load(npath); rr=load(rpath); comparison=load(replay/"film/checkpoint-comparison.json")
    require(native["status"]=="passed" and rr["status"]=="passed" and native["sourceOnly"]
            and rr["sourceOnly"] and rr["finalByteExact"], "missing verified native report")
    require(sha(rpath)==native["replayReportSha256"] and sha(npath)==tp["nativeReportSha256"],"report/timeline binding mismatch")
    require(sha(archive)==native["sourceArchiveSha256"]==rr["sourceArchiveSha256"]==comparison["sourceOnlyFinalArchiveSha256"],"archive mismatch")
    states=rr["states"]; frames=native["frames"]; events=ep["events"]; shots=tp["shots"]
    total=len(events)
    require(total>0 and len(states)==len(frames)==total+1 and len(shots)==total and comparison["statesMatched"]==total+1
            and comparison["status"]=="passed" and len(comparison["comparisons"])==total,"not one verified state per true native transaction")
    require(native["sourceGLBSha256"]==rr["sourceGLBSha256"]==states[-1]["sha256"],"final geometry mismatch")
    width,height=native["width"],native["height"]
    chapter={}
    for i,ch in enumerate(c["chapters"],1):
        start,end=ch["steps"]
        for j in range(start,end+1):
            require(j not in chapter,"overlapping chapters")
            chapter[j]=i
    require(len(chapter)==total and set(chapter)==set(range(total)),"chapter coverage mismatch")
    initial=safe_file(checkpoints,"000.glb")
    require(sha(initial)==states[0]["sha256"]==comparison["initialSha256"],"initial geometry mismatch")
    rows=[]
    for i,(event,state,row,shot,comp) in enumerate(zip(events,states[1:],frames[1:],shots,comparison["comparisons"]),1):
        require(event["index"]==i-1 and event["nativeStateIndex"]==i and state["index"]==row["index"]==i
                and shot["step"]==i-1 and shot["nativeStateIndex"]==i and comp["index"]==i and comp["match"],"step identity mismatch")
        require(event["nativeType"]==state["operation"]["type"] and event["checkpointSha256"]==state["sha256"]
                ==row["inputSha256"]==comp["sha256"],"state provenance mismatch")
        require(shot["nativeCaptureSha256"]==row["nativeCaptureSha256"] and shot["line"]==event["line"],"capture/source line mismatch")
        request=safe_file(author,f"op-{i:03}.json"); receipt=safe_file(author,f"receipt-{i:03}.json")
        require(sha(request)==event["requestSha256"]==comp["requestSha256"]
                and sha(receipt)==event["receiptSha256"]==comp["receiptSha256"],"transaction request/receipt digest mismatch")
        require(load(request)["operation"]["type"]==event["nativeType"] and load(request)["revision"]==i-1
                and load(receipt)["revision"]==i==event["nativeRevision"],"request/receipt revision or operation mismatch")
        glb=safe_file(checkpoints,f"{i:03}.glb")
        require(sha(glb)==state["sha256"],"checkpoint hash mismatch")
        png=safe_file(replay/"native",row["file"]); require(sha(png)==row["nativeCaptureSha256"],"native capture digest mismatch")
        with Image.open(png) as im:
            require(im.mode=="RGBA" and im.size==(width,height),"native alpha capture mismatch")
            alpha=np.asarray(im.getchannel("A"))
        require(np.any(alpha==0) and np.any(alpha>=250),"missing native model or transparency")
        project,right,up=projection(row["camera"],width,height)
        ff,owners,opaque,double=geometry(glb.read_bytes(),state["geometry"])
        projected=project(ff); active,source=target_nodes(state)
        anchors={}
        for label,ids in (("active",active),("source",source)):
            anchors[label]=visible_anchor(projected,owners,opaque,double,ids,alpha)
        sem=semantic(event,state)
        if active:
            part=ff[np.isin(owners,list(active))]
            if len(part):
                span=np.ptp(part.reshape(-1,3),axis=0)
                sem["annotation"]="范围 X/Y/Z · "+" × ".join(f"{span[k]*1000:.1f}" for k in [0,2,1])+" mm"
                if anchors["active"] is None and not sem["detail"]: sem["detail"]=sem["annotation"]
        axes={a:[float(right@v),-float(up@v)] for a,v in zip("XYZ",np.asarray([[1,0,0],[0,0,-1],[0,1,0]]))}
        # Ground grid follows the actual orthographic camera. Use 10 intervals
        # over the visible height, choosing a sane 1/2/5 metric spacing.
        scale=float(row["camera"]["orthoHeight"]); step=10**math.floor(math.log10(scale/8))
        step*=min((1,2,5,10),key=lambda t:abs(t*step-scale/8))
        b=state["geometry"]["bounds"]; radius=math.ceil(max(abs(v) for x in b.values() for v in x)/step+12)*step
        lines=[]
        if radius/step <= 120:
            for k in range(-round(radius/step),round(radius/step)+1):
                t=k*step
                for a,b in (([t,0,-radius],[t,0,radius]),([-radius,0,t],[radius,0,t])):
                    lines.append(project([a,b])[:,:2].reshape(-1).tolist())
        rows.append({"state":i,"eventIndex":i-1,"phase":chapter[i-1],"sourceLine":event["line"],"nativeType":event["nativeType"],
                     "nativeAlphaBounds":list(Image.fromarray(alpha).getbbox()),"png":str(png),"nativeCaptureSha256":sha(png),"checkpointSha256":state["sha256"],
                     "sourceFrame":shot["frame"],"anchors":anchors,"activeNodes":sorted(active),"sourceNodes":sorted(source),
                     "axisDirections":axes,"grid":lines,"op":sem})
    for i,row in enumerate(rows):
        end=rows[i+1]["sourceFrame"] if i+1<len(rows) else tp["frames"]
        require(end>row["sourceFrame"],"non-increasing source timeline")
        row["hold"]=end-row["sourceFrame"]
    require(rows[0]["sourceFrame"]==0,"source film must begin at frame zero")
    # Optional presentation framing for the first real creation/reshape pair.
    # This changes only the crop of the existing captured pixels, never a
    # geometry/camera assertion; both steps retain exactly the same crop.
    if total>=2 and rows[0]["nativeType"] in {"loft","addPrimitive"} and rows[1]["nativeType"]=="vertexPatch" and rows[0]["activeNodes"]==rows[1]["activeNodes"]:
        a,b=rows[0]["nativeAlphaBounds"],rows[1]["nativeAlphaBounds"]
        x1,y1,x2,y2=min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])
        gcd=math.gcd(width,height); unit_w,unit_h=width//gcd,height//gcd
        # Cap to 2.4× interpolation, require 15% safety margin in both axes.
        units=max(math.ceil(gcd/2.4),math.ceil((x2-x1)/(.70*unit_w)),math.ceil((y2-y1)/(.70*unit_h)))
        if units<gcd and gcd/units>=1.5:
            cw,ch=units*unit_w,units*unit_h
            left=max(0,min(width-cw,round((x1+x2-cw)/2)))
            top=max(0,min(height-ch,round((y1+y2-ch)/2)))
            if left<=x1<x2<=left+cw and top<=y1<y2<=top+ch:
                crop={"left":left,"top":top,"width":cw,"height":ch,"factor":width/cw,"scope":"same source pixels, no new geometry detail"}
                for row in rows[:2]: row["presentationCrop"]=crop

    return {"schema":"bams-native-transaction-v8-plan-v1","status":"passed","scope":"presentation-only, later verified ARCD prefix captures, not historical keys",
            "title":c["title"],"width":width,"height":height,"fps":tp["fps"],"sourceFrames":tp["frames"],
            "sourceCourseSha256":sha(course),"sourceArchiveSha256":sha(archive),"sourceEventsSha256":sha(epath),
            "sourceTimelineSha256":sha(tpath),"nativeReportSha256":sha(npath),"replayReportSha256":sha(rpath),
            "v8GitBlob":V8_BLOB,"chapters":[{"phase":i,"sourceFrame":ch["firstFrame"],"label":f"{i:02}"}
                         for i,ch in enumerate(c["chapters"],1)], "rows":rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("course","replay","author","checkpoints","archive","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    plan=read_bound(a.course,a.replay,a.author,a.checkpoints,a.archive)
    require(not a.out.exists(),"output must be fresh")
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf-8") as f: json.dump(plan,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(json.dumps({"states":len(plan["rows"]),"visibleAnchors":sum(r["anchors"]["active"] is not None for r in plan["rows"]),
                      "nativeTypes":dict(Counter(r["nativeType"] for r in plan["rows"])),"out":str(a.out)},ensure_ascii=False))


if __name__=="__main__":
    main()
