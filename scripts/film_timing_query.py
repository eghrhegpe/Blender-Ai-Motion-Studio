"""Read-only timing queries across existing validated teaching evidence.

This module does not render, publish, write a manifest, verify pixels or prove
GUI operations. Native source step numbering and native movie fps are preserved.
A procedural interval is a navigation interval after a sampled shot; it is not
proof that an unsampled event, or every intervening encoded frame, was captured.
"""
from bisect import bisect_right
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

# Existing contracts are authoritative; this adapter does not replace them.
try:
    from .arachne_timing_projection import from_manifest
except ImportError:
    from arachne_timing_projection import from_manifest

if __package__ in (None,''):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine.procedural_contract import load_bound


def need(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def digest(value):
    return isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value) is not None


def duration_ok(seconds, frames, fps):
    return type(seconds) in (int,float) and abs(Fraction(str(seconds))-Fraction(frames,fps))<=Fraction(1,10**8)


def group_intervals(records):
    """Collapse contiguous equal source ids; keep actual source-step order."""
    steps=[]
    for step,a,b in records:
        if steps and steps[-1]['step']==step:
            need(steps[-1]['endFrame']==a,'noncontiguous repeated source step')
            steps[-1]['endFrame']=b
        else:
            need(not steps or (step>steps[-1]['step'] and a>=steps[-1]['endFrame']),'reordered source steps')
            steps.append(dict(step=step,startFrame=a,endFrame=b))
    return steps


def project_arachne(source_bytes, manifest):
    result=from_manifest(source_bytes,manifest)
    full=result['sourceStart']==1 and result['sourceEnd']==result['totalSteps']
    return dict(result,outroFrameCount=0,coverageKind='all-source-steps',
                sourceCoverageComplete=full,allSourceStepsSampled=full,
                sourceSchema=manifest['schema'],sourceIndexBase=1,sourceSha256=hashlib.sha256(source_bytes).hexdigest())


def project_blender(source_bytes, proof):
    """Project a formal shared proof, bound to the original course JSON bytes."""
    need(proof.get('schema')=='bams.formal.shared.v1','not a formal Blender proof')
    source=proof.get('export',{}).get('source',{})
    source_sha=hashlib.sha256(source_bytes).hexdigest()
    need(isinstance(source,dict) and len(source)==1 and next(iter(source.values()))==source_sha,'Blender course source SHA mismatch')
    course=json.loads(source_bytes)
    total_steps=sum(len(c['steps']) for c in course['chapters'])
    t=proof.get('timeline',{})
    fps,intro,outro,total=(t.get(k) for k in ('fps','introEnd','outroStart','totalFrames'))
    need(integer(fps,1) and integer(intro) and integer(outro,1) and integer(total,1) and intro<outro<=total,'invalid Blender bookend timeline')
    need(integer(proof.get('fps'),1) and proof['fps']==fps and
         integer(proof.get('frames'),1) and proof['frames']==total and duration_ok(proof.get('duration'),total,fps),'Blender proof timeline mismatch')
    videos=[stream for stream in proof.get('probe',{}).get('streams',[]) if stream.get('codec_type')=='video']
    need(len(videos)==1 and int(videos[0].get('nb_read_frames',-1))==total and Fraction(videos[0].get('r_frame_rate','0/1'))==fps,'Blender probe timeline mismatch')
    records=proof.get('records')
    need(isinstance(records,list) and len(records)==total,'Blender proof frame count mismatch')
    spans=[]
    for i,row in enumerate(records):
        need(type(row.get('sourceFrame')) is int and row['sourceFrame']==i and digest(row.get('sha256')),'missing/reordered Blender source frame')
        expected='intro' if i<intro else 'outro' if i>=outro else 'operation'
        need(row.get('kind')==expected,'Blender record/bookend mismatch')
        if expected=='operation':
            step=row.get('step');need(integer(step,1) and step<=total_steps,'invalid Blender step')
            spans.append((step,i,i+1))
        else:need('step' not in row,'bookend must not claim source step')
    steps=group_intervals(spans)
    need([r['step'] for r in steps]==list(range(1,total_steps+1)),'missing Blender source steps')
    return dict(fps=fps,encodedFrameCount=total,introFrameCount=intro,outroFrameCount=total-outro,
                sourceStart=1,sourceEnd=total_steps,totalSteps=total_steps,complete=True,
                coverageKind='all-source-steps',sourceCoverageComplete=True,allSourceStepsSampled=True,
                sourceSchema=proof['schema'],sourceIndexBase=1,sourceSha256=source_sha,steps=steps)


