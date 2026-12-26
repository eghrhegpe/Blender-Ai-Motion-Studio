"""Timing projection only. It does not certify render pixels, source geometry, or publication.

Use the already validated source/manifest/plan bytes; frame numbers are zero-based
half-open [startFrame,endFrame) in the actual output at 24 fps. Never persist a
second authoritative timing file or use a preview as a complete production film.
"""
from fractions import Fraction
import hashlib
import json

FPS = 24

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def integer(x, lo=0):
    return type(x) is int and x >= lo

def number(x):
    require(type(x) in (int,float), 'invalid numeric timing')
    try:
        return Fraction(str(x))
    except (ValueError, ZeroDivisionError):
        raise ValueError('invalid numeric timing') from None

def load_source(source_bytes):
    s = json.loads(source_bytes)
    require(s.get('schema') == 'arachne-full-derived-v1' and
            isinstance(s.get('steps'),list) and len(s['steps']) > 0,
            'unrecognized or empty source steps')
    return s, hashlib.sha256(source_bytes).hexdigest(), len(s['steps']) + int(bool(s.get('glassAnnex')))

def check_duration(seconds, frames):
    # Decimal representations of nonterminating frame durations round in JSON.
    require(abs(number(seconds) - Fraction(frames,FPS)) <= Fraction(1,10**8),
            'duration mismatch')

def projection(steps, start, end, total, encoded, complete):
    require(integer(start,1) and integer(end,1) and start <= end <= total,
            'invalid source range')
    require(integer(encoded,1) and type(complete) is bool, 'invalid output timing')
    require(not complete or (start==1 and end==total), 'partial range claims complete')
    out=[]; cursor=0
    for step, length in steps:
        require(integer(step,1) and integer(length,1), 'invalid step or frame duration')
        if out and out[-1]['step']==step:
            out[-1]['endFrame']+=length
        else:
            require(step==start+len(out), 'missing, descending or repeated noncontiguous step')
            out.append(dict(step=step,startFrame=cursor,endFrame=cursor+length))
        cursor+=length
    require(len(out)==end-start+1 and out[-1]['step']==end, 'incomplete source range')
    require(cursor==encoded and out[-1]['endFrame']==encoded, 'encoded frame coverage mismatch')
    return dict(fps=FPS,sourceStart=start,sourceEnd=end,totalSteps=total,
                encodedFrameCount=encoded,complete=complete,steps=out)

def from_fixed_manifest(source_bytes, manifest):
    """Accept only current fixed-part/merged schema. Source range and false full flags
    are rejected even when the frame count coincidentally matches."""
    spec, digest, total = load_source(source_bytes)
    require(manifest.get('source',{}).get('stepsSha256')==digest,
            'manifest source SHA mismatch')
    require(manifest.get('totalSteps')==total and manifest.get('fps')==FPS,
            'manifest total/fps mismatch')
    schema=manifest.get('schema')
    require(schema in ('arachne-fixed-part-render-v1','arachne-native-v8-merged-v1'),
            'not fixed-part manifest')
    if schema=='arachne-fixed-part-render-v1':
        r=manifest.get('range',{}); start=r.get('start'); end=r.get('end')
        require(integer(start,1) and integer(end,1) and start<=end<=total,
                'invalid fixed manifest range')
        require(manifest.get('status')=='passed' and manifest.get('renderer')=='arachne-native-v8'
                and manifest.get('secondsPerPart')==1, 'not passed one-second native render')
        require(manifest.get('complete') is (start==1 and end==total),
                'fixed manifest complete mismatch')
        require(manifest.get('frameCount')==manifest.get('renderedDistinctStates')==end-start+1,
                'fixed manifest frame/state count mismatch')
        check_duration(manifest.get('durationSeconds'), (end-start+1)*FPS)
    else:
        start=1; mode=manifest.get('mode')
        require(mode in ('full','smoke') and manifest.get('complete') is (mode=='full'),
                'merged full/smoke complete mismatch')
        end=total if mode=='full' else min(5,total)
    require(manifest.get('renderedSteps')==end-start+1, 'rendered step count mismatch')
    rows=manifest.get('frames')
    require(isinstance(rows,list) and len(rows)==end-start+1, 'wrong fixed frame count')
    records=[]
    for i,row in enumerate(rows,start):
        require(type(row.get('step')) is int and row['step']==i
                and row.get('visible')==min(i,len(spec['steps'])), 'wrong fixed frame step/visibility')
        records.append((i,FPS))
    return projection(records,start,end,total,manifest.get('encodedFrameCount'),manifest['complete'])

def from_camera_plan(source_bytes,plan):
    """Defined for V4/V5 director plans; even all-source coverage is preview only.
    Input is a plan, not proof the movie exists; no caller can set complete=True."""
    spec,digest,total=load_source(source_bytes)
    require(plan.get('stepsSha256')==digest,'camera plan source SHA mismatch')
    require(plan.get('complete',False) is False,'camera preview cannot claim complete')
    fps=plan.get('fps')
    require(integer(fps,1) and FPS%fps==0,'unsupported camera capture fps')
    span=plan.get('sourceGroup',{}).get('kind')=='verified-native-chapter-span'
    start=plan.get('sourceStart') if span else 1
    count=plan.get('sourceStepCount')
    require(integer(start,1) and integer(count,1), 'invalid camera source range')
    end=start+count-1
    require(end<=len(spec['steps']), 'camera preview outside native part range')
    if span:
        require(plan.get('prebuiltContextCount')==start-1 and
                plan['sourceGroup'].get('start')==start and plan['sourceGroup'].get('end')==end,
                'camera span context/range mismatch')
    else:
        require(plan.get('sourceStart',1)==1 and plan.get('prebuiltContextCount',0)==0
                and plan.get('sourceGroup',{}).get('end')==end,
                'camera prefix range mismatch')
    rows=plan.get('frames')
    require(isinstance(rows,list) and rows,'empty camera frames')
    records=[]
    for i,row in enumerate(rows):
        require(type(row.get('frame')) is int and row['frame']==i, 'missing or reordered camera capture index')
        records.append((row.get('sourceStep'),FPS//fps))
    encoded=len(rows)*(FPS//fps)
    check_duration(plan.get('durationSeconds'),encoded)
    return projection(records,start,end,total,encoded,False)
