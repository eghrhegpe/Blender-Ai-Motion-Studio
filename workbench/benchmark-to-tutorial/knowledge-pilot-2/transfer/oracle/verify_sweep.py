"""Independent frozen physical evaluation of an elliptical seven-section sweep."""
import argparse, pathlib,json,struct,math,hashlib
from collections import Counter,defaultdict
import numpy as np
p=argparse.ArgumentParser();p.add_argument('glb',type=pathlib.Path);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
b=a.glb.read_bytes();assert b[:4]==b'glTF'
l,tag=struct.unpack_from('<II',b,12);assert tag==0x4e4f534a;g=json.loads(b[20:20+l]);n,tag=struct.unpack_from('<II',b,20+l);assert tag==0x004e4942;raw=b[28+l:28+l+n]
def acc(i):
 x=g['accessors'][i]; v=g['bufferViews'][x['bufferView']];d=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[x['componentType']]);k={'VEC3':3,'SCALAR':1}[x['type']]
 return np.ndarray((x['count'],k),dtype=d,buffer=raw,offset=v.get('byteOffset',0)+x.get('byteOffset',0),strides=(v.get('byteStride',k*d.itemsize),d.itemsize)).copy()
def trs(n):
 if 'matrix'in n:return np.array(n['matrix'],float).reshape(4,4).T
 x,y,z,w=n.get('rotation',[0,0,0,1]);rot=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
 M=np.eye(4);M[:3,:3]=rot@np.diag(n.get('scale',[1,1,1]));M[:3,3]=n.get('translation',[0,0,0]);return M
nodes=[];vertices=[];faces=[]
def visit(i,parent):
 n=g['nodes'][i];M=parent@trs(n)
 if 'mesh'in n:
  nodes.append(n.get('name',str(i)))
  for prim in g['meshes'][n['mesh']]['primitives']:
   assert prim.get('mode',4)==4
   v=(acc(prim['attributes']['POSITION']).astype(float)@M[:3,:3].T+M[:3,3])*1000
   f=acc(prim['indices']).reshape(-1,3) if 'indices'in prim else np.arange(len(v)).reshape(-1,3)
   faces.append(f+sum(len(x) for x in vertices));vertices.append(v)
 for j in n.get('children',[]):visit(j,M)
for i in g['scenes'][g.get('scene',0)]['nodes']:visit(i,np.eye(4))
V=np.concatenate(vertices);F=np.concatenate(faces)
# Weld geometrically coincident seam/normal/UV splits at 0.001 mm.
_,idx,inv=np.unique(np.round(V,3),axis=0,return_index=True,return_inverse=True);W=V[idx];G=inv[F]
tri=W[G];areas=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
edges=Counter(); dirs=Counter();adj=defaultdict(set)
for f in G:
 for x,y in zip(f,np.roll(f,-1)):
  x,y=int(x),int(y);edges[tuple(sorted((x,y)))]+=1;dirs[(x,y)]+=1;adj[x].add(y);adj[y].add(x)
visited=set();components=0;used=set(G.reshape(-1).tolist())
while used-visited:
 j=next(iter(used-visited));components+=1;stack=[j];visited.add(j)
 while stack:
  k=stack.pop()
  for t in adj[k]-visited:visited.add(t);stack.append(t)
bad_edges=sum(c!=2 for c in edges.values());bad_winding=sum(dirs[(x,y)]!=1 or dirs[(y,x)]!=1 for x,y in edges)
volume=float(np.sum(np.einsum('ij,ij->i',tri[:,0],np.cross(tri[:,1],tri[:,2])))/6)
stations=np.array([[0,0,0],[0,30,0],[10,60,4],[28,88,10],[50,108,22],[74,120,38],[94,127,58]],float)
tangents=np.array([stations[min(i+1,6)]-stations[max(i-1,0)] for i in range(7)]);tangents/=np.linalg.norm(tangents,axis=1)[:,None]
groups=np.argmin(np.linalg.norm(W[:,None,:]-stations[None,:,:],axis=2),axis=1)
tol=.06;errors=[];rows=[];prev=None;guide_minor=np.array([0.,0.,1.])
def check(ok,reason,lst):
 if not ok:lst.append(reason)
