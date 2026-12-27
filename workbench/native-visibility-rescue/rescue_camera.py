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
_close_candidates=close_candidates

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

CONTEXT_WINDOWS=(1,3,6)
MIN_CONTEXT_CLEARANCE=.002
MIN_CONTEXT_INCIDENCE=.4
FARTHER_FALLBACK_OFFSET_FACTORS=(1.25,1.5,1.75)
FARTHER_FALLBACK_MIN_INCIDENCE=.2
FARTHER_FALLBACK_MIN_SAFE_HITS=5
FARTHER_FALLBACK_MIN_TARGET_HEIGHT_PX=200

def _box_clearance(eye,bounds):
    """Distance from a point to each finite AABB."""
    eye=np.asarray(eye,dtype=np.float64)
    return np.linalg.norm(np.maximum(np.maximum(bounds[:,0]-eye,eye-bounds[:,1]),0),axis=1)

def _target_triangle_hit(raycast,eye,direction,n):
    """Closest target triangle and cosine of its front-face incidence angle."""
    direction=np.asarray(direction,dtype=np.float64)
    direction/=np.linalg.norm(direction)
    tris=np.asarray(raycast.triangles[n-1],dtype=np.float64)
    v0=tris[:,0];e1=tris[:,1]-v0;e2=tris[:,2]-v0
    h=np.cross(direction,e2);det=np.einsum('ij,ij->i',e1,h);front=det>1e-10
    inv=np.divide(1.,det,out=np.zeros_like(det),where=front);sv=np.asarray(eye)-v0
    u=inv*np.einsum('ij,ij->i',sv,h);q=np.cross(sv,e1);v=inv*(q@direction)
    t=inv*np.einsum('ij,ij->i',e2,q)
    valid=front&(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(t>1e-7)
    if not valid.any():return None
    normals=np.cross(e1,e2);normals/=np.linalg.norm(normals,axis=1)[:,None]
    incidence=-(normals@direction);ids=np.flatnonzero(valid)
    j=ids[np.argmin(t[ids])]
    return {'triangle':int(j),'distance':float(t[j]),'incidenceCos':float(incidence[j])}

def _face_proof(raycast,camera,n,p):
    """Resolve every safe first hit to target geometry and a visible front face."""
    eye=np.asarray(camera['eye'],dtype=np.float64)
    f=np.asarray(camera['target'],dtype=np.float64)-eye;f/=np.linalg.norm(f)
    r=np.cross(f,[0,1,0]);r/=np.linalg.norm(r);u=np.cross(r,f)
    tan=math.tan(math.radians(camera['fov']/2));samples=[]
    for px,py in p['anchorCandidates']:
        x=2*px/1280-1;y=1-2*py/720
        hit=_target_triangle_hit(raycast,eye,f+x*tan*16/9*r+y*tan*u,n)
        if hit is None:return None
        samples.append({'pixel':[px,py],**hit})
    if not samples:return None
    return {'samples':samples,'minimumIncidenceCos':min(x['incidenceCos'] for x in samples)}

def _context_proof(raycast,camera,n,*,minimum_incidence=None):
    threshold=MIN_CONTEXT_INCIDENCE if minimum_incidence is None else minimum_incidence
    bounds=raycast.bounds;eye=np.asarray(camera['eye'],dtype=np.float64)
    inside=np.all((eye>=bounds[:,0]-.003)&(eye<=bounds[:,1]+.003),axis=1)
    clearance=_box_clearance(eye,bounds[:n])
    clearance[n-1]=np.inf
    distances=clearance.tolist()
    clearance=float(clearance.min())
    if not np.all(np.isfinite(eye)) or inside.any():return None
    p=projected_grid_hits(raycast,camera,n)
    if not p or p['safeGridHits']<3:return None
    if max(np.ptp(np.asarray(p['anchorCandidates']),axis=0))<12:return None
    if not math.isfinite(clearance) or clearance<MIN_CONTEXT_CLEARANCE:return None
    faces=_face_proof(raycast,camera,n,p)
    if not faces or faces['minimumIncidenceCos']<threshold:return None
    all_geometry=_all_geometry_proof(raycast,camera,n)
    if all_geometry is None:return None
    return {**p,'contextClearanceM':clearance,
            'clearanceByStep':{str(j+1):d for j,d in enumerate(distances) if j!=n-1},
            **all_geometry,
            'minimumIncidenceCos':faces['minimumIncidenceCos'],
            'faceSamples':faces['samples']}

def _all_geometry_proof(raycast,camera,n):
    """Prove the eye remains outside every source object, including the future."""
    bounds=raycast.bounds;eye=np.asarray(camera['eye'],dtype=np.float64)
    if not np.all(np.isfinite(eye)):return None
    if np.any(np.all((eye>=bounds[:,0]-.003)&(eye<=bounds[:,1]+.003),axis=1)):return None
    distances=_box_clearance(eye,bounds)
    # The eye must see the current target from outside it. Other objects with
    # coincident bounds are still independent occluders and stay in the check.
    distances[n-1]=np.inf
    clearance=float(distances.min())
    if not math.isfinite(clearance) or clearance<MIN_CONTEXT_CLEARANCE:return None
    return {'allGeometryClearanceM':clearance,
            'allClearanceByStep':{str(j+1):d for j,d in enumerate(distances.tolist()) if j!=n-1},
            'nearestAllGeometryStep':int(np.argmin(distances))+1,
            'eyeOutsideAllGeometry':True}

def _farther_fallback(camera,factor):
    """Preserve look direction and fit scale, moving only farther away."""
    eye=np.asarray(camera['eye'],dtype=np.float64)
    target=np.asarray(camera['target'],dtype=np.float64)
    direction=eye-target
    return {**camera,'eye':(target+direction*factor).tolist()}

def _farther_fallback_proof(raycast,camera,n):
    """A separately bounded, farther-only fallback for native testing."""
    p=_context_proof(raycast,camera,n,minimum_incidence=FARTHER_FALLBACK_MIN_INCIDENCE)
    if p is None or p['safeGridHits']<FARTHER_FALLBACK_MIN_SAFE_HITS:return None
    height=p['targetRect'][3]-p['targetRect'][1]
    if height<FARTHER_FALLBACK_MIN_TARGET_HEIGHT_PX:return None
    return {**p,'incidenceThreshold':FARTHER_FALLBACK_MIN_INCIDENCE,
            'minimumSafeGridHits':FARTHER_FALLBACK_MIN_SAFE_HITS,
            'minimumTargetHeightPx':FARTHER_FALLBACK_MIN_TARGET_HEIGHT_PX,
            'targetHeightPx':height}

def _farther_fallback_candidate(raycast,bases,n):
    """Try bounded offsets for all bases passing the fallback thresholds.

    This includes bases whose primary incidence falls between the fallback
    and primary thresholds. Otherwise a farther camera that becomes safer
    after moving could never enter the fallback search.
    """
    passed=[]
    for base in bases:
        for factor in FARTHER_FALLBACK_OFFSET_FACTORS:
            camera=_farther_fallback(base['camera'],factor)
            p=_farther_fallback_proof(raycast,camera,n)
            if p is None:continue
            passed.append({'camera':camera,'baseIndex':base['selectedIndex'],
                           'baseContextSteps':base['contextSteps'],
                           'searchStrategy':'farther-fallback',
                           'offsetFactor':factor,'incidenceThreshold':FARTHER_FALLBACK_MIN_INCIDENCE,
                           'proof':p})
    if not passed:return None
    return min(passed,key=lambda x:(-x['proof']['allGeometryClearanceM'],
                                     -x['proof']['contextClearanceM'],
                                     -x['proof']['minimumIncidenceCos'],
                                     x['baseIndex'],x['offsetFactor']))

def _versus_primary(primary,fallback):
    """Describe fallback tradeoffs without implying it is universally safer."""
    def height(p):
        if 'targetHeightPx' in p:return p['targetHeightPx']
        if 'targetRect' in p:return p['targetRect'][3]-p['targetRect'][1]
        return 0.
    keys=(('allGeometryClearanceM','allGeometryClearanceDeltaM','allGeometryClearanceNotWorse'),
          ('contextClearanceM','contextClearanceDeltaM','contextClearanceNotWorse'),
          ('minimumIncidenceCos','minimumIncidenceCosDelta','minimumIncidenceNotWorse'),
          ('safeGridHits','safeGridHitsDelta','safeGridHitsNotWorse'))
    compared={}
    for source,delta,not_worse in keys:
        compared[delta]=float(fallback['proof'][source]-primary['proof'][source])
        compared[not_worse]=bool(fallback['proof'][source]>=primary['proof'][source])
    fallback_height,primary_height=height(fallback['proof']),height(primary['proof'])
    compared['targetHeightPxDelta']=float(fallback_height-primary_height)
    compared['targetHeightNotWorse']=bool(fallback_height>=primary_height)
    compared['saferThanPrimary']=bool(all(compared[key] for _,_,key in keys) and
                                      compared['targetHeightNotWorse'])
    nearest=primary['proof'].get('nearestAllGeometryStep')
    compared['primaryNearestAllGeometryStep']=None if nearest is None else int(nearest)
    return compared

def rescue_camera(raycast,camera,n):
    bounds=raycast.bounds
    if type(n) is not int or not 0<n<=len(bounds):raise ValueError('invalid prefix')
    dist=max(.12,float(np.linalg.norm(bounds[n-1,1]-bounds[n-1,0])))
    candidates=close_candidates([bounds[n-1].tolist()],camera,margin=.65,min_distance=dist)
    for idx,c in enumerate(candidates):
        eye=np.asarray(c['camera']['eye'],dtype=np.float64)
        if np.any(np.all((eye>=bounds[:,0]-.003)&(eye<=bounds[:,1]+.003),axis=1)):continue
        p=projected_grid_hits(raycast,c['camera'],n)
        if not p or p['safeGridHits']<3:continue
        if max(np.ptp(np.asarray(p['anchorCandidates']),axis=0))<12:continue
        result=dict(c,strategy='close-target',contextSteps=[n],selectedIndex=idx,candidateCount=len(candidates),proof=p)
        # The selection is fixed by the source-prefix proof. Whole-scene
        # clearance remains a separately checked safety constraint.
        safety=_all_geometry_proof(raycast,result['camera'],n)
        if safety is None:continue
        result['proof']={**p,**safety}
        return result
    # The thin target above can fit many narrow boxes while its face remains
    # occluded. Try bounded suffixes that include its supporting geometry.
    # The farther-fallback bases are a prefix of this search with lower incidence
    # and hit-count thresholds, so no primary failure discards a usable fallback.
    farther_fallback_bases=[]
    primary_contexts=[]
    for steps in CONTEXT_WINDOWS:
        context_steps=list(range(max(1,n-steps+1),n+1))
        candidates=close_candidates(bounds[np.array(context_steps)-1].tolist(),camera,margin=.65,min_distance=dist)
        for idx,c in enumerate(candidates):
            eye=np.asarray(c['camera']['eye'],dtype=np.float64)
            inside=np.all((eye>=bounds[:,0]-.003)&(eye<=bounds[:,1]+.003),axis=1)
            if inside.any():continue
            base=dict(c,strategy='context',contextSteps=context_steps,
                      selectedIndex=idx,candidateCount=len(candidates))
            fallback=_farther_fallback_proof(raycast,c['camera'],n)
            if fallback is not None:farther_fallback_bases.append({**base,'proof':fallback})
            p=_context_proof(raycast,c['camera'],n)
            if p is None:continue
            primary_contexts.append({**base,'proof':p})
    if primary_contexts:
        result=primary_contexts[0]
        fallback=_farther_fallback_candidate(raycast,farther_fallback_bases,n)
        if fallback is not None:
            fallback['versusPrimary']=_versus_primary(result,fallback)
            result['fartherFallback']=fallback
        result['fartherFallbackSearch']={'baseCandidateCount':len(farther_fallback_bases),
                                         'offsetFactors':list(FARTHER_FALLBACK_OFFSET_FACTORS),
                                         'incidenceThreshold':FARTHER_FALLBACK_MIN_INCIDENCE,
                                         'minimumSafeGridHits':FARTHER_FALLBACK_MIN_SAFE_HITS,
                                         'minimumTargetHeightPx':FARTHER_FALLBACK_MIN_TARGET_HEIGHT_PX}
        return result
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
    # Historical selection uses its visible prefix only. The complete source
    # scene participates in eye-clearance proof and cannot alter that prefix.
    ray=source_meshes(doc,bin,data['steps'],len(data['steps']))
    return {'schema':'offline-native-visibility-rescue-candidates-v4','nativeProof':False,'publicReleaseEligible':False,
            'source':digests,'cameraPlanSha256':hashlib.sha256(plan_bytes).hexdigest(),
            'results':[{'step':r['step'],'originalFrame':r['frame'],'candidate':rescue_camera(ray,plan['frames'][r['frame']]['camera'],r['step'])} for r in missing]}

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input_dir',type=Path);p.add_argument('probe_dir',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();result=from_probe(a.input_dir,a.probe_dir)
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print({r['step']:r['candidate']['proof']['safeGridHits'] if r['candidate'] else None for r in result['results']})
