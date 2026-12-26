#!/usr/bin/env python3
"""Opt-in BAMS DSL shared floating-HUD proof of supported operations (no synthetic intro/outro).

Take a sealed, previously exported course rather than rebuilding/redesigning it.
The existing GPU capture and existing pinned V8 batch composer each run once;
legacy studio.py build is intentionally unchanged. Unsealed direct exports are
permitted only for explicit local experiments, not evidence of GUI execution.
"""
from pathlib import Path
import argparse, hashlib, json, re, shutil, subprocess, sys, os
ROOT=Path(__file__).resolve().parents[1]
PIN='590ad52aaef95db5e66cc5150ce9d190803174a6'

def require(cond,message):
    if not cond:raise ValueError(message)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def frame_range(items):
    selected=[]
    for item in items:
        require(re.fullmatch(r'\d+(?:\.\.\d+)?',item) is not None,f'invalid frame range: {item}')
        parts=list(map(int,item.split('..')));a,b=parts[0],parts[-1]
        require(b>=a,'frame range reversed')
        selected.extend(range(a,b+1))
    require(bool(selected) and len(selected)==len(set(selected)) and selected==sorted(selected),'frames must be strictly increasing, nonduplicate')
    return selected

def verified_course(arg,out,allow_unsealed):
    path=Path(arg).expanduser()
    if path.is_file():
        course=path.resolve();geometry=course.parent/'output'/course.stem
        seal=geometry/'built.sha256'
        if seal.is_file():
            require(seal.read_text().strip()==sha(course),'published geometry input differs from course source')
            scope='sealed-published-course-input'
        else:
            require(allow_unsealed,'unsealed explicit export: use --allow-unsealed-export for local proof only')
            scope='explicit-local-export-unsealed'
    else:
        require(re.fullmatch(r'[A-Za-z0-9_-]+',arg) is not None,'course path missing or invalid course id')
        source=ROOT/'courses'/arg/(arg+'.json')
        geometry=ROOT/'build'/arg/'output'/arg
        seal=geometry/'built.sha256'
        require(source.is_file() and seal.is_file() and seal.read_text().strip()==sha(source),'course id needs a current sealed legacy build; run studio.py build first')
        # Capture in a separate work tree; do not modify the source build.
        d=out/'input';d.mkdir();course=d/source.name;shutil.copy2(source,course)
        (d/'output').mkdir();(d/'output'/arg).symlink_to(geometry,target_is_directory=True)
        scope='sealed-published-course-input'
    require(all((geometry/f).is_file() for f in ('mesh.json','topology.json','wire.json')),'existing export geometry missing')
    return course,geometry,scope

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('course')
    p.add_argument('--frame',action='append',default=[],help='Source frame or inclusive range e.g. 1081..1169')
    p.add_argument('--all-operations',action='store_true',help='All original operation frames, no intro/outro synthesis')
    p.add_argument('--verified-detail',action='store_true',help='Independently verify selected visible details or source-backed suppression')
    p.add_argument('--camera-track',type=Path,help='Existing geometry-check run directory, for formal opt-in only')
    p.add_argument('--raw-dir',type=Path,help='Reuse trusted raw capture after exact source, timeline and file verification')
    p.add_argument('--v8-visuals',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--allow-unsealed-export',action='store_true')
    p.add_argument('--still-only',action='store_true',help='No MP4; allow noncontiguous original frame selection')
    p.add_argument('--node',default='node')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args();require(not(a.frame and a.all_operations),'choose --frame or --all-operations')
    frames=frame_range(a.frame) if a.frame else None
    v8=a.v8_visuals.resolve()
    require(v8.is_file() and blob(v8)==PIN,'V8 lesson-visuals source differs from exact pinned Git blob')
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    course,geo,scope=verified_course(a.course,out,a.allow_unsealed_export)
    engine=ROOT/'engine'
    files={'courseBytes':course,'compiledBytes':out/'compiled_steps.json','meshBytes':geo/'mesh.json',
           'topologyBytes':geo/'topology.json','rendererBytes':engine/'film.py','sceneBytes':engine/'scene.py','lessonIrBytes':engine/'lesson_ir.py'}
    keymap={'courseBytes':'courseSha256','compiledBytes':'compiledSha256','meshBytes':'meshSha256','topologyBytes':'topologySha256',
            'rendererBytes':'rendererSha256','sceneBytes':'sceneSha256','lessonIrBytes':'lessonIrSha256'}
    before={keymap[k]:sha(f) for k,f in files.items() if k!='compiledBytes'}
    # Real compiler invocation independently from the GPU capture. The renderer
    # can apply director views; the actual operation semantics must match
    # these compiled bytes before the Node adapter will annotate a route.
    cmd="""import sys,json
from pathlib import Path
course,engine,compiled,timing=sys.argv[1:]
sys.argv=[sys.argv[0],course]
sys.path.insert(0,engine)
import scene,timeline,lesson_ir
Path(compiled).write_text(json.dumps(scene.S,ensure_ascii=False,indent=2,allow_nan=False)+'\\n',encoding='utf-8')
samples=[]
for frame in range(timeline.starts12[0],round(timeline.last*timeline.FPS)):
    m=lesson_ir.sample(frame)
    samples.append({'frame':frame,'stepIndex':m.step+1,'snapshotIndex':lesson_ir.snapshot(m.step,m.phase),'phase':m.phase,'local':m.local,'fps':timeline.FPS,'cueIndex':m.cue.row if m.cue else None,'cueText':m.cue.text if m.cue else None,'sceneTime':m.scene_time})
Path(timing).write_text(json.dumps({'starts':timeline.starts12,'counts':timeline.counts,'fps':timeline.FPS,'totalFrames':round(timeline.total*timeline.FPS),'samples':samples}),encoding='utf-8')
"""
    timing=out/'compiler-timeline.json'
    env=os.environ.copy()
    env.pop('MOTION_STUDIO_RUN_TRACK',None) # fresh deterministic fit, never stale cwd cache
    subprocess.run([sys.executable,'-c',cmd,str(course),str(engine),str(files['compiledBytes']),str(timing)],cwd=out,env=env,check=True)
    compiled=json.loads(files['compiledBytes'].read_text())
    ti=json.loads(timing.read_text())
    sample_map={s['frame']:s for s in ti['samples']}
    if a.all_operations:frames=list(sample_map)
    elif frames is None and a.raw_dir:frames=[r['frame'] for r in json.loads((a.raw_dir/'manifest.json').read_text())['frames']]
    require(frames and len(set(frames))==len(frames) and frames==sorted(frames) and all(n in sample_map for n in frames),'select actual operation frames only, not intro/outro')
    require(a.still_only or frames==list(range(frames[0],frames[-1]+1)),'MP4 requires contiguous original frames; use --still-only for sparse samples')
    selected_steps={sample_map[n]['stepIndex'] for n in frames}
    # Use exactly the same declared capability as the trusted Node verifier.
    # Unknown legal compiler operations are NOT caught verifier failures.
    capability_code="""import fs from 'node:fs';import {pathToFileURL} from 'node:url';
const m=await import(pathToFileURL(process.argv[1]));const steps=JSON.parse(fs.readFileSync(process.argv[2]));
console.log(JSON.stringify(steps.map((_,i)=>m.declaredBamsRoute(steps,i))));"""
    capabilities=json.loads(subprocess.check_output([a.node,'--input-type=module','-e',capability_code,
        str(ROOT/'scripts/bams_compiled_evidence.mjs'),str(files['compiledBytes'])],text=True))
    require(len(capabilities)==len(compiled) and all(x['level'] in ('equivalent-derived','recorded-programmatic') for x in capabilities),'invalid compiled route capabilities')
    recorded_frames=[n for n in frames if capabilities[sample_map[n]['stepIndex']-1]['level']=='recorded-programmatic']
    expected={'software':'Blender',**before,'compiledSha256':sha(files['compiledBytes'])}
    # Both the actual renderer and independent first-surface verifier must
    # read the exact same checked camera track, not recompute their own fit.
    capture_env=env.copy();capture_cwd=out
    track=None
    if a.camera_track:
        capture_cwd=a.camera_track.resolve()
        track=capture_cwd/'.camera-track.npy'
        require(capture_cwd==course.parent and track.is_file(),'formal raw capture requires the same geometry-check run camera track')
        capture_env['MOTION_STUDIO_RUN_TRACK']='read'
    if a.verified_detail:
        expected.update(detailVisibilityMode='selected-edge-v1',
            detailModuleSha256=sha(engine/'detail_visibility.py'),directorSha256=sha(engine/'director.py'),
            detailVerifierSha256=sha(ROOT/'tools/verify_blender_detail_visibility.py'))
        if track:
            expected['cameraTrackSha256']=sha(track)
    raw=a.raw_dir.resolve() if a.raw_dir else out/'raw'
    if not a.raw_dir:
        args=[sys.executable,str(ROOT/'tools/capture_blender_raw.py'),str(course),'--step',str(min(selected_steps)),'--out',str(raw)]
        if a.verified_detail:args.append('--verified-detail')
        for n in frames:args.extend(['--frame',str(n)])
        subprocess.run(args,cwd=capture_cwd,env=capture_env,check=True) # exactly one GPU capture process
    for k,f in files.items():require(sha(f)==expected[keymap[k]],'source changed during capture: '+k)
    raw_manifest=json.loads((raw/'manifest.json').read_text())
    require(all(raw_manifest['source'][k]==v for k,v in before.items()),'reused raw manifest source mismatch')
    require([r['frame'] for r in raw_manifest['frames']]==frames,'capture omitted or reordered actual frames')
    detail_receipts={}
    if a.verified_detail:
        source_keys=('detailVisibilityMode','detailModuleSha256','directorSha256','cameraTrackSha256')
        for k in source_keys:
            require(raw_manifest['source'].get(k)==expected.get(k),'trusted raw detail source differs: '+k)
        proof_dir=out/'detail-verification'
        subprocess.run([sys.executable,str(ROOT/'tools/verify_blender_detail_visibility.py'),str(course),str(raw),'--out',str(proof_dir)],cwd=capture_cwd,env=capture_env,check=True)
        proof_manifest=json.loads((proof_dir/'manifest.json').read_text())
        for k in (*source_keys,'detailVerifierSha256'):
            require(proof_manifest['source'].get(k)==expected.get(k),'trusted detail proof source mismatch: '+k)
        magnifiers={'BEVEL','BOUNDARY','CLEAR','LOOP'}
        required_frames=[n for n in frames if compiled[sample_map[n]['stepIndex']-1]['op'] in magnifiers]
        require([row['frame'] for row in proof_manifest['receipts']]==required_frames,'missing, duplicate or reordered detail receipts')
        for row in proof_manifest['receipts']:
            path=proof_dir/row['file']
            require(path.parent==proof_dir and path.name==f"frame-{row['frame']:06d}.detail-proof.json" and sha(path)==row['sha256'],'trusted proof digest/path mismatch')
            detail_receipts[row['frame']]={'detailProofText':path.read_bytes().decode('utf-8'),'detailProofSha256':sha(path)}
        if track:require(sha(track)==expected['cameraTrackSha256'],'checked camera track changed during detail verification')
    programmatic_receipts={}
    if recorded_frames:
        # Re-evaluate real film geometry/camera/overlay independently of raw
        # capture, using the same source and checked camera track. There is no
        # rasterization here and no claim of an independent geometry algorithm.
        programmatic_input=out/'programmatic-frame-input.json'
        programmatic_output=out/'programmatic-frames.json'
        write(programmatic_input,recorded_frames)
        code="""
import sys,json,hashlib
from pathlib import Path
import numpy as np
course,engine,input_path,output_path=sys.argv[1:]
sys.argv=[sys.argv[0],course]
sys.path.insert(0,engine)
import cut, director, film, overlay, lesson_ir
from pointer import viewtime
rows=[]
for n in json.loads(Path(input_path).read_text()):
    m=lesson_ir.sample(n)
    i,q,geometry,_,names=film.data(m.scene_time)
    if i!=m.step:raise ValueError('programmatic frame differs from lesson IR')
    vt=viewtime(m.step,m.local,m.phase)
    right,up,eye,zoom,_,origin,_=film.layout(vt,geometry)
    model_rect=None
    if geometry:
        world=np.vstack(geometry)[:,:3]
        xy=np.array(origin)+zoom*(world@np.array([right,-up]).T)
        lo,hi=xy.min(0),xy.max(0)
        model_rect=[float(lo[0]),float(lo[1]),float(hi[0]-lo[0]),float(hi[1]-lo[1])]
    info=overlay.editstate(i,q)
    selection=None
    if info is not None:
        mode,pts,edges,faces,sel=info
        selection={'mode':mode,'vertexCount':len(pts),'edgeCount':len(edges),'faceCount':len(faces),
                   'selectedVertices':list(map(int,sel[0])),'selectedEdges':list(map(int,sel[1])),'selectedFaces':list(map(int,sel[2]))}
    rows.append({'frame':n,'stepIndex':i+1,'phase':float(q),'snapshotIndex':lesson_ir.snapshot(i,q),'objectNames':list(names),
                 'camera':{'right':right.tolist(),'up':up.tolist(),'eye':eye.tolist(),'origin':list(map(float,origin)),'zoom':float(zoom)},
                 'modelRect':model_rect,'selection':selection})
receipts=[]
for row in rows:
    text=json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    receipts.append({'frame':row['frame'],'sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),'proofText':text})
Path(output_path).write_text(json.dumps(receipts,ensure_ascii=False,allow_nan=False),encoding='utf8')
"""
        subprocess.run([sys.executable,'-c',code,str(course),str(engine),str(programmatic_input),str(programmatic_output)],cwd=capture_cwd,env=capture_env,check=True)
        programmatic_data=json.loads(programmatic_output.read_text())
        require([row['frame'] for row in programmatic_data]==recorded_frames,'programmatic frame evaluation omitted or reordered source frames')
        for row in programmatic_data:
            text=row['proofText']
            require(hashlib.sha256(text.encode('utf-8')).hexdigest()==row['sha256'] and json.loads(text)['frame']==row['frame'],'programmatic frame receipt bytes differ')
            programmatic_receipts[row['frame']]={'programmaticFrameText':text,'programmaticFrameSha256':row['sha256']}
        if track:require(sha(track)==expected.get('cameraTrackSha256',sha(track)),'checked camera track changed during programmatic evaluation')
        for k,f in files.items():require(sha(f)==expected[keymap[k]],'source changed during programmatic evaluation: '+k)
    host_rows=[]
    for row in raw_manifest['frames']:
        n=row['frame'];stem=f'frame-{n:06d}'
        require(row['raw']==stem+'.raw.png' and row['evidence']==stem+'.json','unexpected captured artifact path')
        raw_png,raw_json,raw_comp=(raw/(stem+ext) for ext in ('.raw.png','.json','.compiled-step.json'))
        facts=json.loads(raw_json.read_text());sample=sample_map[n];idx=sample['stepIndex']-1
        require(sha(raw_png)==row['rawSha256'] and sha(raw_json)==row['evidenceSha256'],'capture manifest does not match raw disk bytes')
        require(facts['timing']['frame']==n and facts['step']['index']==idx+1 and facts['timing']['fps']==ti['fps'],
                'capture step/time differs from independent compiler timeline')
        def semantic(s):return {k:v for k,v in s.items() if k not in ('view','view_dur','view_auto')}
        require(semantic(json.loads(raw_comp.read_text()))==semantic(compiled[idx]),'captured operation differs from independent compiler')
        require(facts['snapshotIndex']==sample['snapshotIndex'] and abs(facts['actualPhase']-sample['phase'])<1e-8 and facts['timing']['cueIndex']==sample['cueIndex'] and facts['timing']['cueText']==sample['cueText'],'capture frame differs from independent lesson_ir')
        require(all(facts['source'][k]==v for k,v in before.items()),'actual input source binding mismatch')
        host_rows.append({'frame':n,'expected':{'stepIndex':idx+1,'timing':sample,'factsSha256':sha(raw_json),'rawSha256':sha(raw_png),'compiledStepSha256':sha(raw_comp),**detail_receipts.get(n,{}),**programmatic_receipts.get(n,{})}})
    host=out/'trusted-host-manifest.json'
    write(host,{'files':{k:str(v.resolve()) for k,v in files.items()},'expected':expected,'frames':host_rows})
    shared=out/'shared'
    subprocess.run([a.node,str(ROOT/'scripts/blender_dsl_floating_hud.mjs'),str(host),str(raw),str(v8),str(shared)],cwd=out,env=env,check=True) # exactly one Node batch
    manifest=json.loads((shared/'manifest.json').read_text())
    require(manifest['sourceFrames']==frames and manifest['sourceFrameCount']==len(frames) and manifest['sourceFps']==ti['fps'] and manifest['noInterpolation'] is True,'composition changed source timeline')
    require(all(row['hud']['level']==capabilities[row['sourceStep']-1]['level'] for row in manifest['frames']),'composed evidence level differs from declared route')
    video=None
    if not a.still_only:
        video=out/'shared.mp4'
        subprocess.run([a.ffmpeg,'-v','error','-n','-framerate',str(ti['fps']),'-start_number',str(frames[0]),'-i',str(shared/'frame-%06d.png'),'-frames:v',str(len(frames)),'-c:v','libx264','-pix_fmt','yuv420p','-an',str(video)],check=True)
        probe=json.loads(subprocess.check_output([a.ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=nb_read_frames,r_frame_rate,duration,width,height','-of','json',str(video)]))
        stream=probe['streams'][0]
        require(int(stream['nb_read_frames'])==len(frames),'encoded frame count differs from original timeline')
        fps_num,fps_den=map(int,stream['r_frame_rate'].split('/'))
        require(fps_num/fps_den==ti['fps'],'encoded FPS differs from original timeline')
        write(out/'video-probe.json',probe)
    if a.verified_detail and track:require(sha(track)==expected['cameraTrackSha256'],'checked camera track changed during composition')
    write(out/'result.json',{'schema':'bams-opt-in-shared-proof-v1','scope':scope,'source':expected,'sourceFrames':frames,'sourceSteps':sorted(selected_steps),'fps':ti['fps'],'visualGitBlob':PIN,
          'rawManifestSha256':sha(raw/'manifest.json'),'sharedManifestSha256':sha(shared/'manifest.json'),'videoSha256':sha(video) if video else None,
          'evidenceLevels':manifest['evidenceLevels'],
          **({'programmaticFrameReceiptsSha256':sha(programmatic_output)} if recorded_frames else {}),
          **({'detailVerificationManifestSha256':sha(out/'detail-verification'/'manifest.json')} if a.verified_detail else {}),
          'verifiedGui':False,'presentation':'derived BAMS recipe with actual GPU source, not GUI historical keys'})
    print('Shared proof:'+str(out)+' | frames '+str(len(frames)))
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,FileNotFoundError,subprocess.CalledProcessError) as e:
        print('Shared proof failed: '+str(e),file=sys.stderr);sys.exit(1)