check(len(nodes)==1,'one mesh node',errors);check(components==1,'one connected component',errors);check(not bad_edges,'closed welded manifold',errors);check(not bad_winding,'oriented consistent edges',errors);check(np.min(areas)>1e-6,'nondegenerate',errors);check(volume>0,'positive oriented volume',errors)
for i,(center,T) in enumerate(zip(stations,tangents)):
 v=W[groups==i]; vv=v-center; norm=np.linalg.norm(vv,axis=1)
 perimeter=vv[norm>tol]; centers=len(v)-len(perimeter);errs=[]
 check(len(perimeter)==16,'16 perimeter positions',errs);check(centers<=1 and (i in (0,6) or centers==0),'extra interior points',errs)
 if len(perimeter)<3:
  rows.append(dict(i=i,errors=errs));errors+=errs;continue
 actualCenter=perimeter.mean(0);planeErr=float(np.max(np.abs(perimeter@T)));C=perimeter-actualCenter;_,vals,vecs=np.linalg.svd(C,full_matrices=False)
 major=vecs[0];minor=vecs[1]; got_major=float(np.sqrt(2)*vals[0]/np.sqrt(len(C)));got_minor=float(np.sqrt(2)*vals[1]/np.sqrt(len(C)));r=12-i
 # ellipse equation sampled on measured axes, independent of vertex order; ensure 16 evenly-spaced angles.
 angle=np.sort(np.arctan2((C@minor)/got_minor,(C@major)/got_major)%(2*np.pi));gaps=np.diff(np.r_[angle,angle[0]+2*np.pi]);uniformErr=float(np.max(np.abs(gaps-2*np.pi/16))*180/np.pi)
 eq=np.max(np.abs(((C@major)/got_major)**2+((C@minor)/got_minor)**2-1))
 guide_minor=guide_minor-T*(guide_minor@T);guide_minor/=np.linalg.norm(guide_minor)
 guide_err=math.degrees(math.acos(np.clip(abs(minor@guide_minor),0,1)))
 if prev is None:twist=guide_err
 else:
  transport=prev-T*(prev@T);transport/=np.linalg.norm(transport);twist=math.degrees(math.acos(np.clip(abs(minor@transport),0,1)))
 prev=minor
 check(np.linalg.norm(actualCenter)<=tol,'center',errs);check(planeErr<=tol,'local section plane',errs);check(abs(got_major-1.25*r)<=tol,'major semiaxis',errs);check(abs(got_minor-.8*r)<=tol,'minor semiaxis',errs);check(eq<.015,'elliptic sample',errs);check(uniformErr<1.,'uniform angular samples',errs);check(twist<5.0,'sudden frame twist',errs)
 rrow=dict(i=i,perimeter=len(perimeter),capCenterCount=centers,centerErrorMm=float(np.linalg.norm(actualCenter)),planeErrorMm=planeErr,majorRadiusMm=got_major,minorRadiusMm=got_minor,ellipseEqError=float(eq),spacingErrorDeg=uniformErr,transportTwistDeg=twist,guideFrameDeviationDeg=guide_err,errors=errs)
 rows.append(rrow)
 if errs:errors.append(f"station {i}: {', '.join(errs)}")
out=dict(sha256=hashlib.sha256(b).hexdigest(),allPass=not errors,nodes=len(nodes),faces=len(F),weldedVertices=len(W),components=components,badEdges=bad_edges,badWinding=bad_winding,degenerate=int(np.count_nonzero(areas<=1e-6)),signedVolumeMm3=volume,stations=rows,errors=errors,scope='Checks physical shape, finite triangulated solid and transport stability; not continuous curvature, surface contact, FEM or general self-intersection proof.')
a.output.write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k!='stations'},indent=2))
