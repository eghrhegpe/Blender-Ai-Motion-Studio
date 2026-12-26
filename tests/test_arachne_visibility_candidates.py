"""Deterministic fit unit checks plus optional original N20 GLB evidence.
Run python -B test_visibility_candidates.py [path to inputs/n20].
NumPy is used ONLY in the independent offline GLB raycast test.
"""
import hashlib, json, math, struct, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arachne_visibility_candidates import close_candidates
CAM={'eye':[3.75,4.85,-10.8],'target':[0,1.5,.1],'fov':37,'orthoHeight':1,'projection':'perspective','up':[0,1,0]}
class Fit(unittest.TestCase):
 def test_deterministic_finite_and_fit(self):
  boxes=[[[0.,0.,0.],[1.,.4,.1]],[[.2,.4,-.2],[.3,1.,.4]]]
  x=close_candidates(boxes,CAM); self.assertEqual(x,close_candidates(boxes,CAM)); self.assertLessEqual(len(x),400)
  self.assertTrue(any(row['elevationDegrees']<0 for row in x))
  for row in x:
   self.assertLessEqual(row['maxGroupNDC'],.84+1e-10);self.assertTrue(all(abs(a-b)<1e-12 for a,b in zip(row['camera']['target'],[.5,.5,.1])))
 def test_invalid(self):
  for box in ([],[[[0,0,0],[0,0,0]]],[[[1,0,0],[0,1,1]]],[[[0,0,0],[float('nan'),1,1]]]):
   with self.assertRaises(ValueError):close_candidates(box,CAM)
  with self.assertRaises(ValueError):close_candidates([[[0,0,0],[1,1,1]]],{**CAM,'projection':'orthographic'})

