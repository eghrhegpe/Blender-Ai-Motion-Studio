#!/usr/bin/env python3
"""Opt-in BAMS DSL shared floating-HUD proof clip (edge BEVEL only).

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
    p.add_argument('--frame',action='append',required=True,help='Source frame or inclusive range e.g. 1081..1169')
    p.add_argument('--v8-visuals',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--allow-unsealed-export',action='store_true')
    p.add_argument('--still-only',action='store_true',help='No MP4; allow noncontiguous original frame selection')
    p.add_argument('--node',default='node')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args();frames=frame_range(a.frame)
    require(a.still_only or frames==list(range(frames[0],frames[-1]+1)),'MP4 requires contiguous original frames; use --still-only for sparse samples')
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
    # can apply director views; the currently supported BEVEL step must match
    # these compiled bytes before the Node adapter will annotate a route.
    cmd="""import sys,json
from pathlib import Path
course,engine,compiled,timing=sys.argv[1:]
sys.argv=[sys.argv[0],course]
sys.path.insert(0,engine)
import scene,timeline
Path(compiled).write_text(json.dumps(scene.S,ensure_ascii=False,indent=2,allow_nan=False)+'\\n',encoding='utf-8')
Path(timing).write_text(json.dumps({'starts':timeline.starts12,'counts':timeline.counts,'fps':timeline.FPS}),encoding='utf-8')
"""
    timing=out/'compiler-timeline.json'
    env=os.environ.copy()
    env.pop('MOTION_STUDIO_RUN_TRACK',None) # fresh deterministic fit, never stale cwd cache
    subprocess.run([sys.executable,'-c',cmd,str(course),str(engine),str(files['compiledBytes']),str(timing)],cwd=out,env=env,check=True)
    compiled=json.loads(files['compiledBytes'].read_text())
    ti=json.loads(timing.read_text())
    selected_steps={i for f in frames for i,(start,count) in enumerate(zip(ti['starts'],ti['counts'])) if start<=f<start+count}
    require(len(selected_steps)==1 and all(any(start<=f<start+count for start,count in zip(ti['starts'],ti['counts'])) for f in frames),
            'shared DSL proof currently supports frames belonging to one operation, not intro/outro or mixed steps')
    idx=selected_steps.pop();require(compiled[idx]['op']=='BEVEL' and compiled[idx].get('in_edit') is True and len(compiled[idx]['args'])==2,
            'only verified edge-BEVEL equivalent route is currently supported')
    expected={'software':'Blender','stepIndex':idx+1,**before,'compiledSha256':sha(files['compiledBytes'])}
    args=[sys.executable,str(ROOT/'tools/capture_blender_raw.py'),str(course),'--step',str(idx+1),'--out',str(out/'raw')]
    for n in frames:args.extend(['--frame',str(n)])
    subprocess.run(args,cwd=out,env=env,check=True) # exactly one GPU capture process
    for k,f in files.items():require(sha(f)==expected[keymap[k]],'source changed during capture: '+k)
    raw=out/'raw';raw_manifest=json.loads((raw/'manifest.json').read_text())
    require([r['frame'] for r in raw_manifest['frames']]==frames,'capture omitted or reordered actual frames')
    host_rows=[]
    for row in raw_manifest['frames']:
        n=row['frame'];stem=f'frame-{n:06d}'
        require(row['raw']==stem+'.raw.png' and row['evidence']==stem+'.json','unexpected captured artifact path')
        raw_png,raw_json,raw_comp=(raw/(stem+ext) for ext in ('.raw.png','.json','.compiled-step.json'))
        facts=json.loads(raw_json.read_text())
        require(sha(raw_png)==row['rawSha256'] and sha(raw_json)==row['evidenceSha256'],'capture manifest does not match raw disk bytes')
        require(facts['timing']['frame']==n and facts['step']['index']==idx+1 and facts['timing']['fps']==ti['fps'],
                'capture step/time differs from independent compiler timeline')
        require(json.loads(raw_comp.read_text())==compiled[idx],'captured operation differs from independent compiler')
        require(all(facts['source'][k]==v for k,v in before.items()),'actual input source binding mismatch')
        host_rows.append({'frame':n,'expected':{'factsSha256':sha(raw_json),'rawSha256':sha(raw_png),'compiledStepSha256':sha(raw_comp)}})
    host=out/'trusted-host-manifest.json'
    write(host,{'files':{k:str(v.resolve()) for k,v in files.items()},'expected':expected,'frames':host_rows})
    shared=out/'shared'
    subprocess.run([a.node,str(ROOT/'scripts/blender_dsl_floating_hud.mjs'),str(host),str(raw),str(v8),str(shared)],cwd=out,env=env,check=True) # exactly one Node batch
    manifest=json.loads((shared/'manifest.json').read_text())
    require(manifest['sourceFrames']==frames and manifest['sourceFrameCount']==len(frames) and manifest['sourceFps']==ti['fps'] and manifest['noInterpolation'] is True,'composition changed source timeline')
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
    write(out/'result.json',{'schema':'bams-opt-in-shared-proof-v1','scope':scope,'source':expected,'sourceFrames':frames,'fps':ti['fps'],'visualGitBlob':PIN,
          'rawManifestSha256':sha(raw/'manifest.json'),'sharedManifestSha256':sha(shared/'manifest.json'),'videoSha256':sha(video) if video else None,
          'verifiedGui':False,'presentation':'derived BAMS recipe with actual GPU source, not GUI historical keys'})
    print('Shared proof:'+str(out)+' | frames '+str(len(frames)))
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,FileNotFoundError,subprocess.CalledProcessError) as e:
        print('Shared proof failed: '+str(e),file=sys.stderr);sys.exit(1)