def project_procedural_bound(bound, verified_intro=None):
    """Consume the existing load_bound result; optional intro record from the
    existing build_procedural_player intro/media verification, never a new clock.
    This only projects metadata, and does not independently certify that cut.
    """
    timeline=bound['timeline']; events=bound['events'];shots=timeline['shots']
    fps,frames=timeline['fps'],timeline['frames']
    lead=0
    if verified_intro is not None:
        lead=verified_intro.get('leadFrames')
        need(integer(lead,1) and verified_intro.get('totalFrames')==frames+lead and
             duration_ok(verified_intro.get('seconds'),frames+lead,fps) and
             digest(verified_intro.get('sha256')) and digest(verified_intro.get('sourceSha256')),
             'procedural intro timing/binding mismatch')
    # The source validator has already checked exact shot fields against events.
    # The interval after a shot is a seek/navigation interval, not a state hold.
    steps=[]
    for i,row in enumerate(shots):
        a=lead+row['frame'];b=lead+(shots[i+1]['frame'] if i+1<len(shots) else frames)
        step=row['step']
        if steps and steps[-1]['step']==step:
            steps[-1]['endFrame']=b
            steps[-1]['sampleFrames'].append(a)
        else:steps.append(dict(step=step,startFrame=a,endFrame=b,sampleFrames=[a]))
    sampled_all=len(steps)==len(events)
    # A complete bound log is not necessarily an all-event sampled film.
    return dict(fps=fps,encodedFrameCount=frames+lead,introFrameCount=lead,outroFrameCount=0,
                sourceStart=0,sourceEnd=len(events)-1,totalSteps=len(events),complete=sampled_all,
                sourceCoverageComplete=True,allSourceStepsSampled=sampled_all,
                coverageKind='sampled-events',sourceSchema='procedural-bound-v1',sourceIndexBase=0,
                mediaVerified=bool(bound.get('media_verified')),sourceSha256=bound['course']['evidence']['events']['sha256'],
                timelineSha256=bound['course']['evidence']['timeline']['sha256'],steps=steps)


def project_procedural(course_file, media_path=None):
    return project_procedural_bound(load_bound(course_file,media_path=media_path))


def project_joined_intro(projection, proof, geometry_sha):
    """Offset a verified original geometry movie using existing decoded-identity join proof.

    Do not claim a renderer was run; caller supplies actual independently bound
    original geometry movie SHA. The prior join proof says decoded frames match.
    """
    fps=projection['fps'];base=projection['encodedFrameCount'];lead=proof.get('leadFrames')
    need(proof.get('schema')=='bams-procedural-intro-v1' and proof.get('status')=='passed' and
         projection['introFrameCount']==0 and integer(lead,1) and proof.get('fps')==fps and
         proof.get('geometryFrames')==base and proof.get('totalFrames')==base+lead and
         proof.get('decodedFramesIdentical')==base+lead and proof.get('decodedGeometryFramesIdentical')==base and
         proof.get('geometrySha256')==geometry_sha and digest(geometry_sha) and
         digest(proof.get('introSha256')) and digest(proof.get('videoSha256')) and
         duration_ok(proof.get('seconds'),base+lead,fps),'joined intro proof mismatch')
    steps=[]
    for row in projection['steps']:
        r=dict(row,startFrame=row['startFrame']+lead,endFrame=row['endFrame']+lead)
        if 'sampleFrames' in r:r['sampleFrames']=[n+lead for n in row['sampleFrames']]
        steps.append(r)
    return dict(projection,introFrameCount=lead,encodedFrameCount=base+lead,steps=steps)


def query_step(projection, step):
    """Return the exact source step's span; never substitute a nearby event."""
    need(integer(step,projection['sourceIndexBase']),'invalid source step')
    if step<projection['sourceStart'] or step>projection['sourceEnd']:
        return None
    rows=projection['steps']
    i=bisect_right([r['step'] for r in rows],step)-1
    return rows[i].copy() if i>=0 and rows[i]['step']==step else None


def query_frame(projection, frame):
    """Return frame role and navigation source anchor, not inferred execution."""
    need(integer(frame) and frame<projection['encodedFrameCount'],'frame outside encoded film')
    if frame<projection['introFrameCount']:return {'kind':'intro','step':None}
    if frame>=projection['encodedFrameCount']-projection['outroFrameCount']:return {'kind':'outro','step':None}
    rows=projection['steps']
    i=bisect_right([r['startFrame'] for r in rows],frame)-1
    if i<0 or frame>=rows[i]['endFrame']:return {'kind':'unobserved','step':None}
    row=rows[i]
    if projection['coverageKind']=='sampled-events':
        return dict(kind='sampled-anchor',step=row['step'],sampledFrame=frame in row['sampleFrames'])
    return dict(kind='source',step=row['step'])


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=('blender','arachne','procedural'))
    p.add_argument('source',type=Path)
    p.add_argument('--proof',type=Path,help='formal Blender or canonical Arachne manifest')
    p.add_argument('--frame',type=int);p.add_argument('--step',type=int)
    args=p.parse_args()
    if args.kind=='procedural':
        need(args.proof is None,'procedural evidence is already bound in the course')
        timing=project_procedural(args.source)
    else:
        need(args.proof is not None,'manifest/proof required')
        adapter=project_blender if args.kind=='blender' else project_arachne
        timing=adapter(args.source.read_bytes(),json.loads(args.proof.read_bytes()))
    if args.frame is not None:print(json.dumps(query_frame(timing,args.frame),ensure_ascii=False))
    elif args.step is not None:print(json.dumps(query_step(timing,args.step),ensure_ascii=False))
    else:print(json.dumps(dict(timing,sampledSteps=len(timing['steps']),steps=None),ensure_ascii=False))

if __name__=='__main__':
    # Direct CLI from repo: import engine namespace without modifying the source.
    main()
