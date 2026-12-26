#!/usr/bin/env python3
"""Trusted host: independently verify opt-in detail outcomes on actual scene samples.
No GPU capture or image generation; actual geometry and camera from frozen course.
Reuse semantic candidate order, but recompute first triangle via Moller-Trumbore
rather than the rendering selector's orthographic projected-depth solver.
"""
import argparse,hashlib,json,sys,os
from pathlib import Path
import numpy as np
P=argparse.ArgumentParser(description=__doc__)
P.add_argument('course',type=Path);P.add_argument('raw',type=Path);P.add_argument('--out',type=Path,required=True)
A=P.parse_args();course=A.course.resolve();raw=A.raw.resolve();out=A.out.resolve();out.mkdir(parents=True,exist_ok=False)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
track=Path.cwd()/'.camera-track.npy' if os.environ.get('MOTION_STUDIO_RUN_TRACK')=='read' else None
track_sha=sha(track) if track else None
sys.argv=[__file__,str(course)];sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import cut,film,scene,timeline,lesson_ir,director,detail_visibility,overlay
from pointer import viewtime
def need(x,msg):
    if not x:raise ValueError(msg)
source=dict(courseSha256=sha(course),meshSha256=sha(scene.out/'mesh.json'),topologySha256=sha(scene.out/'topology.json'),
            wireSha256=sha(scene.out/'wire.json'),rendererSha256=sha(film.__file__),sceneSha256=sha(scene.__file__),
            lessonIrSha256=sha(lesson_ir.__file__),timelineSha256=sha(timeline.__file__),directorSha256=sha(director.__file__),
            detailModuleSha256=sha(detail_visibility.__file__),detailVisibilityMode='selected-edge-v1')
if track:source['cameraTrackSha256']=track_sha
manifest=json.loads((raw/'manifest.json').read_text())
need(manifest['source'].get('cameraTrackSha256')==track_sha,'independent detail camera track source differs')
need(all(manifest['source'].get(k)==v for k,v in source.items()),'independent detail source mismatch')
eps=detail_visibility.EPS_M
def same(x,y):
    return np.allclose(np.asarray(x,float),np.asarray(y,float),rtol=0,atol=1e-9)
