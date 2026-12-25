#!/usr/bin/env python3
"""Independent actual-native-GLB geometric measurements of front folds.
Topology/collision evidence is supplied by the independent shell auditor.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from native_studio import unpack,rows,dump

def load(path):
 d,b=unpack(path.read_bytes());out=[]
 for n in d['nodes']:
  if 'mesh' not in n:continue
  ps=[];fs=[];lookup={};mats={}
  for p in d['meshes'][n['mesh']]['primitives']:
   pts=rows(d,b,p['attributes']['POSITION']);inds=np.array(rows(d,b,p['indices'])).reshape(-1,3);ids=[]
   for q in pts:
    k=tuple(round(a,6) for a in q)
    if k not in lookup:lookup[k]=len(ps);ps.append(q)
    ids.append(lookup[k])
   fs.extend([[ids[i] for i in row] for row in inds]);mats[d['materials'][p['material']]['name']]=len(inds)
  out.append((np.array(ps),np.array(fs),mats))
 return out
def nearest_ring(p,target):
 t=np.array(target);dist=np.linalg.norm(t[:,None,:]-p[None,:,:],axis=2);ids=dist.argmin(axis=1)
 assert len(set(ids))==len(ids);err=float(dist.min(axis=1).max());assert err<1e-6,err
 return p[ids],err

def outside_button(button,garment):
 p,f,_=button;bp,bf,_=garment
 verts=p[f];samples=np.vstack([p,verts.mean(axis=1),(verts[:,0]+verts[:,1])/2,(verts[:,1]+verts[:,2])/2,(verts[:,2]+verts[:,0])/2])
 tri=bp[bf];gaps=[]
 for q in samples:
  x=tri[:,:,0];y=tri[:,:,1];z=tri[:,:,2]
  den=(y[:,1]-y[:,2])*(x[:,0]-x[:,2])+(x[:,2]-x[:,1])*(y[:,0]-y[:,2])
  with np.errstate(divide='ignore',invalid='ignore'):
   a=((y[:,1]-y[:,2])*(q[0]-x[:,2])+(x[:,2]-x[:,1])*(q[1]-y[:,2]))/den
   b=((y[:,2]-y[:,0])*(q[0]-x[:,2])+(x[:,0]-x[:,2])*(q[1]-y[:,2]))/den
  c=1-a-b;hit=(a>=-1e-6)&(b>=-1e-6)&(c>=-1e-6)&(abs(den)>1e-12)
  depths=a[hit]*z[hit,0]+b[hit]*z[hit,1]+c[hit]*z[hit,2];assert len(depths)
  gaps.append(float(min(depths)-q[2]))
 return {'samples':len(samples),'minOutwardGapMm':min(gaps)*1000,'maxOutwardGapMm':max(gaps)*1000}

def verify(out):
 m=load(out/'final.glb');p,f,mats=m[0];design=json.loads((out/'design.json').read_text())
 ring_results=[];rings={}
 for i,target in enumerate(design['pleatRings'][1:],1):
  q,err=nearest_ring(p,target);y=design['profile'][i][0];rings[y]=q
  dr=(q[7]-q[6]);dl=(q[10]-q[9])
  ring_results.append({'yMm':y*1000,'rightReverseAdvanceMm':float(dr[0]*1000),'leftReverseAdvanceMm':float(dl[0]*1000),
   'rightInwardDepthMm':float(dr[2]*1000),'leftInwardDepthMm':float(-dl[2]*1000),
   'matchingMaxErrorMm':err*1000})
 reverse=[x for x in ring_results if min(x['rightReverseAdvanceMm'],x['leftReverseAdvanceMm'])>0]
 assert len(reverse)>=1 and all(min(x['rightInwardDepthMm'],x['leftInwardDepthMm'])>0 for x in reverse)
 assert mats['Sea-glass braid']==mats['Soft ivory detail']==76
 native=json.loads((out/'authoring'/'boundary-010.json').read_text())
 result={'status':'pass','scope':'actual exported vertices matched uniquely within 1um; front x reversal and depth, true material triangle counts and sampled clasp clearance; this is not cloth physics, fit or exhaustive collision validation',
 'components':len(m),'totalTriangles':sum(len(a[1]) for a in m),'garmentTriangles':len(f),'garmentMaterials':mats,
 'garmentBoundsMm':[list(map(float,p.min(axis=0)*1000)),list(map(float,p.max(axis=0)*1000))],
 'foldRows':ring_results,'twoTrueFoldbackRows':len(reverse),'maxMeasuredReverseAdvanceMm':max(min(x['rightReverseAdvanceMm'],x['leftReverseAdvanceMm']) for x in reverse),
 'minMeasuredDepthMm':min(min(x['rightInwardDepthMm'],x['leftInwardDepthMm']) for x in reverse),
 'nativeLogicalFaceGroupsBeforeMaterial':native['faces'],'nativeLogicalVerticesBeforeMaterial':native['vertices'],
 'nativeLogicalEdgesBeforeMaterial':native['edges'],'nativeEulerBeforeMaterial':native['vertices']-native['edges']+native['faces'],
 'claspExteriorSamples':outside_button(m[1],m[0])}
 dump(out/'art-check.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('out',type=Path);verify(a.parse_args().out)
