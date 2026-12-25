#!/usr/bin/env python3
"""Read actual exported native GLB, not requested arrays; topology and sampled sections."""
import argparse,json,math,itertools
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
from native_studio import unpack,rows,dump
def load(path):
 d,b=unpack(path.read_bytes());out=[]
 for n in d['nodes']:
  ps=[];fs=[];lookup={};mats=Counter()
  for p in d['meshes'][n['mesh']]['primitives']:
   pts=rows(d,b,p['attributes']['POSITION']);inds=np.array(rows(d,b,p['indices'])).reshape(-1,3)
   ids=[]
   for q in pts:
    k=tuple(round(a,6) for a in q)
    if k not in lookup:lookup[k]=len(ps);ps.append(q)
    ids.append(lookup[k])
   fs.extend([[ids[i] for i in row] for row in inds]);mats[d['materials'][p['material']]['name']]+=len(inds)
  out.append((np.array(ps),np.array(fs),dict(mats)))
 return out
def topo(p,f,mats):
 edges=defaultdict(list)
 for row in f.tolist():
  for i,j in zip(row,row[1:]+row[:1]):edges[tuple(sorted((i,j)))].append((i,j))
 b=[e for e,r in edges.items() if len(r)==1];bd=defaultdict(set)
 for i,j in b:bd[i].add(j);bd[j].add(i)
 comps=[];seen=set()
 for q in bd:
  if q in seen:continue
  stack=[q];part=[]
  while stack:
   v=stack.pop()
   if v in seen:continue
   seen.add(v);part.append(v);stack.extend(bd[v]-seen)
  comps.append(part)
 area=np.linalg.norm(np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]]),axis=1)*.5
 result={'vertices1umWelded':len(p),'triangles':len(f),'materialTriangles':mats,'zeroAreaTriangles':int(sum(area<1e-12)),
 'nonManifoldEdges':sum(len(r)>2 for r in edges.values()),'sameDirectionSharedEdges':sum(len(r)==2 and r[0]==r[1] for r in edges.values()),
 'boundaryLoops':[{'vertices':len(c),'heightRange':list(map(float,(min(p[c,1]),max(p[c,1]))))} for c in comps],
 'boundaryNonCycleVertices':sum(len(r)!=2 for r in bd.values()),'bounds':[p.min(axis=0).tolist(),p.max(axis=0).tolist()]}
 assert not any(result[key] for key in ('zeroAreaTriangles','nonManifoldEdges','sameDirectionSharedEdges','boundaryNonCycleVertices')),result
 return result
def cross(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]
def slice_at(p,f,y):
 seg=[]
 for q in p[f]:
  if y<=q[:,1].min() or y>=q[:,1].max():continue
  points=[]
  for a,b in zip(q,np.roll(q,-1,axis=0)):
   if (a[1]-y)*(b[1]-y)<0:
    v=a+(b-a)*((y-a[1])/(b[1]-a[1]));points.append(v[[0,2]])
  assert len(points)==2
  seg.append(points)
 return np.array(seg)
def crossings(s,t=None):
 if t is None:t=s;same=True
 else:same=False
 n,m=len(s),len(t)
 a=s[:,0,None,:];b=s[:,1,None,:];c=t[None,:,0,:];d=t[None,:,1,:]
 o1=cross(b-a,c-a);o2=cross(b-a,d-a);o3=cross(d-c,a-c);o4=cross(d-c,b-c)
 proper=(o1*o2 < -1e-18)&(o3*o4 < -1e-18)
 if same:proper &=np.triu(np.ones((n,m),bool),1)
 return int(proper.sum())
def polygon_ring(p,y,r):
 idx=np.flatnonzero(abs(p[:,1]-y)<1e-6);q=p[idx];assert len(q)==len(r),(y,len(q),len(r))
 known=np.array(r)
 dist=np.linalg.norm(q[:,None,:]-known[None,:,:],axis=2)
 picked=np.argmin(dist,axis=0);assert len(set(picked))==len(r)
 assert float(dist.min(axis=0).max())<1e-6
 return q[picked]
def point_segment_distance(points,seg):
 a=seg[None,:,0,:];b=seg[None,:,1,:];x=points[:,None,:];u=b-a
 t=np.clip(np.sum((x-a)*u,axis=2)/np.sum(u*u,axis=2),0,1)
 return np.linalg.norm(x-a-t[...,None]*u,axis=2).min(axis=1)
