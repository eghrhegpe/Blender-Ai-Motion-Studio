#!/usr/bin/env python3
"""Opt-in local experiment; source ARCD only, not a public release producer."""
import argparse,hashlib,json,os,subprocess,zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def runtime_binding(runtime,kind):
    metadata=runtime/'build-info.json';build=json.loads(metadata.read_bytes())
    if build['version']!='0.4.0' or build['sourceDirty'] is not False:
        raise ValueError('clean official native 0.4.0 required')
    console=runtime/'workspace/workbench/console'
    files=[runtime/'runtime/node/bin/node']
    files += [console/'hard-surface.mjs',console/'mesh-glb.mjs'] if kind=='replay' else [console/'render-browser.mjs',console/'public/viewport3d.mjs']
    return {'sourceCommit':build['sourceCommit'],'buildInfoSha256':sha(metadata),
            'files':{str(f.relative_to(runtime)):sha(f) for f in files}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','runtime','v8-file','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--title',default='海风·双槽卡包');p.add_argument('--camera-profile',choices=['cardcase','fitted-oblique','source-camera','archive-camera-report'],default='cardcase');p.add_argument('--intro',action='store_true',help='optional separate verified 3-second opening and exact frame cover');p.add_argument('--reference-archive',type=Path,help='explicit completed ARCD to accelerate only an exact stored prefix');p.add_argument('--source-course',type=Path);p.add_argument('--source-film',type=Path);p.add_argument('--replay-runtime',type=Path,help='exact historical official resources for archive replay only');p.add_argument('--archive-camera-report',type=Path,help='original native camera report bound to this exact archive and all prefixes');a=p.parse_args()
    archive,runtime,v8,out=(x.resolve() for x in (a.archive,a.runtime,a.v8_file,a.out))
    reference=a.reference_archive.resolve() if a.reference_archive else None
    replay_runtime=a.replay_runtime.resolve() if a.replay_runtime else runtime
    camera_report=a.archive_camera_report.resolve() if a.archive_camera_report else None
    if (a.camera_profile=='archive-camera-report') != bool(camera_report):raise ValueError('archive-camera-report profile requires exactly one explicit camera report')
    if camera_report and a.source_course:raise ValueError('original archive camera report and procedural source course are distinct')
    if bool(a.source_course)!=bool(a.source_film) or (a.source_course and reference):raise ValueError('source timing and reference pacing are distinct')
    if a.camera_profile=='source-camera' and not a.source_course:raise ValueError('source-camera needs a checked source course')
    source_args=['--source-course',str(a.source_course.resolve()),'--source-film',str(a.source_film.resolve())] if a.source_course else []
    if out.exists() or any(out==p or out.is_relative_to(p) or p.is_relative_to(out) for p in (archive,runtime,replay_runtime,v8,*([camera_report] if camera_report else []),*([reference] if reference else []),*([a.source_course.resolve().parent,a.source_film.resolve()] if a.source_course else []))):
        raise ValueError('output must be fresh and separate from inputs')
    before=sha(archive);replay_binding=runtime_binding(replay_runtime,'replay');render_binding=runtime_binding(runtime,'render')
    camera_before=sha(camera_report) if camera_report else None
    reference_before=hashlib.sha256(reference.read_bytes()).hexdigest() if reference else None
    node=runtime/'runtime/node/bin/node';replay_node=replay_runtime/'runtime/node/bin/node';out.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError('invalid ARCD')
        (out/'final.glb').write_bytes(z.read('registration/model.glb'))
    with (out/'replay.json').open('xb') as f:subprocess.run([replay_node,HERE/'replay.mjs',replay_runtime,out/'final.glb',out/'states'],stdout=f,check=True)
    camera_args=([a.source_course.resolve()] if a.camera_profile=='source-camera' else [camera_report,archive] if camera_report else [])
    subprocess.run([node,HERE/'capture.mjs',runtime,out,a.camera_profile,*camera_args],check=True)
    subprocess.run(['python',HERE/'archive_prefix_plan.py',archive,out,a.title,out/'plan.json',*(['--reference-archive',reference] if reference else []),*source_args],check=True)
    subprocess.run(['node',ROOT/'scripts/arachne_transaction_visual.mjs','--plan',out/'plan.json','--v8-file',v8,'--archive',archive,'--replay-report',out/'replay.json','--native-report',out/'native/capture.json','--out',out/'film',*(['--reference-archive',reference] if reference else []),*source_args],check=True)
    if a.intro:
        capture,lead,combined=out/'hero-native',out/'hero-intro',out/'intro-combined'
        subprocess.run([node,ROOT/'scripts/arachne_native_intro_capture.mjs','--runtime',runtime,'--glb',out/'final.glb','--archive',archive,'--native-report',out/'native/capture.json','--archive-prefix-plan',out/'plan.json','--replay-report',out/'replay.json','--out',capture],check=True)
        subprocess.run(['python',ROOT/'scripts/arachne_native_intro_compose.py','--capture',capture,'--v8',v8,'--archive-plan',out/'plan.json','--out',lead],check=True)
        proof=json.loads((out/'film/presentation-report.json').read_bytes())
        subprocess.run(['python',ROOT/'scripts/attach_procedural_intro.py','--intro',lead/'intro.mp4','--geometry',out/'film/lesson-geometry.mp4','--out',combined,'--fps','24','--lead-frames','72','--geometry-frames',str(proof['frames']),'--geometry-sha256',proof['videoSha256']],check=True)
        merged=json.loads((combined/'intro-binding.json').read_bytes());movie=combined/'lesson-intro.mp4';cover=combined/'cover.webp'
        # Local preview provenance only, no registry/tag or independent source.
        args=['python',ROOT/'tools/make_course_cover.py','--film',movie,'--course',a.source_course.stem if a.source_course else 'archive-preview','--release','local-preview','--source-video-sha256',merged['videoSha256'],'--frame','0','--out',cover]
        subprocess.run(args,check=True);subprocess.run(args+['--check'],check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=before:raise ValueError('source archive changed')
    if reference and sha(reference)!=reference_before:raise ValueError('reference archive changed')
    if camera_report and sha(camera_report)!=camera_before:raise ValueError('camera report changed')
    if runtime_binding(replay_runtime,'replay')!=replay_binding or runtime_binding(runtime,'render')!=render_binding:
        raise ValueError('runtime changed during production')
    capture_receipt=json.loads((out/'native/capture.json').read_bytes())
    if capture_receipt['runtime']['sourceCommit']!=render_binding['sourceCommit']:raise ValueError('render runtime receipt mismatch')
    binding={'schema':'bams-archive-preview-runtime-binding-v1','status':'passed','sourceArchiveSha256':before,
             'sourceGLBSha256':sha(out/'final.glb'),'replayRuntime':replay_binding,'renderRuntime':render_binding,
             'replayReportSha256':sha(out/'replay.json'),'nativeReportSha256':sha(out/'native/capture.json'),
             'planSha256':sha(out/'plan.json'),'presentationReportSha256':sha(out/'film/presentation-report.json'),
             'sourceCameraReportSha256':camera_before}
    if a.intro:binding['introBindingSha256']=sha(out/'intro-combined/intro-binding.json')
    (out/'runtime-binding.json').write_text(json.dumps(binding,indent=2)+'\n',encoding='utf-8')
    print('source ARCD unchanged',before)
if __name__=='__main__':main()