def original_n20(root):
 import numpy as np
 raw=(root/'model.glb').read_bytes(); specs=(root/'steps.json').read_bytes(); s=json.loads(specs)
 assert hashlib.sha256(raw).hexdigest()=='9193f0670a84a8672f22afafcba1edc27dd8d3e5b62095b15d115fd6b3576414'
 assert hashlib.sha256(specs).hexdigest()=='620458d6608e8b34c7b9051cc9bc91dc7f843e79355363f84140fccb8b19e910'
 length=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+length]);payload=memoryview(raw)[28+length:]
 def acc(i):
  a=doc['accessors'][i];v=doc['bufferViews'][a['bufferView']];t={5126:'<f4',5123:'<u2',5125:'<u4',5121:'u1'}[a['componentType']];k={'VEC3':3,'SCALAR':1}[a['type']];z=np.dtype(t).itemsize
  return np.ndarray((a['count'],k),dtype=t,buffer=payload,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',k*z),z))
 triangles=[];vertices=[];bb=[]
 for st in s['steps'][:417]:
  n=doc['nodes'][st['node']];assert n['name']==st['name'];x,y,z,w=n['rotation'];R=np.array([[1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],[2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],[2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]])
  p,=doc['meshes'][n['mesh']]['primitives'];m=doc['materials'][p['material']];assert m.get('alphaMode','OPAQUE')=='OPAQUE' and not m.get('doubleSided') and not m.get('extensions',{}).get('KHR_materials_transmission')
  v=acc(p['attributes']['POSITION']).astype(float)*n.get('scale',[1,1,1]);v=v@R.T+n.get('translation',[0,0,0]);vertices.append(v);triangles.append(v[acc(p['indices']).reshape(-1,3)]);bb.append([v.min(0),v.max(0)])
 bb=np.array(bb)
 def ray(eye,p,n):
  dr=p-eye;dr/=np.linalg.norm(dr);sl=(bb[:n]-eye)/np.where(abs(dr)<1e-12,1e-12,dr);near=sl.min(1).max(1);far=sl.max(1).min(1);best=(float('inf'),None)
  for j in np.where(far>=np.maximum(near,1e-7))[0]:
   if near[j]>best[0]:continue
   tri=triangles[j];v0=tri[:,0];e1=tri[:,1]-v0;e2=tri[:,2]-v0;h=np.cross(dr,e2);a=np.einsum('ij,ij->i',e1,h);mask=a>1e-10;f=1/np.where(mask,a,1);sv=eye-v0;u=f*np.einsum('ij,ij->i',sv,h);q=np.cross(sv,e1);v=f*(q@dr);tt=f*np.einsum('ij,ij->i',e2,q);ok=mask&(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(tt>1e-7)
   if ok.any() and tt[ok].min()<best[0]:best=(tt[ok].min(),int(j+1))
  return best[1]
 def check(row,n):
  camera=row['camera'];eye=np.array(camera['eye']);target=np.array(camera['target'])
  if np.any(np.all((eye>=bb[:n,0]-.003)&(eye<=bb[:n,1]+.003),axis=1)):return None
  f=target-eye;f/=np.linalg.norm(f);r=np.cross(f,[0,1,0]);r/=np.linalg.norm(r);u=np.cross(r,f);tan=np.tan(np.radians(camera['fov']/2));aspect=16/9
  box=bb[n-1];center=box.mean(0);samples=np.vstack([center,vertices[n-1][np.round(np.linspace(0,len(vertices[n-1])-1,6)).astype(int)]])
  if ray(eye,center,n)!=n:return None
  hits=sum(ray(eye,p,n)==n for p in samples)
  if hits<4:return None
  pts=np.array([[x,y,z] for x in box[:,0] for y in box[:,1] for z in box[:,2]])-eye;dep=pts@f
  if dep.min()<=.05:return None
  screen=np.c_[(pts@r)/(dep*tan*aspect),(pts@u)/(dep*tan)];lo,hi=screen.min(0),screen.max(0)
  if abs(screen).max()>.84+1e-10:return None
  grid=sum(ray(eye,eye+f+x*tan*aspect*r+y*tan*u,n)==n for x in np.linspace(lo[0],hi[0],5) for y in np.linspace(lo[1],hi[1],5))
  return [int(hits),int(grid)] if grid>=5 else None
 # Exact context of four adjacent head parts, retained real prefix at each step.
 rows=close_candidates(bb[413:417].tolist(),s['renderCamera'])
 good=[]
 for row in rows:
  a=check(row,416)
  if a:
   b=check(row,417)
   if b:good.append({'candidate':row,'step416':a,'step417':b})
 assert good, 'no shared low-angle candidate passed original GLB raycast'
 # Independently check the source direction even when zoomed in: no false
 # claim that center crop can reveal covered surfaces.
 source_back=np.array(s['renderCamera']['eye'])-s['renderCamera']['target'];source_back/=np.linalg.norm(source_back)
 c=bb[413:417].reshape(-1,3);c=(c.min(0)+c.max(0))/2
 original_center_hits={str(n):ray(c+source_back*.7,bb[n-1].mean(0),n) for n in (416,417)}
 assert original_center_hits=={'416':414,'417':414}
 # A failed 402 probe is not proof of global invisibility.
 joint=close_candidates(bb[400:402].tolist(),s['renderCamera']);joint_good=sum(check(row,402) is not None for row in joint)
 print(json.dumps({'glb_sha256':hashlib.sha256(raw).hexdigest(),'steps_sha256':hashlib.sha256(specs).hexdigest(),'joint_context_candidates':len(joint),'joint_402_robust_passes':joint_good,'head_candidates':len(rows),'common_416_417_passes':len(good),'first_by_min_angle':good[0],'best_by_visibility':max(good,key=lambda g:(sum(g['step416'])+sum(g['step417']))),'same_source_direction_blocker':original_center_hits,'evidence':'offline triangle front-face raycast; native renderer untested'},indent=2))
if __name__=='__main__':
 suite=unittest.defaultTestLoader.loadTestsFromTestCase(Fit)
 if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():sys.exit(1)
 if len(sys.argv)>1:original_n20(Path(sys.argv[1]))
