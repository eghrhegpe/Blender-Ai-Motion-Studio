#!/usr/bin/env python3
"""Verify only a derived native camera preview. Cannot register full Releases."""
from pathlib import Path
import argparse, json, math, hashlib, subprocess, struct, shutil
from arachne_v8_bundle import source,video_probe,require,sha
from arachne_director_plan import verify_teaching_plan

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
    for path in [video,render/'frame-manifest.json',input_dir/'camera-plan.json',input_dir/'proof.json']:
        shutil.copyfile(path,out/path.name)
    (out/'samples').mkdir()
    for i in sorted(set(keep)):shutil.copyfile(render/'frames'/f'{i+1:06d}.png',out/'samples'/f'{i+1:06d}.png')
    report={'schema':'arachne-directed-preview-proof-v1','status':'passed','publicReleaseEligible':False,'source':digests,'sourceSteps':end,'nativeCaptures':n,'encodedFrames':enc,'captureFPS':plan['fps'],'fps':24,'durationSeconds':n/plan['fps'],'actualCameraReadbacks':n,'verifiedAnchorFrames':anchors,'uniqueAnchoredSteps':len(anchored_steps),'representativeSteps':sorted(representative_steps),'missingRepresentativeSteps':sorted(representative_steps-anchored_steps),'maxThumbnailMeanRGB8Error':worst,'threshold':6,'runtimeSourceCommit':prov['runtimeSourceCommit'],'renderSeconds':m['renderSeconds'],'encodeSeconds':m['encodeSeconds'],'video':m['video']}
    (out/'preview-proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out).as_posix()}\n' for p in sorted(out.rglob('*')) if p.is_file() and p.name!='SHA256SUMS'))
    print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('input','render','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();verify(a.input,a.render,a.out)

