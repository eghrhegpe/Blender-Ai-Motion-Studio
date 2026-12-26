"""Opt-in shared presentation from one frozen studio build, no separate publisher."""
import argparse,hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
from PIL import Image
from assemble_blender_shared import assemble
from render_feed import encode_profile

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def need(ok,msg):
    if not ok:raise ValueError(msg)

def detail_evidence(operation,camera_sha):
    """Bind the exact independent receipts to the composed frames and checked track.

    Embed their original UTF-8 bytes in the formal proof as text: the release
    already carries this proof, so it need not invent a second asset/index.
    """
    operation=Path(operation)
    result=read(operation/'result.json')
    source=result['source']
    need(source.get('detailVisibilityMode')=='selected-edge-v1'
         and source.get('cameraTrackSha256')==camera_sha,
         'formal detail mode or checked camera track differs')
    shared=(operation/'shared'/'manifest.json').read_bytes()
    need(hashlib.sha256(shared).hexdigest()==result['sharedManifestSha256'],'formal detail shared manifest differs')
    frames=json.loads(shared)['frames']
    need([row['sourceFrame'] for row in frames]==result['sourceFrames'],
         'formal detail composition source frames differ')
    by_frame={row['sourceFrame']:row for row in frames}
    need(len(by_frame)==len(frames),'duplicate formal detail source frame')
    compiled_bytes=(operation/'compiled_steps.json').read_bytes()
    need(hashlib.sha256(compiled_bytes).hexdigest()==source['compiledSha256'],'formal detail compiler source differs')
    compiled=json.loads(compiled_bytes)
    magnifiers={'BEVEL','BOUNDARY','CLEAR','LOOP'}
    required=[row['sourceFrame'] for row in frames
              if compiled[row['sourceStep']-1]['op'] in magnifiers]
    need([row['sourceFrame'] for row in frames if row['geometry'].get('detailVisibility') is not None]==required,
         'formal detail evidence coverage differs from actual operations')
    proof_dir=operation/'detail-verification'
    manifest=proof_dir/'manifest.json'
    manifest_raw=manifest.read_bytes();manifest_text=manifest_raw.decode('utf-8');manifest_sha=hashlib.sha256(manifest_raw).hexdigest()
    need(manifest_sha==result.get('detailVerificationManifestSha256'),'formal detail verification manifest differs')
    independent=json.loads(manifest_text)
    source_keys=('courseSha256','meshSha256','topologySha256','rendererSha256','sceneSha256',
                 'lessonIrSha256','detailVisibilityMode','detailModuleSha256','directorSha256',
                 'detailVerifierSha256','cameraTrackSha256')
    need(independent['schema']=='bams-selected-detail-host-manifest-v1'
         and all(independent['source'].get(k)==source[k] for k in source_keys),'formal detail verifier source differs')
    entries=independent['receipts']
    need([entry['frame'] for entry in entries]==required,'formal detail receipts incomplete, duplicate or reordered')
    receipts=[];counts={'visible':0,'suppressed':0}
    for entry in entries:
        n=entry['frame'];row=by_frame[n];detail=row['geometry']['detailVisibility']
        path=proof_dir/entry['file']
        need(path.parent==proof_dir and path.name==f'frame-{n:06d}.detail-proof.json',
             'formal detail receipt path differs')
        raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest();text=raw.decode('utf-8');p=json.loads(text)
        need(digest==entry['sha256']==detail['proofSha256'],'formal detail receipt digest differs')
        need(p['schema']=='bams-selected-detail-source-proof-v1' and p['frame']==n
             and p['stepIndex']==row['sourceStep'] and p['snapshotIndex']==row['snapshotIndex']
             and p['op']==compiled[row['sourceStep']-1]['op']
             and p['rawSha256']==row['rawSha256'] and p['factsSha256']==row['factsSha256']
             and all(p['source'].get(k)==source[k] for k in source_keys),'formal detail receipt references different frame or source')
        r=p['outcome'];status=r['status']
        need(status in counts and all(r.get(k)==detail[k] for k in ('status','reason','candidateCount','testedEdges'))
             and (row['geometry']['realDetailRect'] is not None)==(status=='visible'),
             'formal detail actual composition differs from receipt')
        counts[status]+=1
        receipts.append({'frame':n,'sha256':digest,'status':status,'proofText':text})
    return {'mode':'selected-edge-v1','cameraTrackSha256':camera_sha,
            'manifestSha256':manifest_sha,'manifestText':manifest_text,
            'counts':counts,'receipts':receipts}

