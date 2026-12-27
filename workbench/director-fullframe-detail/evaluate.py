#!/usr/bin/env python3
"""Read-only feasibility study; not a production planner or renderer."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from arachne_detail_preflight import hold_requests
from arachne_director_verify import _project_box
from arachne_glb_bounds import verified_document, step_world_bounds
from arachne_v8_bundle import load, source

W,H=1280,720
SAFE=(26,82,1254,664)
STEPS={'n19':{584,654},'n20':{332,718,1154}}
NODE="""
import {deriveNativeDetailCamera} from './arachne_native_detail.mjs';
const chunks=[];for await(const c of process.stdin)chunks.push(c);
const req=JSON.parse(Buffer.concat(chunks));
const c=req.camera,bounds=req.bounds;
const d=c.eye.map((v,i)=>v-c.target[i]),r=Math.hypot(...d);
const az=Math.atan2(d[0],d[2]),el=Math.atan2(d[1],Math.hypot(d[0],d[2]));
const out=[];
for(let y=-90;y<=90;y+=5)for(let e=-40;e<=40;e+=5){
 const yaw=az+y*Math.PI/180,elev=el+e*Math.PI/180;
 if(Math.abs(elev)>75*Math.PI/180)continue;
 const changed={...c,eye:[c.target[0]+r*Math.sin(yaw)*Math.cos(elev),c.target[1]+r*Math.sin(elev),c.target[2]+r*Math.cos(yaw)*Math.cos(elev)]};
 out.push({yaw:y,elevation:e,camera:deriveNativeDetailCamera(changed,bounds,1280,720,true)});
}
console.log(JSON.stringify(out));
"""


def safe_rect(bounds,camera):
    try:r=_project_box(bounds,camera,W,H)
    except ValueError:return None
    return r if SAFE[0]<=r[0]<r[2]<=SAFE[2] and SAFE[1]<=r[1]<r[3]<=SAFE[3] else None


def tight_camera(bounds,camera):
    """Find closest full-object safe distance on the same ray by bisection,
    using the independent verifier projection rather than reimplementing it."""
    old=math.dist(camera['eye'],camera['target'])
    direction=[(a-b)/old for a,b in zip(camera['eye'],camera['target'])]
    def at(d):return dict(camera,eye=[v+d*x for v,x in zip(camera['target'],direction)])
    lo,hi=0.,old
    for _ in range(20):
        if safe_rect(bounds,at(hi)):break
        hi*=2
    else:raise ValueError('unable to fit finite native bounds in safe rectangle')
    for _ in range(44):
        mid=(lo+hi)/2
        if safe_rect(bounds,at(mid)):hi=mid
        else:lo=mid
    return at(hi*1.001)


def evaluate(request):
    bounds=request['bounds']; wide=[_project_box(bounds,c,W,H) for c in request['wideCameras']]
    size=[max(r[2]-r[0] for r in wide),max(r[3]-r[1] for r in wide)]
    wd=math.dist(request['camera']['eye'],request['camera']['target'])
    rows=json.loads(subprocess.check_output(['node','--input-type=module','-e',NODE],
                            cwd=ROOT/'scripts',input=json.dumps(request),text=True))
    modes={}
    for mode in ('existing-fit','tight-safe-fit'):
        scored=[]
        for entry in rows:
            camera=entry['camera'] if mode=='existing-fit' else tight_camera(bounds,entry['camera'])
            r=safe_rect(bounds,camera);distance=math.dist(camera['eye'],camera['target'])/wd
            if not r or distance>=.8:continue
            native=[r[2]-r[0],r[3]-r[1]]
            ratio=min(native[0]/size[0],native[1]/size[1])
            scored.append(dict(yaw=entry['yaw'],elevation=entry['elevation'],distanceRatio=distance,
                               ratio=ratio,fullDetailPixels=native,rect=r))
        valid=[r for r in scored if r['ratio']>=1.25]
        nearest=min(valid,key=lambda r:(math.hypot(r['yaw'],r['elevation']),-r['ratio']),default=None)
        modes[mode]=dict(geometricallySafe=len(scored),passing=len(valid),nearest=nearest,
                        best=max(scored,key=lambda r:r['ratio'],default=None))
    return dict(step=request['step'],unscaledWidePixels=size,requiredFullDetailPixels=[v*1.25 for v in size],modes=modes)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input-root',type=Path,required=True)
    args=ap.parse_args();report=[]
    for scene,ids in STEPS.items():
        p=args.input_root/scene;data,proof,total,digests=source(p)
        doc,binary=verified_document((p/'model.glb').read_bytes(),proof)
        index=load(p/'chapter-plans/chapter-index.json')
        for chapter in index['entries']:
            if not any(chapter['start']<=st<=chapter['end'] for st in ids):continue
            path=p/'chapter-plans'/chapter['planFile']
            from arachne_v8_bundle import sha,require
            require(sha(path)==chapter['planSha256'],'camera plan digest mismatch')
            for row in hold_requests(load(path),lambda st:step_world_bounds(doc,binary,data['steps'][st-1])):
                if row['step'] in ids:report.append(dict(scene=scene,**evaluate(row)))
    print(json.dumps({'scope':'CPU full-frame projection only; not actual native visibility or render proof',
                      'rows':report},indent=2))

if __name__=='__main__':main()
