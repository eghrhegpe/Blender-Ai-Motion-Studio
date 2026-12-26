#!/usr/bin/env python3
"""Capture opt-in true DSL viewport inputs from one existing verified build.
Uses the same director, lesson IR, GPU, scene and camera as the legacy film.
Multiple frames share one Python/ModernGL process. Never executes fake input.
"""
from pathlib import Path
import argparse, sys, json, hashlib, os
P=argparse.ArgumentParser()
P.add_argument('course',type=Path)
P.add_argument('--out',required=True,type=Path)
P.add_argument('--step',type=int,default=14)
P.add_argument('--frame',action='append',type=int,default=[])
P.add_argument('--verified-detail',action='store_true',help='Select and prove real visible detail; default raw/legacy unchanged')
P.add_argument('--legacy',action='store_true',help='Also capture old whole frame for same-frame equivalence control')
A=P.parse_args()
course=A.course.resolve()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
track=Path.cwd()/'.camera-track.npy' if A.verified_detail and os.environ.get('MOTION_STUDIO_RUN_TRACK')=='read' else None
track_sha=sha(track) if track else None
sys.argv=[__file__,str(course)]
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'engine'))
import cut, director # cut applies director once, before importing film
import film, scene, timeline, lesson_ir
from pointer import viewtime
if A.step<1 or A.step>len(scene.S):raise ValueError('step outside course')
frames=A.frame or [timeline.starts12[A.step-1]+timeline.counts[A.step-1]-1]
out=A.out.resolve();out.mkdir(parents=True,exist_ok=False)
source={'courseSha256':sha(course),'meshSha256':sha(scene.out/'mesh.json'),
        'topologySha256':sha(scene.out/'topology.json'),'wireSha256':sha(scene.out/'wire.json'),
        'rendererSha256':sha(Path(film.__file__)),'sceneSha256':sha(Path(scene.__file__)),
        'lessonIrSha256':sha(Path(lesson_ir.__file__)),'timelineSha256':sha(Path(timeline.__file__)),
        'directorSha256':sha(Path(director.__file__))}
if A.verified_detail:
 import detail_visibility
 source.update(detailVisibilityMode="selected-edge-v1",detailModuleSha256=sha(Path(detail_visibility.__file__)))
 if track:source["cameraTrackSha256"]=track_sha
result=[]
for n in frames:
 m=lesson_ir.sample(n)
 if m is None:raise ValueError('intro/outro requires separate existing hero path')
 st=scene.S[m.step]
 vt=viewtime(m.step,m.local,m.phase)
 im,facts=film.frame(m.scene_time,vt,raw=True,verified_detail=A.verified_detail)
 if facts['actualStepIndex']!=m.step+1:raise RuntimeError('sample and rendered step differ')
 stem='frame-%06d'%n
 raw=out/(stem+'.raw.png');im.save(raw)
 if track and sha(track)!=track_sha:raise ValueError('checked camera track changed during raw capture')
 facts['source']={**source,'rawSha256':sha(raw),'rawPixelSha256':hashlib.sha256(im.tobytes()).hexdigest()}
 facts['rawFile']=raw.name
 facts['step']={'index':m.step+1,'total':len(scene.S),'chapter':st['chapter']+1,
                'chapterTitle':scene.R[st['chapter']]['title'],'title':st['title'],'op':st['op'],'args':st['args'],
                'keys':st['keys'].split(' → '),'hints':st['hints'],'guiStatus':'candidate-not-executed'}
 compiled=out/(stem+'.compiled-step.json')
 compiled.write_text(json.dumps(st,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
 facts['source']['compiledStepFile']=compiled.name
 facts['source']['compiledStepSha256']=sha(compiled)
 facts['timing']={'frame':n,'local':m.local,'fps':timeline.FPS,'phase':m.phase,'sceneTime':m.scene_time,'viewTime':vt,
                  'totalFrames':round(timeline.total*timeline.FPS),'cueIndex':m.cue.row if m.cue else None,
                  'cueText':m.cue.text if m.cue else None,'confirmed':bool(m.cue and m.cue.text=='Enter'),
                  'stepStartFrame':timeline.starts12[m.step],'stepFrameCount':timeline.counts[m.step]}
 facts['course']={'title':scene.L['title'],'software':scene.L.get('brand','Blender'),
                  'chapters':[{'phase':r+1,'start':timeline.starts12[next(i for i,s in enumerate(scene.S) if s['chapter']==r)],'label':v['title']}for r,v in enumerate(scene.R)]}
 if A.legacy:
  import cut
  old=cut.shot(n/timeline.FPS)
  old_path=out/(stem+'.legacy.png');old.save(old_path)
  vp=cut.viewport(m.scene_time,vt);vp_path=out/(stem+'.legacy-viewport.png');vp.save(vp_path)
  facts['legacyViewportFile']=vp_path.name;facts['legacyViewportSha256']=sha(vp_path)
  facts['legacyFile']=old_path.name;facts['legacySha256']=sha(old_path)
 js=out/(stem+'.json');js.write_text(json.dumps(facts,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
 result.append({'frame':n,'raw':raw.name,'evidence':js.name,'rawSha256':sha(raw),'evidenceSha256':sha(js)})
 (out/'manifest.json').write_text(json.dumps({'schema':'bams.raw-viewport.manifest.v1','source':source,'frames':result},indent=2)+'\n')
 print(stem,im.size,st['op'],facts['detail'] is not None,sha(raw),flush=True)