def operation_evidence(operation):
    """Persist evidence levels in the existing formal proof, not another index."""
    operation=Path(operation)
    result=read(operation/'result.json')
    manifest=operation/'shared'/'manifest.json'
    need(sha(manifest)==result['sharedManifestSha256'],'formal operation manifest differs')
    data=read(manifest);frames=data['frames']
    need([f['sourceFrame'] for f in frames]==result['sourceFrames'],'formal operation frame coverage differs')
    steps={};counts={'steps':{},'frames':{}};recorded={}
    for f in frames:
        step=f['sourceStep'];hud=f['hud'];level=hud['level']
        need(level in ('equivalent-derived','recorded-programmatic') and hud['hasHistoricalKeys'] is False,
             'formal operation level or historical input claim differs')
        if step in steps:need(steps[step]==level,'mixed evidence levels within one operation')
        steps[step]=level
        counts['frames'][level]=counts['frames'].get(level,0)+1
        if level=='recorded-programmatic':
            need(hud['compiledSequence']==[] and not any(p['kind']=='keys' for p in hud['popups'])
                 and isinstance(hud.get('recorded'),dict) and isinstance(hud.get('programmaticFrameSha256'),str),
                 'recorded programmatic frame claims keys or lacks record')
            if step in recorded:need(recorded[step]==hud['recorded'],'recorded parameters differ within one operation')
            recorded[step]=hud['recorded']
        else:
            need('recorded' not in hud,'equivalent frame carries a conflicting recorded claim')
    for level in steps.values():counts['steps'][level]=counts['steps'].get(level,0)+1
    levels={'counts':counts,'steps':[{'step':step,'level':level} for step,level in steps.items()]}
    need(levels==data['evidenceLevels']==result['evidenceLevels'],'formal operation evidence level summary differs')
    receipt_sha=result.get('programmaticFrameReceiptsSha256')
    receipt_text=None
    if recorded:
        receipt_path=operation/'programmatic-frames.json'
        receipt_raw=receipt_path.read_bytes()
        need(hashlib.sha256(receipt_raw).hexdigest()==receipt_sha,'formal programmatic frame receipt list differs')
        receipt_text=receipt_raw.decode('utf-8')
        receipts=json.loads(receipt_text)
        required=[f for f in frames if f['hud']['level']=='recorded-programmatic']
        need([r['frame'] for r in receipts]==[f['sourceFrame'] for f in required],'formal programmatic frame checks incomplete')
        for r,f in zip(receipts,required):
            text=r['proofText']
            need(isinstance(text,str) and hashlib.sha256(text.encode('utf-8')).hexdigest()==r['sha256']==f['hud']['programmaticFrameSha256'],
                 'formal programmatic receipt bytes differ from displayed frame')
            p=json.loads(text)
            need(p['frame']==f['sourceFrame'] and p['stepIndex']==f['sourceStep'] and p['snapshotIndex']==f['snapshotIndex'],
                 'formal programmatic receipt references different frame or step')
    else:need(receipt_sha is None,'unexpected formal programmatic frame receipts')
    return {**levels,'sharedManifestSha256':result['sharedManifestSha256'],
            'recorded':[{'step':step,**row} for step,row in recorded.items()],
            **({'programmaticFrameReceiptsSha256':receipt_sha,'programmaticFrameReceiptsText':receipt_text} if receipt_sha else {}),
            'scope':'recorded-programmatic proves source frame consistency, not an equivalent human route'}

