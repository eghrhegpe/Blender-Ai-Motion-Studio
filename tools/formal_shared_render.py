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
    run(sys.executable,tools/'compose_blender_shared.py',course,'--all-operations','--still-only','--camera-track',work,'--allow-unsealed-export','--v8-visuals',visuals,'--out',operation)
    timeline=read(operation/'compiler-timeline.json')
    samples=timeline['samples'];need(samples and [x['frame'] for x in samples]==list(range(samples[0]['frame'],samples[-1]['frame']+1)),'incomplete source timeline')
    expected={'fps':timeline['fps'],'introEnd':samples[0]['frame'],'outroStart':samples[-1]['frame']+1,'totalFrames':timeline['totalFrames']}
    book=stage/'bookends'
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
      'lessonSha256':sha(lesson),'silentSha256':sha(work/'silent.mp4'),'cueSha256':sha(cue),'probe':probe,
      'cover':{'frame':0,'sourcePngSha256':sha(exact),'jpegSha256':sha(stage/'cover.jpg'),'format':'JPEG quality 97 derivative of actual decoded first frame'}})
    need(sha(course)==source[next(iter(source))] and sha(camera)==read(proof)['cameraTrackSha256'] and all(sha(fresh/k)==v for k,v in artifacts.items()),'frozen geometry/camera changed during shared render')
    write(stage/'shared-render-proof.json',full)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('course',type=Path);p.add_argument('--v8-visuals',type=Path,required=True);p.add_argument('--source-commit',required=True)
    a=p.parse_args();render(a.course.resolve(),a.v8_visuals.resolve(),a.source_commit)
if __name__=='__main__':main()
