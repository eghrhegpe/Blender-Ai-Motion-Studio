#!/usr/bin/env python3
"""Join independently bound official cut.hero bookends with shared operation frames.

No geometry reconstruction, new title layout, publication, or re-timing. Input
bookends are produced by capture_bookends.py from the same actual export.
"""
import argparse, hashlib, json, subprocess, shutil, os
from pathlib import Path
from PIL import Image

sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def need(ok,msg):
    if not ok:raise ValueError(msg)
def assemble(bookend_manifest, operations, output, ffmpeg='ffmpeg',ffprobe='ffprobe'):
    bm=Path(bookend_manifest).resolve();ops=Path(operations).resolve();out=Path(output).resolve()
    b=read(bm);result=read(ops/'result.json');sm=ops/'shared'/'manifest.json';m=read(sm)
    need(b['schema']=='bams.hero.bookends.v1' and result['schema'].startswith('bams-opt-in-shared-proof'),'unknown source schema')
    need(sha(sm)==result['sharedManifestSha256'],'shared manifest was changed')
    t=b['timeline'];fps=t['fps'];start=t['introEnd'];end=t['outroStart'];total=t['totalFrames']
    need(isinstance(fps,int) and fps>0 and all(type(x) is int for x in (start,end,total)) and 0<start<end<total,'invalid original timeline')
    source=result['source'];need(b['courseSha256']==source['courseSha256'] and b['rendererSource']['film.py']==source['rendererSha256'],'bookend course or film source differs')
    # The actual export proof binds exactly the same mesh and topology bytes.
    def artifact(name):
        vals=[v for k,v in b['artifacts'].items() if Path(k).name==name]
        need(len(vals)==1,'missing/ambiguous export '+name)
        return vals[0]['sha256'] if isinstance(vals[0],dict) else vals[0]
    need(artifact('mesh.json')==source['meshSha256'] and artifact('topology.json')==source['topologySha256'],'bookend export differs from operation geometry')
    fs=m['frames'];need([x['sourceFrame'] for x in fs]==list(range(start,end)) and m['sourceFps']==fps and m['noInterpolation'] is True,'operation segment does not cover every original frame')
    rows={};canvas=b['targetSize'];need(canvas==[960,810] and b['coreRect']==[0,135,960,540],'unsupported normalized hero extent')
    for r in b['rows']:
        n=r['sourceFrame'];need(n not in rows and n in (*range(start),*range(end,total)),'duplicate or non-bookend frame')
        p=bm.parent/r['sourceFile'];q=bm.parent/r['normalizedFile'];need(p.resolve().is_relative_to(bm.parent) and q.resolve().is_relative_to(bm.parent),'bookend path escapes manifest directory')
        need(sha(p)==r['sourcePngSha256'] and sha(q)==r['normalizedPngSha256'],'bookend digest mismatch')
        with Image.open(p) as im,Image.open(q) as fit:
            core=im.convert('RGB').resize((960,540),Image.Resampling.LANCZOS).tobytes()
            need(im.size==(1440,810) and fit.size==tuple(canvas) and hashlib.sha256(core).hexdigest()==r['normalizedCoreRgbSha256'] and core==fit.convert('RGB').crop((0,135,960,675)).tobytes(),'normalized bookend altered full source rectangle')
        rows[n]=(q,dict(sourceFrame=n,kind=r['segment'],sha256=r['normalizedPngSha256'],originalHeroSha256=r['sourcePngSha256']))
    for f in fs:
        n=f['sourceFrame'];p=ops/'shared'/f'frame-{n:06d}.png';need(n not in rows and [f['width'],f['height']]==canvas and sha(p)==f['compositeSha256'],'operation frame mismatch')
        rows[n]=(p,dict(sourceFrame=n,kind='operation',step=f['sourceStep'],sha256=f['compositeSha256']))
    need(sorted(rows)==list(range(total)),'full timeline has missing/duplicate frames')
    out.mkdir(parents=True,exist_ok=False);seq=out/'frames';seq.mkdir()
    for n,(p,_) in rows.items():
        target=seq/f'frame-{n:06d}.png'
        try:os.link(p,target)
        except OSError:shutil.copy2(p,target)

    v=out/'full.mp4'; subprocess.run([ffmpeg,'-v','error','-n','-framerate',str(fps),'-i',str(seq/'frame-%06d.png'),'-frames:v',str(total),'-c:v','libx264','-pix_fmt','yuv420p','-an',str(v)],check=True)
    probe=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(v)]));s=probe['streams'][0]
    a,d=map(int,s['r_frame_rate'].split('/'));need(len(probe['streams'])==1 and int(s['nb_read_frames'])==total and a/d==fps and abs(float(s['duration'])-total/fps)<1/fps,'encoded timeline differs')
    cover=out/'first-frame.png';subprocess.run([ffmpeg,'-v','error','-n','-i',str(v),'-frames:v','1',str(cover)],check=True)
    report={'schema':'bams.full-course-composition-proof-v1','scope':'local experimental complete timeline; official hero and shared operation presentation; no published release','inputSourceCommit':b['sourceCommit'],'sourceExportProofSha256':b['exportProofSha256'],'bookendSourceManifestSha256':sha(bm),'bookendRendererSource':b['rendererSource'],'operationResultSha256':sha(ops/'result.json'),'operationManifestSha256':sha(sm),'fps':fps,'frames':total,'duration':total/fps,'videoSha256':sha(v),'firstFrame':{'frame':0,'sha256':sha(cover)},'records':[rows[n][1] for n in range(total)],'probe':probe}
    (out/'full-proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return v
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bookend_manifest');p.add_argument('operations');p.add_argument('--out',required=True);p.add_argument('--ffmpeg',default='ffmpeg');p.add_argument('--ffprobe',default='ffprobe');a=p.parse_args();print(assemble(a.bookend_manifest,a.operations,a.out,a.ffmpeg,a.ffprobe))
