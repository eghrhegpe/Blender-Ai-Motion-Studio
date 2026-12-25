#!/usr/bin/env python3
"""Verify only a derived native camera preview. Cannot register full Releases."""
from pathlib import Path
import argparse, json, math, hashlib, subprocess, struct, shutil
from arachne_v8_bundle import source,video_probe,require,sha
from arachne_director_plan import verify_teaching_plan

def _values(x,n):
    require(isinstance(x,list) and len(x)==n and all(isinstance(v,(int,float)) and math.isfinite(v) for v in x),'invalid detail numeric vector')
    return x

def _same(a,b,tol=1e-6):
    return len(a)==len(b) and all(abs(x-y)<=tol for x,y in zip(a,b))

def _camera_check(actual,planned):
    require(actual['projection']==planned['projection'],'detail projection mismatch')
    for key in ('eye','target','up'):
        require(_same(_values(actual[key],3),_values(planned[key],3)),'detail camera readback mismatch: '+key)
    require(abs(actual['fov']-planned['fov'])<=1e-6,'detail fov mismatch')
    if actual['projection']=='orthographic':
        require(abs(actual['orthoHeight']-planned['orthoHeight'])<=1e-6,'detail orthographic height mismatch')

def _project_box(bounds,camera,w,h):
    import itertools
    sub=lambda a,b:[x-y for x,y in zip(a,b)]
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    cross=lambda a,b:[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def norm(a):
        d=math.hypot(*a);require(d>1e-8,'degenerate detail direction');return [x/d for x in a]
    forward=norm(sub(camera['target'],camera['eye']))
    right=norm(cross(forward,camera['up']));up=cross(right,forward)
    require(camera['projection']=='perspective','detail proof supports perspective only')
    t=math.tan(math.radians(camera['fov']/2));require(t>0,'invalid detail fov')
    pts=[]
    for p in itertools.product(*zip(*bounds)):
        v=sub(p,camera['eye']);z=dot(v,forward);require(z>0,'detail box behind camera')
        pts.append(((1+dot(v,right)/(z*t*w/h))*w/2,(1-dot(v,up)/(z*t))*h/2))
    return [min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]

def _check_rect(rect,w,h):
    l,t,r,b=_values(rect,4)
    require(0<=l<r<=w and 0<=t<b<=h,'detail rectangle clipped')
    return rect

def _pixel_in(point,rect,margin=2):
    return rect[0]-margin<=point[0]<=rect[2]+margin and rect[1]-margin<=point[1]<=rect[3]+margin

def _raw_image(path,w,h,filters=None,pix_fmt='rgba'):
    cmd=['ffmpeg','-v','error','-threads','1','-i',str(path)]
    if filters:cmd+=['-vf',filters]
    raw=subprocess.check_output(cmd+['-frames:v','1','-f','rawvideo','-pix_fmt',pix_fmt,'-'])
    require(len(raw)==w*h*(4 if pix_fmt=='rgba' else 3),'raw detail decode extent')
    return raw

def _raw_evidence(path,expected_hash,w,h,decode=True):
    require(path.is_file() and sha(path)==expected_hash,'raw native detail SHA mismatch')
    head=path.read_bytes()[:26]
    require(head[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',head[16:24])==(w,h) and head[25]==6,'native detail not expected RGBA PNG')
    return _raw_image(path,w,h) if decode else None

def _alpha_overlap(raw,w,rect):
    l,t,r,b=rect
    return any(any(raw[(y*w+l)*4+3:(y*w+r)*4:4]) for y in range(t,b))

def _affine(v,x,y,sx,sy):
    return [k*(sx if i%2==0 else sy)+(x if i%2==0 else y) for i,k in enumerate(v)]

def _expected_crop(rect,w,h):
    l,t,r,b=rect;cx=(l+r)/2;cy=(t+b)/2
    cw=min(w,math.ceil(max(r-l,(b-t)*w/h)*1.16/16)*16);ch=cw*9//16
    roundjs=lambda v:math.floor(v+.5)
    left=roundjs(max(0,min(w-cw,cx-cw/2)));top=roundjs(max(0,min(h-ch,cy-ch/2)))
    require(left<=l and top<=t and left+cw>=r and top+ch>=b,'detail crop clips native target')
    return [left,top,cw,ch]

def _verify_details(data,plan,m,render):
    """Verify actual second-camera/native RGBA evidence without trusting self-reported overlap."""
    selected=m.get('detailSteps',[]);captures=m.get('detailCaptures',[])
    if not selected:
        require(not captures and not any(f.get('detailPopover') or f.get('detailSuppressed') for f in m['frames']),'unrequested detail')
        return None,[],[]
    w,h=m['width'],m['height'];require((w,h)==(1280,720),'unsupported detail frame extent')
    require(isinstance(selected,list) and len(set(selected))==len(selected) and all(isinstance(st,int) for st in selected),'invalid requested detail steps')
    reps={r['sourceStep'] for r in plan['frames'] if r['representative']}
    require(set(selected)<=reps,'detail on nonrepresentative state')
    require(len(captures)==len(selected) and {c['step'] for c in captures}==set(selected),'missing/duplicate native detail capture')
    dmap={c['step']:c for c in captures};first={st:next(f for f in m['frames'] if f['step']==st) for st in selected}
    detail_paths=[];wide_paths=[];magnifications=[];details_rgb_errors=[];context_alpha_errors=[];shown=set();suppressed={};shown_indices=[]
    for st,c in dmap.items():
        s=data['steps'][st-1];p=s['params'];base=first[st]
        require(c['step']==c['visible']==st and c['triangles']==base['mainTriangles'],'native detail source prefix/geometry mismatch')
        require(c['restoredWideSha256']==base['nativeCaptureSha256'] and c['nativeSha256']!=base['nativeCaptureSha256'],'native detail capture/restoration mismatch')
        require(c['file']==f'native-detail/detail-{st:06d}.png','native detail path mismatch')
        path=render/c['file'];_raw_evidence(path,c['nativeSha256'],w,h);detail_paths.append(path)
        require(p['shape']=='cube' and not any(p['rotation']),'unverified detail geometry type')
        bounds=c['worldBounds'];require(len(bounds)==2,'invalid detail world bounds')
        for k,side in enumerate((-1,1)):
            expected=[v+side*sz/2 for v,sz in zip(p['position'],p['size'])]
            require(_same(_values(bounds[k],3),expected,2e-5),'native detail bbox disagrees with source geometry')
        _camera_check(c['actualCamera'],c['camera'])
        center=[(x+y)/2 for x,y in zip(*bounds)]
        require(_same(c['camera']['target'],center,2e-5),'native detail camera not centered on target')
        require(math.dist(c['camera']['eye'],c['camera']['target'])<math.dist(base['actualCamera']['eye'],base['actualCamera']['target'])*.8,'detail is not a genuine closer camera')
        drect=_check_rect(c['rect'],w,h)
        require(_same(drect,_project_box(bounds,c['actualCamera'],w,h),1.0),'detail projected rectangle disagrees with actual camera')
        require(_pixel_in(_values(c['anchor'],2),drect),'detail ray anchor outside target projection')
    # Decode and compare real context and detail pixels, not only manifest claims.
    # Independent FFmpeg Lanczos vs sharp uses a small tolerance for edge filtering.
    for i,f in enumerate(m['frames']):
        st=f['step'];pop=f.get('detailPopover');reason=f.get('detailSuppressed')
        if st not in dmap:
            require(not pop and not reason,'unplanned detail frame');continue
        c=dmap[st];raw_name=f'native-wide/{i+1:06d}.png'
        require(f['detailWideFile']==raw_name,'missing original context evidence')
        original=render/raw_name;_raw_evidence(original,f['nativeCaptureSha256'],w,h,decode=False)
        if not pop:
            require(reason in ('no-safe-placement','missing-wide-anchor'),'unexplained detail suppression')
            require((f['screenAnchor'] is None)==(reason=='missing-wide-anchor'),'invalid missing-anchor suppression')
            suppressed[reason]=suppressed.get(reason,0)+1;continue
        require(reason is None and pop['activeCalloutSuppressed'] is True,'overlapping/double callout')
        require(pop['wideFile']==raw_name and pop['nativeSha256']==c['nativeSha256'],'detail popover source binding')
        require(pop['modelOverlap']==0 and pop['detailRect']==c['rect'],'detail popover native rectangle mismatch')
        ctx=pop['contextTransform'];require(ctx=={'left':12,'top':140,'width':832,'height':468},'unexpected context transform')
        x,y,cw,ch=ctx['left'],ctx['top'],ctx['width'],ctx['height'];sx=cw/w;sy=ch/h
        require(pop['layoutWideFile']==f'layout-wide/{i+1:06d}.png','context layout evidence path mismatch')
        layoutpath=render/pop['layoutWideFile'];layout=_raw_evidence(layoutpath,pop['layoutWideSha256'],w,h)
        require(not _alpha_overlap(layout,w,(0,0,w,y)) and not _alpha_overlap(layout,w,(0,y,x,y+ch)) and not _alpha_overlap(layout,w,(x+cw,y,w,y+ch)) and not _alpha_overlap(layout,w,(0,y+ch,w,h)),'context geometry extends outside full-source placement')
        first_shown=st not in shown
        if first_shown:
            scaled=_raw_image(original,cw,ch,f'format=rgba,scale={cw}:{ch}:flags=lanczos')
            ctx_alpha=sum(sum(abs(a-b) for a,b in zip(scaled[j*cw*4+3:(j+1)*cw*4:4],layout[((y+j)*w+x)*4+3:((y+j)*w+x+cw)*4:4])) for j in range(ch))/(cw*ch)
            require(ctx_alpha<=5,'context resize alpha mismatch (possible source crop/masking)')
            context_alpha_errors.append(ctx_alpha)
        projected=_project_box(c['worldBounds'],f['actualCamera'],w,h)
        target=_check_rect(pop['targetRect'],w,h)
        require(_same(target,_affine(projected,x,y,sx,sy),1.0),'transformed wide target rectangle mismatch')
        anchor=_values(f['screenAnchor'],2);point=_values(pop['point'],2)
        require(_same(point,_affine([anchor[0]*w,anchor[1]*h],x,y,sx,sy),1.0) and _pixel_in(point,target),'transformed ray anchor mismatch')
        px,py,pw,ph,rw,rh=(pop[k] for k in ('x','y','width','height','rw','rh'))
        require(all(isinstance(v,int) for v in (px,py,pw,ph,rw,rh)) and rw==346 and rh==195 and pw==rw+16 and ph==rh+42,'popover layout extent mismatch')
        require(24<=px and 200<=py and px+pw<=w-24 and py+ph<=h-50 and pw*ph<=w*h*.105,'popover outside V8 safe layout')
        require(not _alpha_overlap(layout,w,(px-8,py-8,px+pw+8,py+ph+8)),'actual popover overlaps native geometry including padding')
        crop=pop['sourceCrop'];require(crop==_expected_crop(c['rect'],w,h),'popover source crop mismatch')
        l,t,sw,sh=crop
        ratio=min((c['rect'][2]-c['rect'][0])*rw/sw/(target[2]-target[0]),(c['rect'][3]-c['rect'][1])*rh/sh/(target[3]-target[1]))
        require(ratio>=1.25,'native detail insufficient projected magnification')
        magnifications.append(ratio)
        if first_shown:
            expected=_raw_image(render/c['file'],rw,rh,f'format=rgba,crop={sw}:{sh}:{l}:{t},scale={rw}:{rh}:flags=lanczos')
            actual=_raw_image(render/f['file'],rw,rh,f'format=rgba,crop={rw}:{rh}:{px+8}:{py+27}')
            # Existing V8 flattens transparent native detail onto #182a33.
            bg=(24,42,51);err=0
            for k in range(0,len(expected),4):
                a=expected[k+3]/255
                err+=sum(abs(expected[k+j]*a+bg[j]*(1-a)-actual[k+j]) for j in range(3))
            err/=rw*rh*3;require(err<=12,f'encoded detail region differs from native source crop {err:.3f}')
            details_rgb_errors.append(err)
        shown.add(st);shown_indices.append(i)
        # Keep one original and transformed raw context pair per distinct source
        # step in the exported artifact; all frames have already been verified.
        if sum(1 for j in shown_indices if m['frames'][j]['step']==st)==1:wide_paths.extend((original,layoutpath))
    require(shown==set(selected),'requested detail never visible for some states: '+str(sorted(set(selected)-shown)))
    report={'requestedSteps':selected,'nativeDetailCaptures':len(captures),'shownSteps':sorted(shown),'shownFrames':len(shown_indices),'suppressedFrames':suppressed,'minProjectedMagnification':min(magnifications),'maxContextAlphaMAE':max(context_alpha_errors),'maxInsetRGBMAE':max(details_rgb_errors),'modelOverlapVerified':0,'pixelComparisonSteps':sorted(shown),'proofScope':'independent native detail capture; full raw context transformed (not cropped); selected representative states only'}
    return report,detail_paths+wide_paths,shown_indices


def verify(input_dir,render,out):
    data,proof,total,digests=source(input_dir);plan=json.loads((input_dir/'camera-plan.json').read_text(encoding='utf-8'))
    verify_teaching_plan(data,plan)
    m=json.loads((render/'frame-manifest.json').read_text(encoding='utf-8'));rows=plan['frames'];n=len(rows)
    require(m['schema']=='arachne-directed-preview-v1' and m['status']=='passed' and m['renderer']=='arachne-native-v8' and m['complete'] is False,'not a passed directed preview')
    require(m['source']==digests and m['totalParts']==len(data['steps']) and m['totalSteps']==total,'source mismatch')
    require(m['cameraPlanSHA256']==sha(input_dir/'camera-plan.json') and m['cameraPlanStepsSHA256']==digests['stepsSha256'],'plan/source mismatch')
    prov=m['provenance'];require(prov['runtimeVersion']=='0.4.0' and prov['v8Commit']=='853a9a6f6cd2e38b01aee0f79e3d8037efdcc359','runtime pins mismatch')
    require(prov['projectOpen']['opened'] is True,'native open missing')
    end=plan['sourceStepCount'];factor=24//plan['fps'];enc=n*factor
    require(m['range']=={'start':1,'end':end} and m['renderedSteps']==m['renderedDistinctStates']==end and m['frameCount']==len(m['frames'])==n,'state coverage mismatch')
    require(m['encodedFrameCount']==enc and abs(m['durationSeconds']-n/plan['fps'])<1e-8,'timing mismatch')
    w,h=m['width'],m['height'];require(w*9==h*16,'aspect mismatch')
    anchors=0;anchored_steps=set();representative_steps={r["sourceStep"] for r in rows if r["representative"]};states=set();actual_cameras=[]
    for i,(r,f) in enumerate(zip(rows,m['frames'],strict=True)):
        st=r['sourceStep'];s=data['steps'][st-1];file=render/'frames'/f'{i+1:06d}.png'
        require(r['frame']==f['outputFrame']==i and f['file']==f'frames/{i+1:06d}.png','frame identity')
        require(f['step']==f['visible']==st and f['node']==s['node'] and f['name']==s['name'] and not f['glassApplied'] and f['hasHistoricalKeys'] is False,'native source identity mismatch')
        require(file.is_file() and sha(file)==f['sha256'],'capture digest mismatch')
        raw=file.read_bytes()[:24];require(raw[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',raw[16:24])==(w,h),'PNG dimensions')
        a=f['actualCamera'];c=r['camera'];actual_cameras.append(a)
        for k in ('eye','target','up'):
            require(len(a[k])==len(c[k])==3 and all(math.isfinite(x) and abs(x-y)<1e-6 for x,y in zip(a[k],c[k])),'actual native camera readback differs')
        require(a['projection']==c['projection'] and abs(a['fov']-c['fov'])<1e-6,'projection differs')
        if a['projection']=='orthographic':require(abs(a['orthoHeight']-c['orthoHeight'])<1e-6,'ortho height differs')
        if f['screenAnchor'] is not None:
            require(r['representative'] and all(math.isfinite(v) and 0<=v<=1 for v in f['screenAnchor']),'unverified or invalid anchor')
            anchors+=1;anchored_steps.add(st)
        states.add(st)
    require(states==set(range(1,end+1)),'missing source state')
    require(anchors>0,'no representative ray-verified anchors')
    detail_report,detail_paths,detail_indices=_verify_details(data,plan,m,render)
    if detail_report:require(anchored_steps==representative_steps,'representative anchor regression')
    require(len({tuple(x['eye']) for x in actual_cameras})>1,'static camera')
    video=render/'lesson.mp4';require(sha(video)==m['video']['sha256'] and video.stat().st_size==m['video']['bytes'],'video digest')
    video_probe(video,enc,w,h)
    # Reuse the full verifier's exact lossy-thumbnail principle, but compare
    # every encoded preview frame to its corresponding native capture.
    thumb_w,thumb_h=96,54
    actual=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(video),'-vf',f'scale={thumb_w}:{thumb_h}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'])
    ref=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-framerate',str(plan['fps']),'-start_number','1','-i',str(render/'frames/%06d.png'),'-frames:v',str(n),'-vf',f'scale={thumb_w}:{thumb_h}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
    k=thumb_w*thumb_h*3;require(len(ref)==n*k and len(actual)==enc*k,'sample count')
    worst=max(sum(abs(a-b) for a,b in zip(actual[i*k:(i+1)*k],ref[(i//factor)*k:(i//factor+1)*k]))/k for i in range(enc))
    require(worst<=6,f'encoded/capture thumbnail parity {worst:.3f}')
    out.mkdir(parents=True,exist_ok=False)
    keep=[0,n-1]+[next(i for i,r in enumerate(rows) if r['sourceStep']==st) for st in plan['sourceGroup']['layout']['repSteps']]
    if detail_report:
        # Export representative inset frames and independently checked native capture evidence.
        keep+=list(dict.fromkeys(next(i for i in detail_indices if m['frames'][i]['step']==st) for st in detail_report['shownSteps']))
        for path in detail_paths:
            dest=out/path.relative_to(render);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    for path in [video,render/'frame-manifest.json',input_dir/'camera-plan.json',input_dir/'proof.json']:
        shutil.copyfile(path,out/path.name)
    (out/'samples').mkdir()
    for i in sorted(set(keep)):shutil.copyfile(render/'frames'/f'{i+1:06d}.png',out/'samples'/f'{i+1:06d}.png')
    report={'schema':'arachne-directed-preview-proof-v1','status':'passed','publicReleaseEligible':False,'source':digests,'sourceSteps':end,'nativeCaptures':n,'encodedFrames':enc,'captureFPS':plan['fps'],'fps':24,'durationSeconds':n/plan['fps'],'actualCameraReadbacks':n,'verifiedAnchorFrames':anchors,'uniqueAnchoredSteps':len(anchored_steps),'representativeSteps':sorted(representative_steps),'missingRepresentativeSteps':sorted(representative_steps-anchored_steps),'maxThumbnailMeanRGB8Error':worst,'threshold':6,'runtimeSourceCommit':prov['runtimeSourceCommit'],'renderSeconds':m['renderSeconds'],'encodeSeconds':m['encodeSeconds'],'video':m['video']}
    if detail_report:report['nativeDetail']=detail_report
    (out/'preview-proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out).as_posix()}\n' for p in sorted(out.rglob('*')) if p.is_file() and p.name!='SHA256SUMS'))
    print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('input','render','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();verify(a.input,a.render,a.out)