def first_surface(point,eye,tri,owners,active):
    # Direction is same orthographic view; ray origin is a guaranteed distance
    # ahead of every triangle, not a guessed perspective eye location.
    d=-eye; span=max(1.,float(np.max(np.abs(tri-point))) if len(tri) else 1.)*4
    o=point+span*eye; a=tri[:,0];e1=tri[:,1]-a;e2=tri[:,2]-a
    p=np.cross(d,e2);det=np.einsum('ij,ij->i',e1,p)
    ok=np.abs(det)>1e-14;inv=np.zeros_like(det);inv[ok]=1/det[ok]
    tv=o-a;u=np.einsum('ij,ij->i',tv,p)*inv;q=np.cross(tv,e1)
    v=np.einsum('j,ij->i',d,q)*inv;t=np.einsum('ij,ij->i',e2,q)*inv
    good=ok&(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(t>1e-9)
    if not good.any():return dict(status='miss',owners=[],depthResidualM=None)
    nearest=float(t[good].min());who=sorted(set(map(int,owners[good&(t<=nearest+eps)])));residual=span-nearest
    return dict(status='visible' if who==[active] and abs(residual)<=eps else 'wrong-first-surface',owners=who,depthResidualM=residual)
receipts=[]
for row in manifest['frames']:
    n=row['frame'];stem=f'frame-{n:06d}';facts_path=raw/(stem+'.json');png=raw/(stem+'.raw.png')
    need(row['raw']==png.name and row['evidence']==facts_path.name and sha(facts_path)==row['evidenceSha256'],'source frame bytes mismatch')
    f=json.loads(facts_path.read_text());m=lesson_ir.sample(n);op=scene.S[m.step]['op']
    need(all(f['source'].get(k)==v for k,v in source.items()),'independent detail per-frame identity mismatch')
    if op not in film.MAG_OPS:
        need('detailVisibility' not in f and f['detail'] is None,'unexpected detail on non-magnifier operation')
        continue
    need(sha(png)==row['rawSha256'],'actual detail RGB bytes mismatch')
    t=m.scene_time;vt=viewtime(m.step,m.local,m.phase);i,q,rows,_,names=film.data(t);right,up,eye,zoom,close,origin,vec=film.layout(vt,rows)
    need(i==m.step and f['actualStepIndex']==i+1 and f['snapshotIndex']==lesson_ir.snapshot(i,q) and abs(f['actualPhase']-q)<1e-8 and names==f['objectNames'],'detail state mismatch')
    cam=f['camera']
    need(all(same(cam[k],v) for k,v in [('right',right),('up',up),('eye',eye),('origin',origin),('zoom',zoom)]),'detail camera mismatch')
    curr=overlay.topo[i];prev=overlay.topo[i-1] if i>0 else None;info=overlay.editstate(i,q);checks=[]
    if curr and curr.get('target'):
        plan=detail_visibility.candidate_plan(info,curr,prev,rows,op,film.detail_target(curr,eye),
            vertex_bevel=op=='BEVEL' and scene.S[i]['args'][-1]=='VERT',phase=q)
    else:plan=dict(status='suppressed',reason='no-recorded-target',testedEdges=0,candidateCount=0)
    outcome=plan.copy()
    if plan['status']=='candidates':
        chunks=[np.asarray(r)[:,:3].reshape(-1,3,3) for r in rows];tri=np.concatenate(chunks)
        owners=np.concatenate([np.full(len(x),j,int) for j,x in enumerate(chunks)]);active=plan['activeOwner']
        for ei,ends in plan['candidates']:
            samples=[]
            for frac in detail_visibility.EDGE_FRACTIONS:
                p=ends[0]*(1-frac)+ends[1]*frac;hit=first_surface(p,eye,tri,owners,active)
                samples.append(dict(fraction=frac,world=p.tolist(),**hit))
            corner={'sourceVertexIndex':plan['sourceVertices'][ei]} if ei in plan['sourceVertices'] else {}
            checks.append(dict(edgeIndex=ei,samples=samples,**corner))
            if all(x['status']=='visible' for x in samples):
                outcome=dict(status='visible',selectionSource=plan['selectionSource'],edgeIndex=ei,candidateCount=plan['candidateCount'],targetWorld=samples[1]['world'],testedEdges=len(checks),activeOwner=active,**corner)
                break
        else:outcome=dict(status='suppressed',reason='no-verified-visible-bevel-edge' if plan['selectionSource']=='vertex-bevel-origin' else 'no-verified-visible-selected-edge',testedEdges=len(checks),candidateCount=plan['candidateCount'])
    actual=f.get('detailVisibility')
    need(isinstance(actual,dict),'missing opt-in detail status')
    for k,v in outcome.items():
        need(same(actual[k],v) if k=='targetWorld' else actual.get(k)==v,'detail decision differs from independent first-hit: '+k)
    if outcome['status']=='visible':
        need(f['detail'] is not None and same(f['detail']['targetWorld'],outcome['targetWorld']),'visible detail target mismatch')
        need(len(actual.get('samples',[]))==3,'missing renderer sample proof')
        for x,y in zip(actual['samples'],checks[-1]['samples']):
            need(x['fraction']==y['fraction'] and x['status']==y['status'] and x['owners']==y['owners'] and same(x['world'],y['world']) and abs(x['depthResidualM']-y['depthResidualM'])<=eps,'renderer and independent hit differ')
    else:
        need(f['detail'] is None and 'targetWorld' not in actual and 'samples' not in actual and 'edgeIndex' not in actual and 'sourceVertexIndex' not in actual,'suppressed detail still claims target geometry')
    # A bounded negative result is not a claim that every possible camera or
    # every possible edge was impossible. Preserve exact tested candidates.
    proof=dict(schema='bams-selected-detail-source-proof-v1',frame=n,stepIndex=i+1,op=op,snapshotIndex=f['snapshotIndex'],
               factsSha256=sha(facts_path),rawSha256=sha(png),source={**source,'detailVerifierSha256':sha(__file__)},
               activeOwner=len(rows)-1 if rows else None,outcome=outcome,checks=checks,
               geometryRowsSha256=[hashlib.sha256(np.asarray(r).tobytes()).hexdigest() for r in rows])
    path=out/(stem+'.detail-proof.json');path.write_text(json.dumps(proof,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    receipts.append(dict(frame=n,file=path.name,sha256=sha(path)))
if track:need(sha(track)==track_sha,'checked camera track changed during independent detail verification')
(out/'manifest.json').write_text(json.dumps({'schema':'bams-selected-detail-host-manifest-v1','source':{**source,'detailVerifierSha256':sha(__file__)},'receipts':receipts},indent=2)+'\n')
print('Independently verified actual detail frames:',len(receipts))
