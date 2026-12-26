"""Frozen blind-study geometry evaluator. Uses actual GLB positions, not node names or part metadata."""
import argparse, json, math, struct, pathlib, zipfile, hashlib
import numpy as np

P=argparse.ArgumentParser(); P.add_argument('glb',type=pathlib.Path);P.add_argument('--output',type=pathlib.Path,required=True);a=P.parse_args()
b=a.glb.read_bytes();assert b[:4]==b'glTF';length,tag=struct.unpack_from('<II',b,12);assert tag==0x4e4f534a
g=json.loads(b[20:20+length]);blen,btag=struct.unpack_from('<II',b,20+length);assert btag==0x004e4942
raw=b[28+length:28+length+blen]
dtype={5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}
dims={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
def acc(i):
 x=g['accessors'][i];v=g['bufferViews'][x['bufferView']];d=np.dtype(dtype[x['componentType']]);n=dims[x['type']];stride=v.get('byteStride',n*d.itemsize)
 return np.ndarray((x['count'],n),dtype=d,buffer=raw,offset=v.get('byteOffset',0)+x.get('byteOffset',0),strides=(stride,d.itemsize)).copy()
def trs(n):
 if 'matrix' in n:return np.array(n['matrix'],dtype=float).reshape(4,4).T
 x,y,z,w=n.get('rotation',[0,0,0,1]);r=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
 M=np.eye(4);M[:3,:3]=r@np.diag(n.get('scale',[1,1,1]));M[:3,3]=n.get('translation',[0,0,0]);return M
parts=[]
def visit(i,parent):
 n=g['nodes'][i]; M=parent@trs(n)
 if 'mesh'in n:
  vlist=[];triangles=0;zero=0;mats=[]
  for p in g['meshes'][n['mesh']]['primitives']:
   assert p.get('mode',4)==4
   v=acc(p['attributes']['POSITION']).astype(float); v=(v@M[:3,:3].T+M[:3,3])*1000
   f=acc(p['indices']).reshape(-1,3) if 'indices'in p else np.arange(len(v)).reshape(-1,3); tri=v[f]
   area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
   zero+=int(np.count_nonzero(area<1e-8));triangles+=len(f);vlist.append(v)
   mats.append(g['materials'][p['material']].get('pbrMetallicRoughness',{}).get('baseColorFactor',[1,1,1,1]) if 'material'in p else [1,1,1,1])
  v=np.concatenate(vlist);parts.append(dict(name=n.get('name',f'node{i}'),vertices=v,triangles=triangles,zero=zero,mats=mats))
 for c in n.get('children',[]):visit(c,M)
for i in g['scenes'][g.get('scene',0)]['nodes']:visit(i,np.eye(4))
assert parts
ring=max(parts,key=lambda p:np.ptp(p['vertices'][:,0])*np.ptp(p['vertices'][:,2]));ticks=[x for x in parts if x is not ring]
v=ring['vertices']; radius=np.linalg.norm(v[:,[0,2]],axis=1); ring_center=(v.min(0)+v.max(0))/2
rmin,rmax=float(radius.min()),float(radius.max());height=float(np.ptp(v[:,1])); ytop=float(v[:,1].max())
# Conservative outer support apothem computed from vertex angular gaps on outer edge.
outer=v[np.isclose(radius,rmax,atol=.001)]; angles=np.unique(np.round(np.arctan2(outer[:,2],outer[:,0])%(2*math.pi),7)); gaps=np.diff(np.r_[angles,angles[0]+2*math.pi]); apothem=rmax*math.cos(float(gaps.max())/2)
tol=.02; angle_tol=.05
def require(c,reason,errors):
 if not c:errors.append(reason)
errors=[];require(len(parts)==49,'expected 49 independently editable mesh nodes',errors)
require(np.max(np.abs(ring_center))<=tol,'ring center',errors);require(abs(rmin-70)<=tol,'ring inner vertex radius',errors);require(abs(rmax-90)<=tol,'ring outer radius',errors);require(abs(height-8)<=tol,'ring height',errors)
require(ring['zero']==0,'ring degenerate triangles',errors)
rows=[];slots=[]
for t in ticks:
 p=t['vertices'];c=(p.min(0)+p.max(0))/2; # symmetric rectangular component
 phi=math.atan2(c[2],c[0])%(2*math.pi);slot=int(round(phi/(2*math.pi/48)))%48;slots.append(slot)
 theta=slot*2*math.pi/48;delta=((phi-theta+math.pi)%(2*math.pi))-math.pi
 u=np.array([math.cos(theta),0,math.sin(theta)]);w=np.array([-math.sin(theta),0,math.cos(theta)])
 rp=p@u;tp=p@w; L=12 if slot%4==0 else 6; er=[]
 require(abs(math.degrees(delta))<=angle_tol,'spacing',er);require(abs(np.ptp(rp)-L)<=tol,'radial length',er);require(abs(np.ptp(tp)-1.6)<=tol,'tangential width / alignment',er);require(abs(np.ptp(p[:,1])-1.5)<=tol,'height',er)
 require(abs(p[:,1].min()-4)<=tol,'lower y',er);require(abs(rp.max()-88)<=tol,'outer radial end',er);require(abs(tp.max()+tp.min())<=tol,'centerline',er)
 support_lo=float(rp.min()-rmin);support_hi=float(apothem-np.linalg.norm(p[:,[0,2]],axis=1).max())
 require(support_lo>=-tol and support_hi>=-tol,'entire tick supported by conservative annulus',er)
 require(abs(p[:,1].min()-ytop)<=tol,'ring top contact',er);require(t['zero']==0,'degenerate triangle',er)
 # overlapping ticks would require angular extent > 7.5 degrees; support strictly separated sectors.
 angular_extent=max(abs(math.atan2(float(q@w),float(q@u))) for q in p)
 require(angular_extent<math.pi/48,'tick enters adjacent sector',er)
 # material RGB Euclidean separation
 contrast=max(np.linalg.norm(np.array(m[:3])-np.array(n[:3])) for m in t['mats'] for n in ring['mats'])
 require(contrast>.10,'material contrast',er)
 rows.append(dict(name=t['name'],slot=slot,major=slot%4==0,angleErrDeg=float(abs(math.degrees(delta))),radialLength=float(np.ptp(rp)),tangentialWidth=float(np.ptp(tp)),height=float(np.ptp(p[:,1])),outerEnd=float(rp.max()),lowerY=float(p[:,1].min()),supportInnerMargin=support_lo,supportOuterMargin=support_hi,triangles=t['triangles'],contrast=float(contrast),errors=er))
 if er:errors.append(f"tick slot {slot}: {', '.join(er)}")
require(sorted(slots)==list(range(48)),'unique angular slots 0..47',errors)
rows.sort(key=lambda r:r['slot'])
out=dict(sha256=hashlib.sha256(b).hexdigest(),allPass=not errors,toleranceMm=tol,toleranceDeg=angle_tol,meshNodes=len(parts),triangles=sum(p['triangles'] for p in parts),ring=dict(innerRadius=rmin,outerRadius=rmax,height=height,center=ring_center.tolist(),topY=ytop,conservativeOuterApothem=apothem,triangles=ring['triangles']),majorCount=sum(r['major'] for r in rows),minorCount=sum(not r['major'] for r in rows),ticks=rows,errors=errors)
a.output.write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k!='ticks'},indent=2))
