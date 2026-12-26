#!/usr/bin/env python3
"""Opt-in local experiment; source ARCD only, not a public release producer."""
import argparse,hashlib,json,os,subprocess,zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','runtime','v8-file','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--title',default='海风·双槽卡包');p.add_argument('--camera-profile',choices=['cardcase','fitted-oblique'],default='cardcase');p.add_argument('--intro',action='store_true',help='optional separate verified 3-second opening and exact frame cover');p.add_argument('--reference-archive',type=Path,help='explicit completed ARCD to accelerate only an exact stored prefix');a=p.parse_args()
    archive,runtime,v8,out=(x.resolve() for x in (a.archive,a.runtime,a.v8_file,a.out))
    reference=a.reference_archive.resolve() if a.reference_archive else None
    if out.exists() or any(out==p or out.is_relative_to(p) or p.is_relative_to(out) for p in (archive,runtime,v8,*([reference] if reference else []))):
        raise ValueError('output must be fresh and separate from inputs')
    before=hashlib.sha256(archive.read_bytes()).hexdigest();build=json.loads((runtime/'build-info.json').read_bytes());
    if build['version']!='0.4.0' or build['sourceDirty'] is not False:raise ValueError('clean official native 0.4.0 required')
    reference_before=hashlib.sha256(reference.read_bytes()).hexdigest() if reference else None
    node=runtime/'runtime/node/bin/node';out.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError('invalid ARCD')
        (out/'final.glb').write_bytes(z.read('registration/model.glb'))
    with (out/'replay.json').open('xb') as f:subprocess.run([node,HERE/'replay.mjs',runtime,out/'final.glb',out/'states'],stdout=f,check=True)
    subprocess.run([node,HERE/'capture.mjs',runtime,out,a.camera_profile],check=True)
    subprocess.run(['python',HERE/'archive_prefix_plan.py',archive,out,a.title,out/'plan.json',*(['--reference-archive',reference] if reference else [])],check=True)
    subprocess.run(['node',ROOT/'scripts/arachne_transaction_visual.mjs','--plan',out/'plan.json','--v8-file',v8,'--archive',archive,'--replay-report',out/'replay.json','--native-report',out/'native/capture.json','--out',out/'film',*(['--reference-archive',reference] if reference else [])],check=True)
    if a.intro:
        capture,lead,combined=out/'hero-native',out/'hero-intro',out/'intro-combined'
        subprocess.run([node,ROOT/'scripts/arachne_native_intro_capture.mjs','--runtime',runtime,'--glb',out/'final.glb','--archive',archive,'--native-report',out/'native/capture.json','--archive-prefix-plan',out/'plan.json','--replay-report',out/'replay.json','--out',capture],check=True)
        subprocess.run(['python',ROOT/'scripts/arachne_native_intro_compose.py','--capture',capture,'--v8',v8,'--archive-plan',out/'plan.json','--out',lead],check=True)
        proof=json.loads((out/'film/presentation-report.json').read_bytes())
        subprocess.run(['python',ROOT/'scripts/attach_procedural_intro.py','--intro',lead/'intro.mp4','--geometry',out/'film/lesson-geometry.mp4','--out',combined,'--fps','24','--lead-frames','72','--geometry-frames',str(proof['frames']),'--geometry-sha256',proof['videoSha256']],check=True)
        merged=json.loads((combined/'intro-binding.json').read_bytes());movie=combined/'lesson-intro.mp4';cover=combined/'cover.webp'
        # Local preview provenance only, no registry/tag or independent source.
        args=['python',ROOT/'tools/make_course_cover.py','--film',movie,'--course','archive-preview','--release','local-preview','--source-video-sha256',merged['videoSha256'],'--frame','0','--out',cover]
        subprocess.run(args,check=True);subprocess.run(args+['--check'],check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=before:raise ValueError('source archive changed')
    if reference and hashlib.sha256(reference.read_bytes()).hexdigest()!=reference_before:raise ValueError('reference archive changed')
    print('source ARCD unchanged',before)
if __name__=='__main__':main()
