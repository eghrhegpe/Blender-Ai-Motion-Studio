#!/usr/bin/env python3
"""Compose a separate 3s Arachne hero orbit using the existing BAMS hero layout
and externally pinned V8 background, not a second geometry renderer. The
transaction film and its source timeline are untouched.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
import subprocess
import sys
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"engine"))
import render_plan
import typeface

PIN = "590ad52aaef95db5e66cc5150ce9d190803174a6"
W, H, FPS, N = 960, 540, 24, 72


def check(ok,why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def background(v8):
    b=Path(v8).read_bytes()
    check(hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==PIN,"V8 visual blob mismatch")
    code="""
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url),sharp=require('sharp');
const {background}=await import(pathToFileURL(process.argv[1]));
process.stdout.write(await sharp(background({kind:'intro'},{grid:[]},960,540)).png().toBuffer());
"""
    png=subprocess.check_output([os.environ.get("BAMS_ARCHIVE_NODE","node"),"--input-type=module","-e",code,str(Path(v8).resolve())])
    return Image.open(io.BytesIO(png)).convert("RGBA")


def intro_text(course):
    data=json.loads(Path(course).read_bytes())
    events_path=Path(course).parent/"events.json"
    b=events_path.read_bytes()
    check(sha(b)==data["evidence"]["events"]["sha256"],"course event binding mismatch")
    events=json.loads(b)["events"]
    check(data["source"]["steps"]==len(events)>0,"course steps mismatch")
    # This specific verified first operation is a loft, not a cube, not a
    # hand-made UI recording. Unknown opening operations remain explicit.
    first=events[0]
    kind,name=first["nativeType"],first["name"].split(" · ")[-1]
    if kind=="loft":
        subtitle="从"+name.replace("浅色","")+"截面开始"
    else:
        subtitle="从"+first["name"]+"开始"
    title=data["title"].split(" · ")[-1]
    # Use the course's real series number instead of a copied N26 label.
    number=re.match(r"N(\d+)\b",data["title"])
    number=number.group(1) if number else str(data.get("number", "—"))
    hint="放样 · 塑形 · 材质 · 复制" if {e["nativeType"] for e in events} >= {"loft","vertexPatch","assignMaterial","duplicateObjects"} else "真实原生事务 · 成品预览"
    return data,events,{"title":title,"number":number,"meta":"ARACHNE    /    原生建模    "+number,"subtitle":subtitle,"hint":hint,
                        "footer":f"{len(events)} 次真实事务  ·  {data['source']['parts']} 个可编辑部件"}


def archive_intro_text(plan,mesh_count=None):
    """Use only actual archive prefix facts; no made-up course or historical keys."""
    check(plan.get('schema')=='bams-native-archive-prefix-v1' and plan.get('status')=='passed','invalid archive prefix plan')
    rows=plan['rows'];n=plan['recipeOperations'];m=plan['storedMatrixFrames']
    check(n>0 and m>=0 and len(rows)==n+m and rows[0]['committedMeshOperation'] is True,'archive prefix event counts differ')
    kinds={r['nativeType'] for r in rows};first=rows[0]['nativeType']
    subtitle={'retopology':'从四边面网格开始','loft':'从截面放样开始'}.get(first,'从首个原生操作开始')
    # The archive plan projects the typed shape from the verified embedded
    # recipe, rather than inferring a shape from the translated display cue.
    shape=rows[0].get('nativePrimitiveShape')
    if shape is not None:
        check(first=='addPrimitive' and isinstance(shape,str) and bool(shape),'invalid archive primitive shape')
        subtitle={'plane':'从平面开始'}.get(shape,subtitle)
    hint=' · '.join(word for kind,word in [('retopology','四边面构造'),('loft','截面放样'),('vertexPatch','顶点调整'),('vertexBevel','顶点倒角'),('extrude','挤出'),('inset','内插'),('assignMaterial','材质'),('matrixFrame','刚体变换')] if kind in kinds)
    # Prefer the actual topology-changing sequence when native bridge/delete
    # is present; the old list remains unchanged for earlier courses.
    if {'deleteElements','bridgeEdges'} <= kinds:
        hint=' · '.join(word for kind,word in [('vertexBevel','圆角'),('deleteElements','删面'),('bridgeEdges','桥接'),('extrude','挤出'),('solidify','实体化')] if kind in kinds)
        # A later real loft introduces another construction method. Do not
        # let the earlier hardware topology conceal the appended operation.
        if 'loft' in kinds:
            hint += ' · 放样'
    if 'finalMeshObjectCount' in plan or 'finalPrimitiveCount' in plan:
        objects,primitives=plan.get('finalMeshObjectCount'),plan.get('finalPrimitiveCount')
        check(type(objects) is int and type(primitives) is int and 0<objects<=primitives and (mesh_count is None or mesh_count==primitives),'actual archive object/primitive count mismatch')
        mesh_count=objects
    footer=f'{n} 次原生操作' + (f' · {m} 个存档变换帧' if m else f' · {mesh_count} 个网格对象' if type(mesh_count) is int and mesh_count>0 else '')
    return {'title':plan['title'],'number':'','meta':'ARACHNE    /    原生建模','subtitle':subtitle,'hint':hint,'footer':footer},n


def registered_intro_text(proof,spec,mesh_count):
    """Actual registered scene title and part count, never a transaction claim."""
    n=proof.get("parts");chapters=proof.get("chapters");steps=spec.get("steps",[])
    check(proof.get("schema")=="arachne-full-derived-v1" and spec.get("scene")==proof.get("scene")
          and proof.get("allOriginalNodeMappingsVerified") is True and proof.get("individualHistoricalFramesAvailable") is False
          and type(n) is int and n==len(steps)>0 and type(chapters) is int and chapters+1==len(spec.get("chapters",[])) and chapters>0 and spec["chapters"][0].get("index")==0 and spec["chapters"][0].get("partCount")==0
          and type(mesh_count) is int and mesh_count>=n,"invalid registered-scene intro evidence")
    shape=steps[0].get("params",{}).get("shape")
    primitive={"cube":"立方体","cylinder":"圆柱体","cone":"圆锥体","sphere":"球体","ring":"圆环"}.get(shape)
    subtitle=f"从{primitive}开始" if primitive else "从首个部件开始"
    title=spec.get("title")
    check(isinstance(title,str) and title.strip(),"missing registered scene title")
    return {"title":title,"number":"","meta":"ARACHNE    /    场景构建","subtitle":subtitle,
            "hint":"原始几何 · 分章复盘","footer":f"{n} 个场景部件 · {chapters} 章"},n


def layout_image(bg,rgba,index,words,step_count,common_left=None):
    # The real Blender master movie uses this same hero_layout() with 1440×810
    # coordinates. Scale the existing regions once for our 960×540 delivery.
    s=2/3
    t=index/FPS
    u=max(0.0,min(1.0,t/.58));u=u*u*(3-2*u)
    layout=render_plan.hero_layout(title=words["title"],number=words["number"],subtitle=words["subtitle"],
                                  step_count=step_count,title_offset=round(14*(1-u)))
    canvas=bg.copy()
    x,y=[round(q*s) for q in layout.model_origin]
    check(rgba.size==(W-x,H),"native viewport extent differs from existing layout")
    alpha=rgba.getchannel("A");box=alpha.getbbox()
    check(box is not None and box[0]>1 and box[1]>1 and box[2]<rgba.width-1 and box[3]<rgba.height-1,
          "native orbit frame clips geometry")
    canvas.alpha_composite(rgba,(x,y))
    # Existing BAMS mark, text slots and title-offset motion, with V8 colors.
    draw=ImageDraw.Draw(canvas)
    colors=("#9bf1dd","#f1e7d3","#f1e7d3","#8da2a6","#8da2a6")
    rect=tuple(round(q*s) for q in layout.mark_rect)
    mx,my,mw,mh=rect;draw.rectangle((mx,my,mx+mw,my+mh),fill="#9bf1dd")
    for slot,key,color in zip((layout.meta,layout.title,layout.subtitle,layout.hint,layout.footer),
                              ("meta","title","subtitle","hint","footer"),colors):
        size=round(slot.font_size*s)
        face=typeface.font(size,slot.bold)
        msg=words[key]
        # Respect actual width against the current native-model left boundary,
        # retaining the shared slot and an editorial hierarchy.
        maxRight=x+(box[0] if common_left is None else min(common_left,box[0]))-15
        while round(slot.x*s)+face.getlength(msg)>maxRight and size>12:
            size-=1;face=typeface.font(size,slot.bold)
        check(round(slot.x*s)+face.getlength(msg)<=maxRight, "hero text conflicts with captured model")
        draw.text((round(slot.x*s),round(slot.y*s)),msg,font=face,fill=color,anchor="lm")
    return canvas.convert("RGB"),[box[0]+x,box[1]+y,box[2]+x,box[3]+y]


def run(capture,v8,course,out,archive_plan=None,registered_input=None):
    capture=Path(capture).resolve();out=Path(out).resolve()
    report_path=capture/"capture-report.json"
    raw=report_path.read_bytes();r=json.loads(raw)
    check(r["status"]=="passed" and r["geometry"]["geometryUnchanged"] and r["geometry"]["before"]==r["geometry"]["after"],"native orbit not verified")
    rows=r["rows"]
    check(r["frames"]==len(rows)==N and r["fps"]==FPS and r["seconds"]==3 and r["width"]==640 and r["height"]==540,"invalid native orbit format")
    check([x["index"] for x in rows]==list(range(N)) and abs(rows[-1]["angleDegrees"]-rows[0]["angleDegrees"]-15)<1e-6,"orbit count/angle mismatch")
    check(len({x["sha256"] for x in rows})==N,"repeated native captures")
    if registered_input is not None:
        check(course is None and archive_plan is None and r.get('sourceKind')=='registered-scene','registered intro requires registered capture')
        source=Path(registered_input);pb=(source/'proof.json').read_bytes();sb=(source/'steps.json').read_bytes();pr=json.loads(pb);sp=json.loads(sb)
        check(sha(pb)==r['sourceDerivedProofSha256'] and sha(sb)==r['sourceStepsSha256'] and pr['stepsSha256']==sha(sb) and pr['glbSha256']==r['sourceGLBSha256'] and pr['catalogInputs']['scene.arcd']['sha256']==r['sourceArchiveSha256'] and sp['renderCamera']==r['sourceCamera'] and r['registeredScene']==pr['scene'],'registered intro source mismatch')
        words,step_count=registered_intro_text(pr,sp,r['geometry']['before']['meshes'])
        source_fields={'sourceKind':'registered-scene','sourceDerivedProofSha256':sha(pb),'sourceStepsSha256':sha(sb),'registeredScene':pr['scene']}
    elif archive_plan is not None:
        check(course is None and r.get('archivePrefix') is True,'archive plan requires archive-prefix native capture')
        source=Path(archive_plan).read_bytes();plan=json.loads(source)
        check(sha(source)==r['sourcePlanSha256'] and plan['sourceArchiveSha256']==r['sourceArchiveSha256'] and plan['sourceGLBSha256']==r['sourceGLBSha256'] and plan['nativeReportSha256']==r['sourceNativeReportSha256'],'archive intro source mismatch')
        words,step_count=archive_intro_text(plan,r["geometry"]["before"]["meshes"])
        source_fields={'sourceArchivePlanSha256':sha(source),'sourceKind':'archive-only-prefix'}
    if registered_input is not None or archive_plan is not None:
        # The live native viewport already supplies every orbit frame. Fit all
        # text to their common left edge once so the title cannot change size.
        lefts=[]
        for row in rows:
            p=(capture/row['file']).resolve();check(p.is_relative_to(capture) and not p.is_symlink(),'unsafe orbit capture')
            b=p.read_bytes();check(sha(b)==row['sha256'],'native capture changed')
            with Image.open(io.BytesIO(b)) as im:
                check(im.mode=='RGBA' and im.getbbox() is not None,'invalid native alpha');lefts.append(im.getchannel('A').getbbox()[0])
        common_left=min(lefts)
        source_fields['commonNativeLeftPx']=common_left
    else:
        check(course is not None and not r.get('archivePrefix') and r.get('sourceKind')!='registered-scene','course intro requires original course evidence')
        data,events,words=intro_text(course);step_count=len(events);common_left=None
        source_fields={'sourceCourseSha256':sha(Path(course).read_bytes())}
    check(not out.exists() and not out.is_relative_to(capture) and not capture.is_relative_to(out),"output overlaps source")
    out.mkdir();folder=out/"frames";folder.mkdir()
    bg=background(v8);proof=[]
    for index,row in enumerate(rows):
        p=(capture/row["file"]).resolve()
        check(p.is_relative_to(capture) and not p.is_symlink(),"unsafe raw capture")
        b=p.read_bytes();check(sha(b)==row["sha256"],"native capture changed")
        with Image.open(io.BytesIO(b)) as rgba:
            check(rgba.mode=="RGBA","non-alpha native capture")
            im,bbox=layout_image(bg,rgba,index,words,step_count,common_left)
        f=folder/f"{index:04}.png";im.save(f)
        proof.append({"index":index,"nativeCaptureSha256":row["sha256"],"compositeSha256":sha(f.read_bytes()),"actualYawDegrees":row["angleDegrees"],"modelBounds":bbox})
    video=out/"intro.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-n","-framerate","24","-start_number","0","-i",str(folder/"%04d.png"),"-frames:v","72","-c:v","libx264","-threads","2","-preset","veryfast","-crf","20","-pix_fmt","yuv420p","-an","-movflags","+faststart",str(video)],check=True)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(video)]))
    streams=probe["streams"];s=streams[0]
    check(len(streams)==1 and s["codec_type"]=="video" and s["codec_name"]=="h264" and s["profile"]=="High" and s["time_base"]=="1/12288"
          and s["width"]==W and s["height"]==H and s["pix_fmt"]=="yuv420p" and s["avg_frame_rate"]=="24/1"
          and int(s["nb_frames"])==N and abs(float(probe["format"]["duration"])-3)<1e-4,"intro encoded video mismatches lesson format")
    # Every encoded frame is an actual native capture + the shared title card,
    # not a freeze or fabricated motion.
    decoded=subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i",str(video),"-vf","scale=96:54:flags=area","-f","rawvideo","-pix_fmt","rgb24","-threads","1","-"])
    pix=96*54*3
    check(len(decoded)==pix*N,"decoded intro frame count mismatch")
    errors=[]
    for i in range(N):
        ref=Image.open(folder/f"{i:04}.png").resize((96,54),Image.Resampling.BOX).tobytes()
        errors.append(sum(abs(a-b) for a,b in zip(ref,decoded[i*pix:(i+1)*pix]))/pix)
    check(max(errors)<8,"decoded movie mismatches native-title composites")
    contact=Image.new("RGB",(W,H), "#142630")
    for i,k in enumerate((0,24,47,71)):
        im=Image.open(folder/f"{k:04}.png").resize((W//2,H//2))
        contact.paste(im,((i%2)*W//2,(i//2)*H//2))
    contact.save(out/"intro-contact.jpg",quality=92)
    output={"schema":"bams-arachne-hero-intro-v1","status":"passed","scope":"native camera-only 15-degree orbit; independent 3-second movie prefix, original event clock unchanged",
            "captureReportSha256":sha(raw),"sourceGLBSha256":r["sourceGLBSha256"],"sourceArchiveSha256":r["sourceArchiveSha256"],
            **source_fields,"v8GitBlob":PIN,"layout":"engine.render_plan.hero_layout, 2/3 scale",
            "text":words,"width":W,"height":H,"fps":FPS,"frames":N,"seconds":3,"nativeOrbitDegrees":rows[-1]["angleDegrees"]-rows[0]["angleDegrees"],
            "distinctNativeCaptures":N,"geometryInvariant":r["geometry"],"videoSha256":sha(video.read_bytes()),"videoBytes":video.stat().st_size,
            "decodedParity":{"samples":N,"maxRGB8MAE":max(errors),"threshold":8},"proof":proof}
    (out/"intro-report.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in output.items() if k not in ("proof","geometryInvariant")},ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ["capture","v8","out"]:
        parser.add_argument("--"+name,type=Path,required=True)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--course",type=Path);source.add_argument("--archive-plan",type=Path);source.add_argument("--registered-scene-input",type=Path)
    args=parser.parse_args();run(args.capture,args.v8,args.course,args.out,args.archive_plan,args.registered_scene_input)
