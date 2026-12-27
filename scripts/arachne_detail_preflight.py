#!/usr/bin/env python3
"""Predict chapter detail geometry before starting costly native captures.

Only verified source GLB bounds and the already verified camera plan are used.
The ordinary inset is the preferred presentation; an infeasible inset may
fall back to a temporal, full-frame second camera without shrinking context.
This reports the projected crop/layout feasibility, not rendered pixels, ray
visibility, actual camera readback, or release eligibility. Native acceptance
still runs unchanged. The renderer's candidate fitter and the independent
verifier's projection/crop mathematics are deliberately both exercised.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

from arachne_director_verify import (
    _check_rect, _detail_layout, _expected_crop, _linked_detail_steps,
    _project_box, _schedule_transition,
)
from arachne_glb_bounds import verified_document, step_world_bounds
from arachne_v8_bundle import load, require, sha, source

W, H = 1280, 720
THRESHOLD = 1.25
FULLFRAME_SAFE = (26,82,1254,664)

# Keep camera candidate generation in the production JS module. Input is
# bounded to selected chapter holds, never the entire source GLB or film.
NODE_FIT = """
import * as detail from './arachne_native_detail.mjs';
const chunks=[];for await(const chunk of process.stdin)chunks.push(chunk);
const requests=JSON.parse(Buffer.concat(chunks).toString('utf8'));
const result=requests.map(({camera,bounds,wideCameras,fullframeWideCameras,auto,baseline})=>{
 try {
  const initial=detail.deriveNativeDetailCamera(camera,bounds,1280,720,auto);
  if(baseline||!auto)return {cameras:[initial]};
  if(typeof detail.deriveNativeDetailCandidates!=='function')
   throw Error('new production native detail candidate fitter is unavailable');
  try {
   return {cameras:detail.deriveNativeDetailCandidates(camera,bounds,1280,720,wideCameras)};
  } catch(err) {
   const fitError=String(err.message??err);
   if(typeof detail.deriveNativeFullframeCandidates!=='function')
    throw Error('production native full-frame fitter is unavailable');
   try {
    return {cameras:[],fitError,
            fullframeCameras:detail.deriveNativeFullframeCandidates(camera,bounds,1280,720,fullframeWideCameras)};
   } catch(fullframeErr) {
    return {cameras:[],fitError,fullframeCameras:[],fullframeFitError:String(fullframeErr.message??fullframeErr)};
   }
  }
 } catch(err) { return {cameras:[],fitError:String(err.message??err)}; }
});
process.stdout.write(JSON.stringify(result));
"""


def candidate_cameras(requests, baseline=False):
    if not requests:
        return []
    args=[dict(r,baseline=baseline) for r in requests]
    # Node resolves this relative module from scripts, and receives data only
    # through stdin. No shader/browser/renderer/runtime invocation.
    call=subprocess.run(
        ['node','--input-type=module','-e',NODE_FIT],
        cwd=Path(__file__).resolve().parent, input=json.dumps(args),
        text=True, encoding='utf-8', capture_output=True, check=True)
    result=json.loads(call.stdout)
    require(isinstance(result,list) and len(result)==len(requests) and
            all(isinstance(row,dict) and isinstance(row.get('cameras'),list) and
                isinstance(row.get('fullframeCameras',[]),list) for row in result),'invalid fitter result')
    return result


def hold_requests(plan,bounds_for):
    """Select the exact independently required auto-detail holds and frames."""
    from arachne_director_plan import SEMANTIC_POLICIES
    auto=(plan.get('semanticPolicy') in SEMANTIC_POLICIES or
          (plan.get('visibilityClose') or {}).get('policy')=='first-blocked-pair-v1')
    selected=_linked_detail_steps(plan)
    # Only plans which actually use automatic detail scope.
    require(auto or plan.get('layoutPrefix')=='verified-first-chapter-layout-v1',
            'unsupported chapter detail scope')
    requests=[]
    for st in selected:
        indices=[i for i,r in enumerate(plan['frames']) if r['sourceStep']==st]
        require(len(indices)>=12 and indices==list(range(indices[0],indices[-1]+1))
                and all(plan['frames'][i]['representative'] for i in indices),
                'invalid linked representative hold')
        settled,_,_,_=_detail_layout(plan)
        active=[]
        for j,i in enumerate(indices):
            transition=_schedule_transition(j,len(indices),settled_width=settled)
            if transition['popupOpacity']>0:
                active.append(i)
        require(active,'no active popup frames')
        # Full-frame fallback now allocates six contiguous teaching-rail
        # frames after the original opening wide image. Only hold indices
        # 7..H-2 show the unscaled second camera, with exact wide endpoints.
        # Do not reuse the inset (4..H-5) denominator, which would silently
        # ignore later wide camera motion.
        fullframe=indices[7:-1]
        require(fullframe,'no active full-frame detail frames')
        requests.append({'step':st,'auto':auto,'camera':plan['frames'][indices[0]]['camera'],
                         'bounds':bounds_for(st),'frames':active,
                         'wideCameras':[plan['frames'][i]['camera'] for i in active],
                         'fullframeFrames':fullframe,
                         'fullframeWideCameras':[plan['frames'][i]['camera'] for i in fullframe]})
    return requests


def independent_score(plan,request,camera):
    """Independently score every visible popup frame at its settled extent."""
    bounds=request['bounds'];auto=request['auto']
    settled,rw,rh,margin=_detail_layout(
        plan,{'detailLayoutPolicy':'adaptive-native-v2'} if auto else None)
    rect=_check_rect(_project_box(bounds,camera,W,H),W,H)
    tall=auto and (rect[2]-rect[0])/(rect[3]-rect[1])<.85
    if tall:
        rw,rh=240,320
    _,_,sw,sh=_expected_crop(rect,W,H,margin,tall)
    detail=[(rect[2]-rect[0])*rw/sw,(rect[3]-rect[1])*rh/sh]
    first=request['camera']
    distance=math.dist(camera['eye'],camera['target'])
    original_distance=math.dist(first['eye'],first['target'])
    distance_pass=distance<.8*original_distance
    expected_center=[(a+b)/2 for a,b in zip(*bounds)]
    require(all(abs(x-y)<=2e-5 for x,y in zip(camera['target'],expected_center)),
            'detail camera not centered on source bounds')
    outcomes=[]
    for frame,widecam in zip(request['frames'],request['wideCameras']):
        wide=_check_rect(_project_box(bounds,widecam,W,H),W,H)
        context=[(wide[2]-wide[0])*settled/W,(wide[3]-wide[1])*settled/W]
        ratio=min(detail[0]/context[0],detail[1]/context[1])
        outcomes.append({'planFrame':frame,'ratio':ratio,'contextPixels':context})
    worst=min(outcomes,key=lambda row:row['ratio'])
    return dict(worst,detailPixels=detail,sourceDetailPixels=[rect[2]-rect[0],rect[3]-rect[1]],
                distancePass=distance_pass,
                panelPixels=[rw,rh],layout='portrait' if tall else 'landscape',
                cameraDistance=distance,wideDistance=original_distance)


def fullframe_score(request,camera):
    """Independently score a real second-camera candidate at full viewport size.

    The wide denominator is the original, unshrunk native projection. Compare
    both axes against *every* shown wide camera in this hold, not one lucky
    frame or the already shrunk inset layout.
    """
    bounds=request['bounds']
    rect=_check_rect(_project_box(bounds,camera,W,H),W,H)
    left,top,right,bottom=FULLFRAME_SAFE
    require(left<=rect[0]<rect[2]<=right and top<=rect[1]<rect[3]<=bottom,
            'full-frame target projection intersects safety band')
    require(camera.get('projection')=='perspective' and
            camera['projection']==request['camera']['projection'] and
            abs(camera['fov']-request['camera']['fov'])<=1e-8,
            'full-frame candidate changes native projection/FOV')
    detail=[rect[2]-rect[0],rect[3]-rect[1]]
    distance=math.dist(camera['eye'],camera['target'])
    original_distance=math.dist(request['camera']['eye'],request['camera']['target'])
    frames=request['fullframeFrames']
    wide_cameras=request['fullframeWideCameras']
    require(frames and len(frames)==len(wide_cameras),'missing exact full-frame denominator')
    # Match production fitter: the closer-than-.8 constraint applies to the
    # first original wide camera and every wide camera replaced by close.
    closest_distance=min(original_distance,
                         *(math.dist(wide['eye'],wide['target']) for wide in wide_cameras))
    expected_center=[(a+b)/2 for a,b in zip(*bounds)]
    require(all(abs(x-y)<=2e-5 for x,y in zip(camera['target'],expected_center)),
            'full-frame camera not centered on source bounds')
    outcomes=[]
    for frame,widecam in zip(frames,wide_cameras):
        wide=_check_rect(_project_box(bounds,widecam,W,H),W,H)
        context=[wide[2]-wide[0],wide[3]-wide[1]]
        ratio=min(detail[0]/context[0],detail[1]/context[1])
        outcomes.append({'planFrame':frame,'ratio':ratio,'contextPixels':context})
    worst=min(outcomes,key=lambda row:row['ratio'])
    return dict(worst,detailPixels=detail,sourceDetailPixels=detail,
                distancePass=distance<.8*closest_distance,
                panelPixels=[W,H],layout='fullframe',safeRect=list(FULLFRAME_SAFE),
                cameraDistance=distance,wideDistance=original_distance,
                closestWideDistance=closest_distance)


def score_request(plan,request,fit):
    candidates=fit['cameras'];scored=[];errors=[]
    if fit.get('fitError'):errors.append({'candidate':None,'reason':fit['fitError']})
    for i,camera in enumerate(candidates):
        try:
            result=independent_score(plan,request,camera)
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
            errors.append({'candidate':i,'reason':str(exc)})
            continue
        scored.append(dict(result,candidate=i))
    passing=[r for r in scored if r['ratio']>=THRESHOLD and r['distancePass']]
    settled,rw,rh,_=_detail_layout(plan,{'detailLayoutPolicy':'adaptive-native-v2'} if request['auto'] else None)
    try:
        wide=[_check_rect(_project_box(request['bounds'],cam,W,H),W,H) for cam in request['wideCameras']]
        required=[max(r[2]-r[0] for r in wide)*settled/W*THRESHOLD,
                  max(r[3]-r[1] for r in wide)*settled/W*THRESHOLD]
        panels=[(rw,rh)]+([(240,320)] if request['auto'] else [])
        panel_possible=any(required[0]<=a and required[1]<=b for a,b in panels)
    except ValueError:
        required=None;panel_possible=False
    # A geometry-valid inset remains the preferred native path. A failed
    # production inset fitter may supply full-frame fallback candidates.
    # Independently re-check every one; never assume its JS score is correct.
    fullframes=fit.get('fullframeCameras',[]);full_scored=[];full_errors=[]
    if fit.get('fullframeFitError'):
        full_errors.append({'candidate':None,'reason':fit['fullframeFitError']})
    if request['auto'] and not candidates and fit.get('fitError'):
        for i,camera in enumerate(fullframes):
            try:
                result=fullframe_score(request,camera)
            except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
                full_errors.append({'candidate':i,'reason':str(exc)})
                continue
            full_scored.append(dict(result,candidate=i))
    full_passing=[r for r in full_scored if r['ratio']>=THRESHOLD and r['distancePass']]
    selected=passing[0] if passing else full_passing[0] if full_passing else (
        max(full_scored,key=lambda r:r['ratio']) if full_scored else
        max(scored,key=lambda r:r['ratio']) if scored else None)
    mode='inset' if passing else 'fullframe' if full_passing else None
    return {'step':request['step'],'popupFrames':len(request['frames']),'candidateCount':len(candidates),
            'geometryPassingCandidates':len(passing),'requiredDetailPixels':required,
            'panelExtentCanFitRequiredPixels':panel_possible,
            'fullframeCandidateCount':len(fullframes),
            'fullframeCloseFrames':len(request['fullframeFrames']),
            'fullframeGeometryPassingCandidates':len(full_passing),
            'selectedMode':mode,'status':'predicted-pass' if mode else 'predicted-fail',
            'selectedPrediction':selected,
            'candidateErrors':errors,'fullframeCandidateErrors':full_errors}



def preflight(input_dir,baseline=False):
    input_dir=Path(input_dir)
    data,proof,total,digests=source(input_dir)
    directory=input_dir/'chapter-plans'
    index_path=directory/'chapter-index.json';index=load(index_path)
    require(index.get('schema')=='arachne-native-chapter-index-v1' and
            index.get('complete') is False and index.get('sourceTotalSteps')==total and
            index.get('sourceStepsSha256')==digests['stepsSha256'] and
            index.get('glbSha256')==digests['glbSha256'],'chapter index/source mismatch')
    doc,binary=verified_document((input_dir/'model.glb').read_bytes(),proof)
    requests=[];plans=[];chapters=[];next_step=1
    for chapter in index['entries']:
        start,end=chapter['start'],chapter['end']
        require(start==next_step and start<=end<=total,'invalid chapter coverage')
        next_step=end+1
        if chapter['kind']=='fixed-native-material-annex':
            require(data.get('glassAnnex') and start==end==total==len(data['steps'])+1 and
                    chapter.get('planFile') is None and chapter.get('planSha256') is None and
                    chapter.get('encodedFrameCount')==24,'invalid material annex')
            chapters.append({'start':start,'end':end,'kind':chapter['kind'],'holds':[]})
            continue
        require(chapter['kind']=='director' and chapter['planFile']==f'chapter-{start:06d}-{end:06d}.json',
                'unsupported chapter entry')
        file=directory/chapter['planFile']
        require(not file.is_symlink() and sha(file)==chapter['planSha256'],'chapter camera plan hash mismatch')
        plan=load(file)
        require(plan.get('stepsSha256')==digests['stepsSha256'] and plan.get('sourceStart')==start and
                plan.get('sourceStepCount')==end-start+1,'chapter camera plan/source range mismatch')
        chapter_requests=hold_requests(plan,lambda st: step_world_bounds(doc,binary,data['steps'][st-1]))
        require(all(start<=r['step']<=end for r in chapter_requests),'detail hold outside chapter')
        result={'start':start,'end':end,'kind':chapter['kind'],'holds':[]}
        chapters.append(result)
        for request in chapter_requests:
            requests.append(request);plans.append((plan,result))
    require(next_step==total+1 and bool(chapters),'incomplete chapter coverage')
    actual=candidate_cameras(requests,baseline)
    for request,candidates,(plan,result) in zip(requests,actual,plans):
        result['holds'].append(score_request(plan,request,candidates))
    rows=[h for c in chapters for h in c['holds']]
    failing=[dict(h,chapterStart=c['start'],chapterEnd=c['end']) for c in chapters for h in c['holds']
             if h['status']=='predicted-fail']
    return {'schema':'arachne-detail-projection-preflight-v1','scene':proof['scene'],
            'source':digests,'chapterIndexSha256':sha(index_path),'baseline':baseline,
            'threshold':THRESHOLD,'status':'predicted-fail' if failing else 'predicted-pass',
            'detailHolds':len(rows),'popupFrames':sum(r['popupFrames'] for r in rows),
            'predictedInsetHolds':sum(r['selectedMode']=='inset' for r in rows),
            'predictedFullframeHolds':sum(r['selectedMode']=='fullframe' for r in rows),
            'failingHolds':failing,'chapters':chapters,
            'scope':'CPU projected geometry only; no rendered pixels, native first-hit, camera readback, composition, or release claim'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--baseline',action='store_true',help='diagnose original single-angle fitter')
    parser.add_argument('--require-pass',action='store_true',help='return nonzero for predicted failure; native gate still required')
    parser.add_argument('--out',type=Path)
    args=parser.parse_args();report=preflight(args.input,args.baseline)
    rendered=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if args.out:
        args.out.write_text(rendered,encoding='utf-8')
    else:
        print(rendered,end='')
    print(f"{report['scene']}: {report['status']}, {len(report['failingHolds'])}/{report['detailHolds']} predicted failing holds",
          file=sys.stderr)
    return int(args.require_pass and report['status']!='predicted-pass')


if __name__=='__main__':
    sys.exit(main())
