#!/usr/bin/env python3
"""Actual GLB geometric checks, including sampled width/roll and crossing evidence.
No claims about cloth fitting, sewn seams, coplanar overlap or physical knot.
"""
from __future__ import annotations
import argparse,itertools,json,math
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from native_studio import unpack,rows,dump
from create_neckerchief import ring_profile

def load(path):
 d,b=unpack(path.read_bytes());out=[]
 for n in d['nodes']:
  if 'mesh' not in n: continue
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
  st=[q];part=[]
  while st:
   v=st.pop()
   if v in seen:continue
   seen.add(v);part.append(v);st.extend(bd[v]-seen)
  comps.append(part)
 area=np.linalg.norm(np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]]),axis=1)*.5
 result={'vertices1umWelded':len(p),'triangles':len(f),'materialTriangles':mats,
 'zeroAreaTriangles':int(sum(area<1e-12)),'nonManifoldEdges':sum(len(r)>2 for r in edges.values()),
 'sameDirectionSharedEdges':sum(len(r)==2 and r[0]==r[1] for r in edges.values()),
 'boundaryLoops':[len(c) for c in comps],'boundaryNonCycleVertices':sum(len(r)!=2 for r in bd.values()),
 'bounds':[p.min(axis=0).tolist(),p.max(axis=0).tolist()]}
 assert not any(result[key] for key in ('zeroAreaTriangles','nonManifoldEdges','sameDirectionSharedEdges','boundaryNonCycleVertices')),result
 return result

def matched(p,target):
 t=np.array(target); shape=t.shape; flat=t.reshape(-1,3)
 distances=np.linalg.norm(flat[:,None,:]-p[None,:,:],axis=2);hits=distances.argmin(axis=1)
 assert len(set(hits))==len(hits)==len(p)
 err=float(distances.min(axis=1).max());assert err<1e-6
 return p[hits].reshape(shape),err

def segment_triangle(a,b,q):
 """Find ordinary noncoplanar intersection on a closed triangle."""
 v0=q[1]-q[0];v1=q[2]-q[0];direction=b-a
 # Moller-Trumbore with endpoint admission (non-adjacent faces only).
 h=np.cross(direction,v1);den=np.dot(v0,h)
 if abs(den)<1e-13:return None
 inv=1/den;s=a-q[0];u=np.dot(s,h)*inv
 if u< -1e-8 or u>1+1e-8:return None
 z=np.cross(s,v0);v=np.dot(direction,z)*inv
 if v< -1e-8 or u+v>1+1e-8:return None
 t=np.dot(v1,z)*inv
 if t< -1e-8 or t>1+1e-8:return None
 return a+direction*t

def crossing_pairs(ma,mb,same=False):
 p,f,_=ma;q,g,_=mb;A=p[f];B=q[g]
 loA=A.min(axis=1);hiA=A.max(axis=1);loB=B.min(axis=1);hiB=B.max(axis=1)
 cand=np.all((loA[:,None,:]<=hiB[None,:,:]+1e-8)&(hiA[:,None,:]>=loB[None,:,:]-1e-8),axis=2)
 if same:cand&=np.triu(np.ones(cand.shape,bool),1)
 pairs=[];points=[]
 for i,j in zip(*np.nonzero(cand)):
  if same and set(f[i])&set(g[j]):continue
  hits=[]
  for a,b in zip(A[i],np.roll(A[i],-1,axis=0)):
   hit=segment_triangle(a,b,B[j])
   if hit is not None:hits.append(hit)
  for a,b in zip(B[j],np.roll(B[j],-1,axis=0)):
   hit=segment_triangle(a,b,A[i])
   if hit is not None:hits.append(hit)
  if hits:pairs.append((int(i),int(j)));points.extend(hits)
 return {'trianglePairsWithNonCoplanarEdgeHits':len(pairs),'crossingYRangeMm':([float(min(x[1] for x in points)*1000),float(max(x[1] for x in points)*1000)] if points else None),
         'crossingBoundsMm': ([list(map(float,np.min(points,axis=0)*1000)),list(map(float,np.max(points,axis=0)*1000))] if points else None)}

