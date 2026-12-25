"""Evidence-derived preview camera plan. All coordinates remain native Y-up.
The existing Arachne camera packer can consume the camera fields unchanged.
"""
import math, json,sys,hashlib
from pathlib import Path
from arachne_director_semantics import derive
def lerp(a,b,u):return a+(b-a)*u
def smooth(u):
 u=max(0.,min(1.,u)); return u*u*(3-2*u)
def normalize(v):
 import numpy as np
 length=np.linalg.norm(v)
 if not np.isfinite(length) or length<1e-9:raise ValueError('degenerate camera vector')
 return v/length
def teaching_schedule(spec,group):
 """One deterministic teaching schedule for both planning and verification."""
 steps=spec['steps'];reps=group['layout']['repSteps'];first=reps[0];last_rep=reps[-1]
 holds=[];important={i:'boundary primitive' for i in range(1,first)}
 for i in reps:important[i]='first cross-section' if i==first else 'layout representative'
 axis='XYZ'.index(group['layout']['alongAxis']);indices=range(first,group['end']+1)
 for i in (min(indices,key=lambda i:steps[i-1]['params']['size'][axis]),max(indices,key=lambda i:steps[i-1]['params']['size'][axis])):
  important.setdefault(i,'dimension extreme')
 seen=set()
 for i in indices:
  key=json.dumps(steps[i-1]['params'].get('material'),sort_keys=True)
  if key not in seen:seen.add(key);important.setdefault(i,'first material variant')
  if i==group['end'] or steps[i-1]['provenance']['batch']!=steps[i]['provenance']['batch']:important.setdefault(i,'batch completion')
 for i in range(1,group['end']+1):
  if i==1:hold=14
  elif i in reps:hold=20 if i==first else 18
  elif i==group['end']:hold=20
  elif i in important:hold=10
  else:hold=2
  holds.append(hold)
 starts=[0]
 for hold in holds[:-1]:starts.append(starts[-1]+hold)
 f0=starts[first-1];f1=starts[reps[1]-1];g0=starts[last_rep-1]+holds[last_rep-1]
 rows=[]
 for n,hold,start in zip(range(1,len(holds)+1),holds,starts):
  for j in range(hold):
   frame=start+j
   mode='overview' if frame<f0 else 'focus' if frame<f1 else 'layout' if frame<g0 else 'growth' if n<group['end'] else 'complete'
   rows.append({'frame':frame,'sourceStep':n,'mode':mode,'representative':n in important,'why':important.get(n,'geometry growth')})
 return rows,(f0,f1,g0)

