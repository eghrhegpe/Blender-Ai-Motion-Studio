"""Independent Python equations: no Three.js used as its own comparison oracle."""
import argparse, hashlib,json,math
from pathlib import Path
from itertools import combinations
p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--source',type=Path,required=True);a=p.parse_args()
d=json.loads(a.input.read_bytes());M=d['measurements'];tol=1e-10
def require(x,s):
 if not x:raise ValueError(s)
def mul(a,b):
 x,y,z,w=a;u,v,k,l=b
 return [w*u+x*l+y*k-z*v,w*v-x*k+y*l+z*u,w*k+x*v-y*u+z*l,w*l-x*u-y*v-z*k]
def axisq(axis,theta):
 s=math.sin(theta/2);return [s*x for x in axis]+[math.cos(theta/2)]
def conj(q):return [-q[0],-q[1],-q[2],q[3]]
def rotate(q,v):return mul(mul(q,[*v,0]),conj(q))[:3]
def dist(a,b):return math.dist(a,b)
def qerr(a,b):return min(dist(a,b),dist(a,[-x for x in b]))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
center=[-8.6,2.67,-4.7]
# Independent transcription from starglobe.js, checked against pinned source SHA.
k=[3,-4,5,-2];ax=[0,1.1,2.1,2.8]
bodies=[(.365,9,.5,.2),(.45,-13,-.7,.9),(1.045,21,.35,.4),(1.15,-29,-.28,2.2),(1.265,37,.22,1.2)]
parent=mul(mul(axisq([1,0,0],.42),axisq([0,1,0],.25)),axisq([0,0,1],.10))
require({(m['case'],m['time']) for m in M}=={(case,t) for case in ['actual','static-rings-negative','wrong-phase-negative'] for t in [9,21,69]} and len(M)==9,'observation matrix incomplete')
results=[]
for m in M:
 t=m['time'];case=m['case'];errors=[];ringrows=[];satrows=[]
 require(len(m['rings'])==4 and len(m['satellites'])==5 and dist(m['center'],center)<tol,'actual hierarchy/center mismatch')
 for i,r in enumerate(m['rings']):
  require(i==r['id'],'ring identity mismatch')
  angle=(t-21)/48*math.pi*k[i];local=axisq([math.cos(ax[i]),0,math.sin(ax[i])],angle);q=mul(parent,local);normal=rotate(q,[0,1,0])
  re={'localQuaternionL2':qerr(r['localQuaternion'],local),'worldQuaternionL2':qerr(r['worldQuaternion'],q),'worldNormalL2':dist(r['worldNormal'],normal),'parentQuaternionL2':qerr(r['parentWorldQuaternion'],parent),'normalMatrixVsQuatL2':dist(r['worldNormal'],r['normalFromWorldQuaternion']),'worldCenterL2':dist(r['worldPosition'],center)}
  if max(re.values())>tol:errors.append(f'ring{i}')
  ringrows.append(dict(id=i,axis=[math.cos(ax[i]),0,math.sin(ax[i])],speedCoefficient=k[i],expectedThetaRadians=angle,expectedQuaternion=q,expectedNormal=normal,observedQuaternion=r['worldQuaternion'],observedNormal=r['worldNormal'],errors=re))
 for i,s in enumerate(m['satellites']):
  require(i==s['id'],'sat identity mismatch');R,P,inc,ph=bodies[i];aa=ph+t/P*2*math.pi;c=math.cos(aa)*R;z=math.sin(aa)*R;local=[c,z*math.sin(inc),z*math.cos(inc)];world=[a+b for a,b in zip(center,local)];se={'worldPositionL2':dist(s['worldPosition'],world),'localPositionL2':dist(s['localPosition'],local),'worldQuaternionL2':qerr(s['worldQuaternion'],axisq([0,1,0],t*.5)),'orbitRadiusError':abs(dist(s['worldPosition'],center)-R)}
  if max(se.values())>tol:errors.append(f'satellite{i}')
  satrows.append(dict(id=i,period=P,radius=R,expectedWorldPosition=world,observedWorldPosition=s['worldPosition'],errors=se))
 results.append(dict(case=case,time=t,status='rejected' if errors else 'passed',mismatchObjects=errors,rings=ringrows,satellites=satrows))
actual={r['time']:r for r in results if r['case']=='actual'};require(all(r['status']=='passed' for r in actual.values()),'source animation differs from independently predicted world geometry')
stat=[r for r in results if r['case']=='static-rings-negative'];phase=[r for r in results if r['case']=='wrong-phase-negative'];require(any(r['status']=='rejected' for r in stat) and all(r['status']=='rejected' for r in phase),'counterfactual not rejected')
require(next(r for r in stat if r['time']==21)['status']=='passed','static control at aligned instant should be ambiguous, not falsely rejected')
for tm in [21,69]:
 normals=[r['observedNormal'] for r in actual[tm]['rings']];require(all(abs(dot(u,v))>1-tol for u,v in combinations(normals,2)),'world ring planes not aligned')
signed=[dot(a['observedNormal'],b['observedNormal']) for a,b in zip(actual[21]['rings'],actual[69]['rings'])]
require(all(abs(s-(-1 if i in [0,2] else 1))<tol for i,s in enumerate(signed)),'wrong normal orientation at 69 seconds')
moves=[dist(a['observedWorldPosition'],b['observedWorldPosition']) for a,b in zip(actual[21]['satellites'],actual[69]['satellites'])];require(all(m>1e-3 for m in moves),'stationary satellite escaped')
source=a.source.resolve()
sourceManifest={str(f.relative_to(source)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(source.rglob('*.js'))}
require(sourceManifest['src/scene/starglobe.js']=='c929e445562d2fad00023365c6e756d672124b16b01f91520f0bdae0a0c64997','wrong source')
report=dict(status='passed',scope='Actual source animation and Three.js observed world transforms, independently checked in Python. Static/phase counterfactuals executed against same validator. No implicit render claims.',inputSHA256=hashlib.sha256(a.input.read_bytes()).hexdigest(),sourceCommit='c083134787cb132a1cf887357833838cd430ae6f',BAMSCommit='2879ae3',sourceManifest=sourceManifest,tolerance=tol,alignedWorldNormalSignedDot21vs69=signed,satelliteDisplacement21vs69=moves,results=results)
a.out.write_text(json.dumps(report,indent=2)+'\n');print('signed normals',signed,'satellite motion',moves)
print('cases',[(r['case'],r['time'],r['status'],r['mismatchObjects']) for r in results])