def section(p,f,y):
 pts=[]
 for v in p[f]:
  for a,b in zip(v,np.roll(v,-1,axis=0)):
   if (a[1]-y)*(b[1]-y)<0:
    pts.append(a+(b-a)*(y-a[1])/(b[1]-a[1]))
 return np.array(pts)

def cap_front_distance(button,binding):
 p,f,_=button;bp,bf,_=binding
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
 meshes=load(out/'final.glb');design=json.loads((out/'design.json').read_text())
 assert len(meshes)==5
 result=[topo(*m) for m in meshes]
 assert [len(x['boundaryLoops']) for x in result]==[0,0,0,2,0]
 ribbon=[]
 for i,designR in enumerate(design['ribbons']):
  p,f,m=meshes[i];actual,err=matched(p,designR['rings'])
  before=load(out/'checkpoints'/f'{2+5*i:03}.glb')[i][0]
  pre,_=matched(before,ring_profile(designR['profile'],designR['kind'],0))
  width=np.linalg.norm(actual[:,0]-actual[:,8],axis=1)
  axis=actual[:,0]-actual[:,8];prior=pre[:,0]-pre[:,8]
  roll=np.degrees(np.arccos(np.clip(np.sum(axis*prior,axis=1)/np.linalg.norm(axis,axis=1)/np.linalg.norm(prior,axis=1),-1,1)))
  target=np.array([abs(row[2]) for row in designR['profile']]);assert np.max(abs(target-roll))<.01
  assert np.max(abs(width-np.array([row[1] for row in designR['profile']])))<1e-6
  ribbon.append({'node':i,'name':designR['name'],'actualRings':len(actual),'widthRangeMm':list(map(float,(width.min()*1000,width.max()*1000))),
    'actualRollRangeDegrees':list(map(float,(roll.min(),roll.max()))),'maxRingPointErrorMm':err*1000,
    'nonCoplanarSelfCrossing':crossing_pairs(meshes[i],meshes[i],True)})
 cross_nodes={f'{i}-{j}':crossing_pairs(meshes[i],meshes[j]) for i,j in itertools.combinations(range(5),2)}
 tail_sections=[]
 for y in np.linspace(.022,.099,78):
  a=section(*meshes[1][:2],y);b=section(*meshes[2][:2],y)
  if len(a) and len(b):
   overlap=min(a[:,0].max(),b[:,0].max())-max(a[:,0].min(),b[:,0].min())
   if overlap>0:tail_sections.append({'yMm':float(y*1000),'frontProjectionOverlapMm':float(overlap*1000),'conservativeZGapMm':float((a[:,2].min()-b[:,2].max())*1000)})
 assert tail_sections
 assert min(v['conservativeZGapMm'] for v in tail_sections)>0
 summary={'status':'measured','scope':'actual mesh 1um position weld, topology; nearest unique ring positions and measured roll before/after; noncoplanar edge hits, not full coplanar-overlap/contact or cloth simulation',
  'parts':result,'totalTriangles':sum(r['triangles'] for r in result),
  'ribbons':ribbon,'crossNodeNonCoplanarHits':cross_nodes,
  'tailProjectionOverlap':{'overlappingSections':len(tail_sections),'maxOverlapMm':max(v['frontProjectionOverlapMm'] for v in tail_sections),'minConservativeZGapMm':min(v['conservativeZGapMm'] for v in tail_sections),'rows':tail_sections},
  'buttonFrontGap':cap_front_distance(meshes[4],meshes[3]),
  'boundary':'Stylized sleeve and gathered ends can geometrically overlap near the wrap; separate mesh pieces are not welded, sewn or constrained.'}
 dump(out/'geometry-check.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);verify(p.parse_args().out)