def render(course,visuals,source_commit):
    work=course.parent
    fresh=work/'output'/course.stem
    tools=work/'tools'
    stage=work/'shared-render';stage.mkdir()
    camera=work/'.camera-track.npy';need(camera.is_file(),'missing checked camera track')
    source={str(Path('courses')/course.stem/course.name):sha(course)}
    artifact_paths=[fresh/n for n in ('model.blend','mesh.json','topology.json','wire.json','stacks.json','replay.json')]
    artifacts={p.name:sha(p) for p in artifact_paths}
    proof=stage/'export-proof.json'
    write(proof,{'sourceCommit':source_commit,'source':source,'artifacts':artifacts,'frozenReplaySha256':sha(work/'replay.py'),'cameraTrackSha256':sha(camera)})
    env=os.environ.copy();env['MOTION_STUDIO_RUN_TRACK']='read'
    env['PYTHONPATH']=str(work/'engine')+(os.pathsep+env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    def run(*cmd):subprocess.run(list(map(str,cmd)),cwd=work,env=env,check=True)
    operation=stage/'operations'
    run(sys.executable,tools/'compose_blender_shared.py',course,'--all-operations','--still-only','--verified-detail','--camera-track',work,'--allow-unsealed-export','--v8-visuals',visuals,'--out',operation)
    detail=detail_evidence(operation,read(proof)['cameraTrackSha256'])
    operation_levels=operation_evidence(operation)
    timeline=read(operation/'compiler-timeline.json')
    samples=timeline['samples'];need(samples and [x['frame'] for x in samples]==list(range(samples[0]['frame'],samples[-1]['frame']+1)),'incomplete source timeline')
    expected={'fps':timeline['fps'],'introEnd':samples[0]['frame'],'outroStart':samples[-1]['frame']+1,'totalFrames':timeline['totalFrames']}
    book=stage/'bookends'
    # Exact verified operation grades decide the hint, not course title or
    # filename. Existing all-equivalent shared films retain existing hero.
    if operation_levels["counts"]["steps"].get("recorded-programmatic"):
        env["MOTION_STUDIO_SHARED_INTRO_HINT"]="按键等效推导 · 程序化步骤另标注"
    else:
        env.pop("MOTION_STUDIO_SHARED_INTRO_HINT",None)
    run(sys.executable,tools/'capture_bookends.py',course,'--output',book,'--expected',json.dumps(expected),'--source-commit',source_commit,'--export-proof',proof)
    preset,crf=encode_profile()
    composed=stage/'assembled'
    video=assemble(book/'manifest.json',operation,composed,formal=True,preset=preset,crf=crf)
    # Existing render.py's one-frame segment mode emits the canonical full cue
    # track without recomputing the entire film. It contains no external music.
    cue=stage/'cue.wav';unused=stage/'cue-source-frame.mp4'
    cue_env={**env,'MOTION_STUDIO_FRAME_RANGE':'0:1','MOTION_STUDIO_CUE':str(cue),'MOTION_STUDIO_SEGMENT_OUT':str(unused)}
    subprocess.run([sys.executable,str(work/'engine'/'render.py'),course.name],cwd=work,env=cue_env,check=True)
    need(cue.is_file(),'missing existing course cue track')
    lesson=fresh/'lesson.mp4'
    subprocess.run(['ffmpeg','-v','error','-n','-i',str(video),'-i',str(cue),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','160k','-movflags','+faststart',str(lesson)],check=True)
    # Preserve the exact verified silent video from assembly. No second render.
    shutil.copy2(video,work/'silent.mp4')
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams','-of','json',str(lesson)]))
    vs=[s for s in probe['streams'] if s['codec_type']=='video'];audio=[s for s in probe['streams'] if s['codec_type']=='audio']
    need(len(vs)==len(audio)==1 and [vs[0]['width'],vs[0]['height']]==[1440,810] and int(vs[0]['nb_read_frames'])==expected['totalFrames'] and vs[0]['r_frame_rate']==f"{expected['fps']}/1",'formal film timeline differs')
    need(abs(float(audio[0]['duration'])-expected['totalFrames']/expected['fps'])<=1/expected['fps'],'canonical cue duration differs')
    # Bind the decoded first frame of the actual film, not a recomposed cover.
    exact=stage/'cover-source.png'
    subprocess.run(['ffmpeg','-v','error','-n','-i',str(lesson),'-frames:v','1',str(exact)],check=True)
    with Image.open(exact) as im:
        im.convert('RGB').save(stage/'cover.jpg',quality=97)
    full=read(composed/'full-proof.json')
    full.update({'schema':'bams.formal.shared.v1','sourceCommit':source_commit,'timeline':expected,'export':read(proof),'verifiedGui':False,'v8Sha256':sha(visuals),
      'lessonSha256':sha(lesson),'silentSha256':sha(work/'silent.mp4'),'cueSha256':sha(cue),'probe':probe,'detailVerification':detail,'operationEvidence':operation_levels,
      'cover':{'frame':0,'sourcePngSha256':sha(exact),'jpegSha256':sha(stage/'cover.jpg'),'format':'JPEG quality 97 derivative of actual decoded first frame'}})
    need(sha(course)==source[next(iter(source))] and sha(camera)==read(proof)['cameraTrackSha256'] and all(sha(fresh/k)==v for k,v in artifacts.items()),'frozen geometry/camera changed during shared render')
    write(stage/'shared-render-proof.json',full)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('course',type=Path);p.add_argument('--v8-visuals',type=Path,required=True);p.add_argument('--source-commit',required=True)
    a=p.parse_args();render(a.course.resolve(),a.v8_visuals.resolve(),a.source_commit)
if __name__=='__main__':main()