def make(spec, group, fps=12):
 import numpy as np
 steps=spec['steps'];prefix=steps[:group['end']]
 if not all(s['params']['shape']=='cube' and not any(s['params']['rotation']) for s in prefix):raise ValueError('directed experiment only supports axis-aligned cube prefixes; retain existing overview')
 if set((group['layout']['rowAxis'],group['layout']['alongAxis']))!={'X','Z'}:raise ValueError('horizontal layout required; retain existing overview for other axes')
 def bounds(parts):
  p=np.array([s['params']['position'] for s in parts]);r=np.array([s['params']['size'] for s in parts])/2
  return (p-r).min(axis=0),(p+r).max(axis=0)
 lo,hi=bounds(prefix);center=(lo+hi)/2
 original=spec['renderCamera'];assert original['projection']=='perspective'
 y=np.array([0.,1.,0.])
 # Source camera azimuth preserved; minimum elevation exposes thin horizontal layout.
 origin=np.array(original['eye'])-np.array(original['target'])
 horizontal=normalize(origin-origin[1]*y);elevation=max(math.atan2(origin[1],np.linalg.norm(origin-origin[1]*y)),math.radians(32))
 direction=math.cos(elevation)*horizontal+math.sin(elevation)*y
 reps=group['layout']['repSteps'];assert len(reps)>=2 and reps==sorted(set(reps));first=reps[0];last_rep=reps[-1]
 first_target=lerp(center,np.array(steps[first-1]['params']['position']),.28)
 reps_target=lerp(center,np.mean([steps[i-1]['params']['position'] for i in reps],axis=0),.18)
 fov=math.radians(original['fov']);aspect=16/9
 if not math.isfinite(fov) or not 0.09<fov<2.1:raise ValueError('invalid registered fov')
 corners=np.array([[x,y,z] for x in [lo[0],hi[0]] for y in [lo[1],hi[1]] for z in [lo[2],hi[2]]])
 def project(points,eye,target):
  forward=normalize(target-eye);right=normalize(np.cross(forward,y));up=np.cross(right,forward);v=points-eye
  z=v@forward
  if min(z)<=0:return np.full((len(points),2),np.inf)
  return np.column_stack((v@right/(z*math.tan(fov/2)*aspect),v@up/(z*math.tan(fov/2))))
 def orbit(theta):
  c,s=math.cos(theta),math.sin(theta);x,yy,z=direction
  return np.array([c*x+s*z,yy,-s*x+c*z])
 # Fit all chapter bounding corners at the beginning and end of the orbit.
 dist=max(np.linalg.norm(hi-lo),1)
 while any(np.max(np.abs(project(corners,center+orbit(theta)*dist,center)),axis=0).max()>.81 for theta in [0,math.radians(6),math.radians(12)]):dist*=1.04
 focus=dist*.86
 scheduled,(f0,f1,g0)=teaching_schedule(spec,group)
 total=len(scheduled)
 rows=[]
 for claim in scheduled:
   n=claim["sourceStep"];frame=claim["frame"]
   if frame<f0:target=center;distance=dist
   elif frame<f1:
    u=smooth((frame-f0)/(1.2*fps));target=lerp(center,first_target,u);distance=lerp(dist,focus,u)
   elif frame<g0:
    u=smooth((frame-f1)/(1.2*fps));target=lerp(first_target,reps_target,u);distance=focus
   else:
    u=smooth((frame-g0)/(2*fps));target=lerp(reps_target,center,u);distance=lerp(focus,dist,u)
   theta=math.radians(12)*frame/max(1,total-1)
   eye=target+orbit(theta)*distance
   p=steps[n-1]['params'];focal=np.array(p['position'])
   npix=project([focal],eye,target)[0]
   r=np.array(p['size'])/2
   focal_corners=np.array([focal+[x,yv,z] for x in [-r[0],r[0]] for yv in [-r[1],r[1]] for z in [-r[2],r[2]]])
   if np.abs(project(focal_corners,eye,target)).max()>0.95:raise ValueError(f'focus outside safe frame at source {n}; retain overview')
   # Actual native raycast in consumer remains authoritative.
   rows.append({**claim,
                'screenCenterCandidate':npix.tolist(),'camera':{**original,'target':target.tolist(),'eye':eye.tolist()},
                'yawDegrees':math.degrees(theta),'distance':float(distance)})
 return {'fps':fps,'frames':rows,'sourceGroup':group,'durationSeconds':total/fps,'sourceCamera':original,'sourceStepCount':group['end'],
         'scope':'derived view; unchanged model and source operations'}
def verify_teaching_plan(spec,plan):
 """Reject unsupported teaching claims even if geometry/video hashes match.
 No comparison of platform-dependent floating point camera coordinates.
 """
 if plan['sourceGroup'] not in derive(spec)['groups']:
  raise ValueError('source group is not supported by original numeric records')
 if not isinstance(plan['fps'],int) or not 0<plan['fps']<=24 or 24%plan['fps']:
  raise ValueError('capture fps must divide 24')
 expected,_=teaching_schedule(spec,plan['sourceGroup'])
 fields=('frame','sourceStep','mode','representative','why')
 signature=lambda rows:[tuple(r[k] for k in fields) for r in rows]
 if plan['sourceStepCount']!=plan['sourceGroup']['end'] or signature(plan['frames'])!=signature(expected):
  raise ValueError('teaching plan/order does not match derived facts')
 return expected

if __name__=='__main__':
 p=Path(sys.argv[1]);d=json.loads(p.read_text(encoding='utf-8'));g=derive(d)['groups'][0];plan=make(d,g)
 plan['stepsSha256']=hashlib.sha256(p.read_bytes()).hexdigest()
 Path(sys.argv[2]).write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
 print('frames',len(plan['frames']),'duration',plan['durationSeconds'],'steps',len({r['sourceStep'] for r in plan['frames']}),'max yaw velocity',max(abs(b['yawDegrees']-a['yawDegrees'])*plan['fps'] for a,b in zip(plan['frames'],plan['frames'][1:])))

