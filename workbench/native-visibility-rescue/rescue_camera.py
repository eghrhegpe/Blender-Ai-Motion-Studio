"""Offline candidate search only; the original native prefix is never changed.
Existing Arachne close-camera stencil and real GLB first-hit evaluator reused.
Run on independently verified missing-anchor probe rows, never publish as native evidence.
"""
from itertools import product
import math
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from arachne_visibility_candidates import close_candidates

def projected_grid_hits(raycast,camera,n,*,width=1280,height=720):
    if type(n) is not int or not 0<n<=len(raycast.bounds):
        raise ValueError('invalid prefix')
    if camera.get('projection')!='perspective' or camera.get('up')!=[0,1,0]:return None
    eye=np.asarray(camera['eye'],dtype=np.float64)
    f=np.asarray(camera['target'],dtype=np.float64)-eye
    if not np.all(np.isfinite(eye)) or not np.all(np.isfinite(f)) or np.linalg.norm(f)<1e-8:return None
    f/=np.linalg.norm(f);r=np.cross(f,[0,1,0])
    if np.linalg.norm(r)<1e-8:return None
    r/=np.linalg.norm(r);u=np.cross(r,f)
    aspect=width/height;tan=math.tan(math.radians(camera['fov']/2))
    if not np.isfinite(tan) or tan<=0:return None
    points=np.array(list(product(*zip(*raycast.bounds[n-1]))))-eye
    depth=points@f
    if depth.min()<=.05:return None
    screen=np.c_[(points@r)/(depth*tan*aspect),(points@u)/(depth*tan)]
    ndc_min,ndc_max=screen.min(0),screen.max(0)
    if abs(screen).max()>.84+1e-10:return None
    l,t=(ndc_min[0]+1)*width/2,(1-ndc_max[1])*height/2
    rr,b=(ndc_max[0]+1)*width/2,(1-ndc_min[1])*height/2
    if l<0 or rr>width or t<0 or b>height or rr-l<20 or b-t<20:return None
    hits=[]
    for u0 in range(1,6):
        for v0 in range(1,6):
            px=math.floor(l+(rr-l)*u0/6)+.5;py=math.floor(t+(b-t)*v0/6)+.5
            if not (24<=px<width-24 and height*255/720<=py<=height*666/720):continue
            x=2*px/width-1;y=1-2*py/height
            if raycast.first_hit(eye,f+x*tan*aspect*r+y*tan*u,n)==n:hits.append([px,py])
    return {'step':n,'targetRect':[l,t,rr,b],'safeGridHits':len(hits),'anchorCandidates':hits}

def rescue_camera(raycast,camera,n):
    bounds=raycast.bounds
    if type(n) is not int or not 0<n<=len(bounds):raise ValueError('invalid prefix')
    dist=max(.12,float(np.linalg.norm(bounds[n-1,1]-bounds[n-1,0])))
    candidates=close_candidates([bounds[n-1].tolist()],camera,margin=.65,min_distance=dist)
    for idx,c in enumerate(candidates):
        eye=np.asarray(c['camera']['eye'])
        if np.any(np.all((eye>=bounds[:n,0]-.003)&(eye<=bounds[:n,1]+.003),axis=1)):continue
        p=projected_grid_hits(raycast,c['camera'],n)
        if not p or p['safeGridHits']<3:continue
        if max(np.ptp(np.asarray(p['anchorCandidates']),axis=0))<12:continue
        return dict(c,selectedIndex=idx,candidateCount=len(candidates),proof=p)
    return None

def from_probe(input_dir,probe_dir):
    import json,hashlib
    from arachne_anchor_probe import verify
    from arachne_v8_bundle import source
    from arachne_glb_bounds import verified_document
    from arachne_visibility_proof import source_meshes
    input_dir,probe_dir=Path(input_dir),Path(probe_dir)
    record=json.loads((probe_dir/'anchor-probe-report.json').read_text())
    steps=record['steps']
    # Re-run the exact original source/actual capture receipt verification.
    verified=verify(input_dir,probe_dir,','.join(map(str,steps)))
    missing=[x for x in verified['results'] if not x['new']]
    data,proof,_,digests=source(input_dir)
    plan_bytes=(input_dir/'camera-plan.json').read_bytes();plan=json.loads(plan_bytes)
    doc,bin=verified_document((input_dir/'model.glb').read_bytes(),proof)
    ray=source_meshes(doc,bin,data['steps'],max((r['step'] for r in missing),default=steps[0]))
    return {'schema':'offline-native-visibility-rescue-candidates-v1','nativeProof':False,'publicReleaseEligible':False,
            'source':digests,'cameraPlanSha256':hashlib.sha256(plan_bytes).hexdigest(),
            'results':[{'step':r['step'],'originalFrame':r['frame'],'candidate':rescue_camera(ray,plan['frames'][r['frame']]['camera'],r['step'])} for r in missing]}

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input_dir',type=Path);p.add_argument('probe_dir',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();result=from_probe(a.input_dir,a.probe_dir)
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print({r['step']:r['candidate']['proof']['safeGridHits'] if r['candidate'] else None for r in result['results']})
