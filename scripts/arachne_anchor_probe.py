"""Independently verify probe scope, camera readback, source prefix, and pixels.
Not a film, not a complete chapter, and never a release artifact.
"""
import argparse,json,math,re
from pathlib import Path
from PIL import Image
from arachne_v8_bundle import source,sha,require
from arachne_director_plan import verify_teaching_plan
from arachne_glb_bounds import verified_document
from arachne_director_verify import _camera_check,_prefix_triangles,_planned_range

def verify(input_dir,render,selector):
    data,proof,total,digests=source(input_dir)
    planfile=input_dir/'camera-plan.json'
    plan=json.loads(planfile.read_text(encoding='utf-8'))
    glb=(input_dir/'model.glb').read_bytes()
    doc,_=verified_document(glb,proof)
    verify_teaching_plan(data,plan,glb=glb,proof=proof)
    start,end,_=_planned_range(plan,data,digests)
    require(re.fullmatch(r'[1-9][0-9]*(,[1-9][0-9]*)*',selector),'invalid probe selector')
    requested=list(map(int,selector.split(',')))
    require(1<=len(requested)<=32 and requested==sorted(set(requested)),'invalid probe scope')
    paths=render/'frame-manifest.json'
    m=json.loads(paths.read_text(encoding='utf-8'))
    require(m['schema']=='arachne-native-anchor-probe-v1' and m['status']=='passed' and
            m['publicReleaseEligible'] is False and m['complete'] is False and m['encodedFrameCount']==0 and
            not (render/'lesson.mp4').exists(),'probe cannot be a movie or public artifact')
    require(m['source']==digests and m['cameraPlanSHA256']==sha(planfile)
            and m['range']=={'start':start,'end':end} and m['totalSteps']==total,'probe source changed')
    require(m['provenance']['runtimeVersion']=='0.4.0' and m['provenance']['projectOpen']['opened'] is True,'runtime open proof')
    w,h=m['width'],m['height'];require(w*9==h*16,'aspect mismatch')
    counts=_prefix_triangles(doc,data['steps'],end)
    require(len(m['frames'])==m['frameCount']==m['renderedSteps']==m['renderedDistinctStates']==len(requested),'probe coverage mismatch')
    results=[]
    for step,f in zip(requested,m['frames'],strict=True):
        candidates=[r for r in plan['frames'] if r['sourceStep']==step and r['representative'] and r['mode']!='visibility-close']
        require(candidates,'probe nonrepresentative step')
        row=candidates[len(candidates)//2];i=row['frame'];s=data['steps'][step-1];name=f'{i+1:06d}.png'
        require(f['step']==f['visible']==step and f['outputFrame']==i and f['node']==s['node']
                and f['name']==s['name'] and f['mainTriangles']==counts[step] and f['hasHistoricalKeys'] is False,'probe native source mismatch')
        _camera_check(f['actualCamera'],row['camera'])
        require(f['file']=='frames/'+name and f['probeNativeFile']=='frames/probe-native-'+name,'probe filename mismatch')
        raw=render/f['probeNativeFile'];composite=render/f['file']
        require(sha(raw)==f['nativeCaptureSha256'] and sha(composite)==f['sha256'],'probe pixel hashes mismatch')
        with Image.open(raw) as im,Image.open(composite) as cm:
            require(im.size==cm.size==(w,h) and im.mode=='RGBA','probe native dimensions')
            a=f['screenAnchor'];old=f['legacyAnchor'];method=f['anchorMethod']
            if old is not None:
                require(method=='legacy-first-hit' and isinstance(a,list) and len(a)==2 and isinstance(old,list) and len(old)==2 and all(abs(x-y)<1e-5 for x,y in zip(old,[a[0]*w,a[1]*h])),'existing anchor was changed')
            elif a is not None:
                require(method=='projected-grid-native-first-hit-v1' and isinstance(a,list) and len(a)==2 and all(math.isfinite(v) for v in a),'fallback method missing')
                x,y=a[0]*w,a[1]*h
                require(0<=x<w and h*80/720<=y<=h*666/720 and
                        abs(x-math.floor(x)-.5)<1e-5 and abs(y-math.floor(y)-.5)<1e-5,'invalid fallback pixel center')
                require(im.getpixel((math.floor(x),math.floor(y)))[3]>0,'fallback anchor not present in native raster')
            else:require(method is None,'false anchor method')
        results.append(dict(step=step,frame=i,legacy=old is not None,new=a is not None,method=method))
    require(m['probeFrames']==[r['frame'] for r in results],'probe plan frame identity changed')
    return dict(schema='arachne-native-anchor-probe-report-v1',publicReleaseEligible=False,steps=requested,
                recovered=sum(not r['legacy'] and r['new'] for r in results),
                unchanged=sum(r['legacy'] and r['new'] for r in results),
                stillMissing=sum(not r['new'] for r in results),results=results)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--render',type=Path,required=True);p.add_argument('--steps',required=True)
    a=p.parse_args();r=verify(a.input,a.render,a.steps);(a.render/'anchor-probe-report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