def outside_belt(button_samples,belt_faces):
 tri=belt_faces
 # Exact piecewise planar z of the front torso at each sampled x,y.
 gaps=[]
 for q in button_samples:
  x=tri[:,:,0];y=tri[:,:,1];z=tri[:,:,2]
  den=(y[:,1]-y[:,2])*(x[:,0]-x[:,2])+(x[:,2]-x[:,1])*(y[:,0]-y[:,2])
  with np.errstate(divide='ignore',invalid='ignore'):
   a=((y[:,1]-y[:,2])*(q[0]-x[:,2])+(x[:,2]-x[:,1])*(q[1]-y[:,2]))/den
   b=((y[:,2]-y[:,0])*(q[0]-x[:,2])+(x[:,0]-x[:,2])*(q[1]-y[:,2]))/den
  c=1-a-b;hit=(a>=-1e-6)&(b>=-1e-6)&(c>=-1e-6)&(abs(den)>1e-12)
  depths=(a[hit]*z[hit,0]+b[hit]*z[hit,1]+c[hit]*z[hit,2]);assert len(depths)
  gaps.append(float(min(depths)-q[2]))
 return min(gaps),max(gaps)
def verify(out):
 meshes=load(out/'final.glb');design=json.loads((out/'design.json').read_text())
 results=[topo(*m) for m in meshes]
 assert [len(m['boundaryLoops']) for m in results]==[2,2,0,0]
 p,f,mat=meshes[0];bp,bf,_=meshes[1]
 assert len(p)==len(design['profile'])*64 and len(f)==(len(design['profile'])-1)*128
 assert mat['Sea-glass braid']==mat['Soft ivory detail']==128
 ring_counts=[];ring_clearances=[]
 for i,r in enumerate(design['rings']):
  y=design['profile'][i][0];q=polygon_ring(p,y,r);rx,rz=design['profile'][i][1:3]
  angles=np.arctan2(-q[:,2]/rz,q[:,0]/rx);adv=(np.roll(angles,-1)-angles+math.pi)%(2*math.pi)-math.pi
  # The same B→C "back" segment for every cell (actual exported vertices).
  assert (np.flatnonzero(adv<0)==np.arange(1,64,4)).all()
  ring_counts.append(int(sum(adv<0)))
  seg=np.stack([q[:,[0,2]],np.roll(q[:,[0,2]],-1,axis=0)],axis=1)
  assert crossings(seg)==0
  ring_clearances.append(float(np.degrees(adv.min())))
 strip_y=[x[0] for x in design['profile']]
 sample_y=[a+(b-a)*t for a,b in zip(strip_y,strip_y[1:]) for t in (.1,.2,.35,.5,.65,.8,.9)]
 for y in sample_y:assert crossings(slice_at(p,f,y))==0,('self crossing at',y)
 overlap_y=np.linspace(.3221,.3449,25);clearances=[]
 for y in overlap_y:
  sa=slice_at(p,f,y);ba=slice_at(bp,bf,y)
  assert crossings(sa,ba)==0
  clearances.append(float(min(point_segment_distance(sa.reshape(-1,2),ba))))
 buttons=[]
 for p1,f1,_ in meshes[2:]:
  verts=p1[f1];samples=np.vstack([p1,verts.mean(axis=1),(verts[:,0]+verts[:,1])/2,(verts[:,1]+verts[:,2])/2,(verts[:,2]+verts[:,0])/2])
  mn,mx=outside_belt(samples,bp[bf]);assert mn>0,('button intersects band surface',mn)
  buttons.append({'sampleCount':len(samples),'minOutwardZGapMm':mn*1000,'maxOutwardZGapMm':mx*1000})
 result={'status':'pass','scope':'1um position weld within each node; actual GLB topology, ring geometry and sampled cross-sections; not proof of full continuous collision freedom or body fit',
 'parts':results,'totalTriangles':sum(r['triangles'] for r in results),'foldbacksEachRing':ring_counts,
 'maxReverseAnglesDegreesPerRing':ring_clearances,'sampledStripSectionsWithoutProperCrossings':len(sample_y),
 'sampledOverlapSectionsWithoutCrossings':len(overlap_y),'minSampledSkirtWaistbandClearanceMm':min(clearances)*1000,'buttonExteriorSamples':buttons,
 'physicalBoundary':'separate non-welded waistband and skirt with overlapping heights; button shanks slightly offset outside thin shell, not intersecting sampled surface'}
 dump(out/'geometry-check.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);verify(p.parse_args().out)
