"""Evidence-derived preview camera plan. All coordinates remain native Y-up.
The existing Arachne camera packer can consume the camera fields unchanged.
"""
import math, json,sys,hashlib
from copy import deepcopy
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

# Chapter-local span from SHA-bound original native registration geometry.
SPAN_KIND='verified-native-chapter-span'
SEMANTIC_POLICY_V1='verified-chapter-semantic-v1'
SEMANTIC_POLICY_V2='verified-chapter-semantic-v2'
SEMANTIC_POLICY='verified-chapter-semantic-v3'
SEMANTIC_POLICIES=(SEMANTIC_POLICY_V1,SEMANTIC_POLICY_V2,SEMANTIC_POLICY)
EXACT_PIXEL_POLICY='exact-pixel-v1'
def _add(a,b):return [x+y for x,y in zip(a,b)]
def _sub(a,b):return [x-y for x,y in zip(a,b)]
def _mul(a,k):return [x*k for x in a]
def _dot(a,b):return sum(x*y for x,y in zip(a,b))
def _cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def _unit(a):
 length=math.hypot(*a)
 if not math.isfinite(length) or length<1e-9:raise ValueError('degenerate span camera vector')
 return _mul(a,1/length)
def _corners(bounds):
 lo,hi=bounds
 return [[x,y,z] for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])]

def _verified_span(spec,doc,binary,start,end,*,semantic=False):
 from arachne_glb_bounds import step_world_bounds
 steps=spec['steps']
 if type(start) is not int or type(end) is not int or not 1<=start<=end<=len(steps):
  raise ValueError('invalid absolute source span')
 if not semantic and end-start+1>32:raise ValueError('mixed chapter experiment requires at most 32 source states')
 chapter=steps[start-1]['chapter']
 c=[x for x in spec['chapters'] if x['index']==chapter and x['endPartCount']==end and x['partCount']==end-start+1]
 previous=[x for x in spec['chapters'] if x['index']==chapter-1 and x['endPartCount']==start-1]
 if type(chapter) is not int or chapter<1 or len(c)!=1 or len(previous)!=1 or any(s['chapter']!=chapter for s in steps[start-1:end]):
  raise ValueError('span must match one complete archived chapter boundary')
 bounds={i:step_world_bounds(doc,binary,steps[i-1]) for i in range(start,end+1)}
 shape_first={};rotated=[];rotated_repeated=[]
 for i in range(start,end+1):
  s=steps[i-1];shape=s['params']['shape'];seen=shape in shape_first
  shape_first.setdefault(shape,i)
  # A real registered nonidentity quaternion, not source -0.0/full-turn angle.
  q=doc['nodes'][s['node']].get('rotation',[0,0,0,1])
  if math.hypot(*q[:3])>1e-8:
   rotated.append(i)
   if seen:rotated_repeated.append(i)
 first_rotated=(rotated_repeated or rotated or [None])[0]
 reps=[start]
 if first_rotated is not None and first_rotated not in reps:reps.append(first_rotated)
 present={steps[i-1]['params']['shape'] for i in reps}
 remaining=[i for shape,i in shape_first.items() if shape not in present]
 # Largest first occurrence of an unrepresented primitive, measured in world bounds.
 remaining.sort(key=lambda i:(-max(_sub(bounds[i][1],bounds[i][0])),i))
 reps.extend(remaining[:3-len(reps)]);reps.sort()
 return {'kind':SPAN_KIND,'start':start,'end':end,'chapter':chapter,'repSteps':reps},bounds,shape_first,first_rotated

def _span_schedule(spec,group,shape_first,first_rotated):
 steps=spec['steps'];start,end=group['start'],group['end'];reps=group['repSteps']
 important={start:'chapter span entry'}
 if first_rotated is not None:important.setdefault(first_rotated,'first rotated primitive')
 for i in shape_first.values():important.setdefault(i,'first primitive shape')
 seen=set()
 for i in range(start,end+1):
  key=json.dumps(steps[i-1]['params'].get('material'),sort_keys=True)
  if key not in seen:seen.add(key);important.setdefault(i,'first material variant')
  if i==end or steps[i-1]['provenance']['batch']!=steps[i]['provenance']['batch']:important.setdefault(i,'batch completion')
 rows=[]
 for i in range(start,end+1):
  hold=20 if i==reps[0] else 18 if i in reps else 10 if i in important else 3
  for j in range(hold):
   rows.append({'frame':len(rows),'sourceStep':i,'mode':'complete' if i==end else 'focus' if i in important else 'growth',
                'representative':i in important,'why':important.get(i,'geometry growth')})
 return rows

def _semantic_schedule(spec,group,bounds,shape_first,first_rotated,fps,*,doc=None,binary=None,allow_ring=False):
 # Existing native receipt/parameter policies supply conservative repeated
 # candidates. Spatial teaching claims additionally need original GLB bounds.
 from arachne_native_batch_nav import native_batch_navigation,observation_rates
 from arachne_director_semantics import compact
 steps=spec['steps'];start,end=group['start'],group['end']
 facts=derive(spec);navigation=native_batch_navigation(spec);rates=observation_rates(spec,navigation)
 important={start:'chapter entry',end:'chapter completion'}
 fast=set();unproven=set();chosen=[]
 for i in shape_first.values():important.setdefault(i,'first primitive shape')
 if first_rotated is not None:important.setdefault(first_rotated,'first rotated primitive')
 def group_facts(ids,reps):
  ids=sorted(ids);fast.update(ids)
  important.setdefault(ids[0],'first repeated member');important.setdefault(ids[-1],'repeat group completion')
  seen=set()
  for i in ids:
   mat=compact(steps[i-1]['params'].get('material'))
   if mat not in seen:seen.add(mat);important.setdefault(i,'first family material variant')
  for axis in range(3):
   for fn in (min,max):important.setdefault(fn(ids,key=lambda i:steps[i-1]['params']['size'][axis]),'family dimension extreme')
  for i in reps:important[i]='verified layout representative';chosen.append(i)
 def footprint(ids):
  for i in ids:
   p=steps[i-1]['params']
   if p.get('shape')!='cube' or any(p.get('rotation',[])):return False
   expected=[x-y/2 for x,y in zip(p['position'],p['size'])]+[x+y/2 for x,y in zip(p['position'],p['size'])]
   if any(abs(a-b)>1e-5 for a,b in zip(list(bounds[i][0])+list(bounds[i][1]),expected)):return False
  return True
 layouts=[];grids=[];rejected=[]
 for g in facts['groups']:
  if start<=g['start']<=g['end']<=end:
   ids=list(range(g['start'],g['end']+1))
   if footprint(ids):layouts.append(g);group_facts(ids,g['layout']['repSteps'])
   else:unproven.update(ids);rejected.append({'kind':'axial-layout','steps':ids,'reason':'world bounds differ from numeric footprint'})
 for g in facts['exactGrids']:
  ids=g['steps']
  if ids and start<=min(ids)<=max(ids)<=end:
   if not footprint(ids):unproven.update(ids);rejected.append({'kind':'grid','steps':ids,'reason':'world bounds differ from numeric footprint'});continue
   # For equal tiling, protect first member, the end of its spatial row and
   # first member in a different row; separate from historical command claims.
   ax='XYZ'.index(g['axes'][0]);value=steps[ids[0]-1]['params']['position'][ax]
   first_row=[i for i in ids if abs(steps[i-1]['params']['position'][ax]-value)<=1e-6]
   other=next((i for i in ids if i not in first_row),None)
   reps=sorted({ids[0],first_row[-1],*([other] if other is not None else [])})
   grids.append(g);group_facts(ids,reps)
 seen=set()
 for i in range(start,end+1):
  st=steps[i-1];p=st['params'];mat=compact(p.get('material'));b=st['provenance']['batch']
  if mat not in seen:seen.add(mat);important.setdefault(i,'first chapter material variant')
  if i==start or steps[i-2]['provenance']['batch']!=b:important.setdefault(i,'batch entry')
  if i==end or steps[i]['provenance']['batch']!=b:important.setdefault(i,'batch completion')
  if doc is None and rates[i-1]==4:fast.add(i)
 if doc is not None:
  from arachne_director_semantics import primitive_templates
  templates=primitive_templates(spec,doc,binary,start,end,exclude=fast|unproven,allow_ring=allow_ring) if navigation else [] # Spatially verified layout already owns these states.
  for g in templates:
   fast.update(g['steps'])
   for i in g['protectedSteps']:important.setdefault(i,'family construction representative')
  group['primitiveTemplates']=templates
 # Failed spatial proof vetoes all fallback acceleration, even if a weaker
 # same-batch numeric pattern otherwise qualifies.
 fast.difference_update(unproven)
 reps=sorted(set(chosen))[:3] or group['repSteps']
 for i in reps:important.setdefault(i,'detail representative')
 group.update(repSteps=reps,layoutGroups=layouts,exactGrids=grids,rejectedLayouts=rejected,repeatedSteps=sorted(fast.difference(important)))
 rows=[]
 for i in range(start,end+1):
  accelerate=i in fast and i not in important
  # The existing popup transition requires a sufficiently long detail hold.
  hold=max(2,math.ceil(fps/6)) if accelerate else (max(18,math.ceil(1.5*fps)) if i in reps or i in (start,end) else fps)
  why=important.get(i,'verified repeated parameter pattern' if accelerate else 'unclassified operation: preserve')
  for _ in range(hold):
   rows.append({'frame':len(rows),'sourceStep':i,'mode':'complete' if i==end else 'growth' if accelerate else 'focus','representative':not accelerate,'why':why})
 return rows

# Authored camera cut for the registered N19 bookcase. The rear-wall orbit
# looks through the side uprights after the construction turns 90 degrees.
# Bind this pose to the actual geometry, never to a step number alone.
N19_BOOKSHOP_GLB='4a7c0ff16f8fa8d631dc58e821b1298fcf30fad02f03ee39eea55c5d5a26edcc'
N20_CLOCKSHOP_GLB='9193f0670a84a8672f22afafcba1edc27dd8d3e5b62095b15d115fd6b3576414'

# The short opening chapters already frame their subjects. Retain the wide
# camera even on ordinary steps that need a pixel-centred hit (notably 254).
# The other steps have their own verified second-camera detail sequence.
N20_RAIL_SPANS={(332,396),(718,844),(1154,1195)}
N19_TEACHING_RANGES={(179,181):(180,181),(253,254):(254,254),(584,586):(585,585)}

CHECKOUT_V1={'policy':'n19-checkout-v1','start':654,'end':742,'fullframeTeachingSteps':[654],
               'enclosedParts':[{'step':659,'container':658,'label':'黄铜前缘 · 台面内藏','contact':'interior'},
                                {'step':660,'container':658,'label':'黄铜侧缘 · 台面内藏','contact':'interior'}]}

CHECKOUT_VIEW={**deepcopy(CHECKOUT_V1),'policy':'n19-checkout-v2',
               'fullframeClose':{'step':654,'eye':[.9687,2.7145,.0882]}}

RUG_VIEW={'policy':'n19-rug-plant-stool-v1','start':743,'end':829,'cameraStart':744,
          'enclosedParts':[{'step':746,'container':743,'label':'地毯内纹 · 底布齐平','contact':'flush'}]}

CLOCK_CASE_VIEW={'policy':'n20-clock-case-v1','start':939,'end':971,
                 'enclosedParts':[{'step':964,'container':962,'label':'左黄铜冠托 · 圆顶内藏','contact':'interior'},
                                  {'step':966,'container':962,'label':'右黄铜冠托 · 圆顶内藏','contact':'interior'}]}

def _registered_chapter_view(proof,start,end,center):
 """Return a cut only for its original mesh and complete semantic chapter."""
 key=(proof.get('scene'),proof['glbSha256'],start,end)
 if key[:2]==('n19',N19_BOOKSHOP_GLB) and (start,end) in ((8,105),(182,252)):
  return ({'policy':'n19-original-pixels-v1','start':start,'end':end},[],
          'registered pixel-center anchors with original cameras and schedule')
 if key==('n19',N19_BOOKSHOP_GLB,654,742):
  return (deepcopy(CHECKOUT_VIEW),
          [(686,[2.98,2.33,-3.86],[1.88,0.64,-1.18]),
           (696,[1.14,1.32,1.24],[1.78,0.54,-1.16]),
           (699,[1.55,1.85,-2.26],[2.06,1.19,-1.08]),
           (702,[1.71,1.63,0.04],[2.06,1.29,-0.98]),
           (737,[1.83,2.24,-2.66],[1.66,1.16,-1.22]),
           (742,[1.55,1.16,-2.13],[2.35,1.29,-1.31])],
          'registered checkout cabinet, drawers, displays, counter and lamp shots with full native prefix')
 if key==('n19',N19_BOOKSHOP_GLB,743,829):
  return (deepcopy(RUG_VIEW),
          [(778,[0.31,2.45,0.24],[0.02,0.015,1.05]),
           (822,[0.11,1.55,2.06],[2.47,0.7,0.18]),
           (829,[1.21,0.45,0.85],[1.78,0.3,-0.42])],
          'registered rug, plant and stool shots with full native prefix')
 if key==('n19',N19_BOOKSHOP_GLB,587,653):
  # The liquid is enclosed by the cup. Keep the cup shot through that step.
  return ({'policy':'n19-reading-corner-v1','start':start,'end':end,
           'ranges':[[587,641],[643,653]],'enclosed':{'step':642,'container':640}},
          [(593,[0.62,0.18,-0.55],[0.02,0.18,1.69]),
           (598,[0.02,0.52,-0.24],[0.02,0.51,1.625]),
           (613,[1.45,1.2,-0.6],[0.02,0.55,1.69]),
           (619,[1.65,0.88,-0.12],[1.04,0.33,1]),
           (643,[1.44,1.55,0.57],[1.05,0.65,1]),
           (651,[2.38,1.46,-1.85],[1.12,1,1.5]),
           (653,[1.53,1.2,0.68],[1.04,1.8,1.51])],
          'registered reading corner cuts with full native prefix')
 if key==('n19',N19_BOOKSHOP_GLB,106,178):
  # The opening is transparent but the frame fills the entire card rail.
  return ({'policy':'n19-window-rail-v1','start':start,'end':end},[],
          'registered window rail with original cameras and schedule')
 if key[:2]==('n19',N19_BOOKSHOP_GLB) and (start,end) in N19_TEACHING_RANGES:
  cut={'policy':'n19-dense-teaching-v1','start':start,'end':end,'ranges':[list(N19_TEACHING_RANGES[start,end])]}
  if start==584:cut['fullframeTeachingSteps']=[584]
  return (cut,[],'registered bookshop teaching rail with original cameras and schedule')
 if key==('n19',N19_BOOKSHOP_GLB,255,544):
  return ({'policy':'n19-side-bookcase-v2','start':start,'cameraStart':421,'end':end},
          [(end,[1.55,2.5,1.75],[-2.5,1.36,.2])],'registered side-bookcase cut with full native prefix')
 if key==('n19',N19_BOOKSHOP_GLB,545,583):
  return ({'policy':'n19-trial-table-v1','start':545,'end':583,'ranges':[[545,561],[583,583]]},
          [(end,[-2.57,.226,-3.57],center)],'registered trial-table cut for local states 545–561 and 583; original intervening states')
 if key[:2]==('n20',N20_CLOCKSHOP_GLB) and (start,end) in N20_RAIL_SPANS:
  # Retain all original cameras. Check the completed chapter at pixel centers.
  # The legacy vertex ray also misses the stool at 386.
  ranges=[[386,386],[end,end]] if start==332 else [[end,end]]
  return ({'policy':'n20-dense-teaching-v1','start':start,'end':end,'ranges':ranges},[],
          'registered clockshop teaching rail with original cameras and schedule')
 if key==('n20',N20_CLOCKSHOP_GLB,397,417):
  return ({'policy':'n20-lamp-underside-v1','start':397,'end':417,'ranges':[[416,417]]},
          [(417,[.4,1.01,-.23],[.13,1.26,1.06])],
          'registered lamp underside cut for local states 416–417; original preceding states and schedule')
 if key==('n20',N20_CLOCKSHOP_GLB,939,971):
  return (deepcopy(CLOCK_CASE_VIEW),[],
          'original clock case cameras with pixel-center locators and two concealed crown supports')
 if key==('n20',N20_CLOCKSHOP_GLB,972,1051):
  # Keep the establishing shot through the repeated marks. Move in for the
  # final numeral and hands, then pull back for the pendulum and chains.
  # Verify the wide shot too. The v3 ring schedule changes the orbit sample
  # at the narrow VI stroke, where rounding a vertex hits the dial behind it.
  return ({'policy':'n20-clock-dial-weights-v2','start':start,'cameraStart':1011,'end':end},
          [(1018,[2.5,2.6,-1.5],[2.55,2.407,1.38]),(end,[2.5,2.05,-2.55],[2.35,1.41,1.7])],
          'registered clock dial and counterweight cuts with full native prefix')

def dense_chapter_view(cut):
 return bool(cut and cut.get('policy') in ('n19-checkout-v1','n19-checkout-v2','n19-rug-plant-stool-v1','n19-reading-corner-v1','n19-window-rail-v1','n19-trial-table-v1','n19-dense-teaching-v1','n20-dense-teaching-v1','n20-lamp-underside-v1'))

def chapter_view_step(cut,step):
 return bool(cut and cut['start']<=step<=cut['end'] and
             all(p['step']!=step for p in cut.get('enclosedParts',())) and
             ('ranges' not in cut or any(a<=step<=b for a,b in cut['ranges'])))

def make_span(spec,glb,proof,start,end,fps=12,*,visibility_close=False,visibility_auto=False,semantic_policy=None,chapter_view=True,anchor_policy=None):
 """Fit a short original chapter with actual transformed GLB POSITION extrema.
 The preceding source prefix remains visible; chapter-local framing need not
 show every prior part. Native raycast/readback remain authoritative.
 """
 from arachne_glb_bounds import verified_document
 if visibility_close and visibility_auto:raise ValueError('visibility policies are mutually exclusive')
 if semantic_policy not in (None,*SEMANTIC_POLICIES):raise ValueError('unknown chapter semantic policy')
 if anchor_policy is not None and (anchor_policy!=EXACT_PIXEL_POLICY or semantic_policy!=SEMANTIC_POLICY or visibility_close or visibility_auto):
  raise ValueError('exact pixel anchor policy requires current semantic chapter without a visibility-close override')
 if type(fps) is not int or not 0<fps<=24 or 24%fps:raise ValueError('capture fps must divide 24')
 if not isinstance(proof,dict):raise ValueError('span requires verified original GLB proof')
 doc,binary=verified_document(glb,proof)
 group,bounds,first_shapes,first_rotated=_verified_span(spec,doc,binary,start,end,semantic=semantic_policy in SEMANTIC_POLICIES)
 scheduled=_semantic_schedule(spec,group,bounds,first_shapes,first_rotated,fps,doc=doc if semantic_policy in (SEMANTIC_POLICY_V2,SEMANTIC_POLICY) else None,binary=binary,allow_ring=semantic_policy==SEMANTIC_POLICY) if semantic_policy in SEMANTIC_POLICIES else _span_schedule(spec,group,first_shapes,first_rotated)
 overall=[[min(b[0][k] for b in bounds.values()) for k in range(3)],
          [max(b[1][k] for b in bounds.values()) for k in range(3)]]
 center=_mul(_add(*overall),.5);corners=_corners(overall)
 original=spec['renderCamera'];y=[0.,1.,0.]
 if original.get('projection')!='perspective' or original.get('up')!=y:
  raise ValueError('mixed chapter camera requires registered perspective Y-up source')
 origin=_sub(original['eye'],original['target']);horizontal=_unit([origin[0],0.,origin[2]])
 elevation=max(math.atan2(origin[1],math.hypot(origin[0],origin[2])),math.radians(32))
 if elevation>=math.radians(89):raise ValueError('unsupported near-vertical registered camera')
 direction=[math.cos(elevation)*horizontal[0],math.sin(elevation),math.cos(elevation)*horizontal[2]]
 fov=math.radians(original['fov']);aspect=16/9
 if not math.isfinite(fov) or not .09<fov<2.1:raise ValueError('invalid registered fov')
 tan=math.tan(fov/2)
 def orbit(theta):
  c,s=math.cos(theta),math.sin(theta);x,yy,z=direction
  return [c*x+s*z,yy,-s*x+c*z]
 def axes(back):
  forward=_mul(back,-1);right=_unit(_cross(forward,y));up=_cross(right,forward)
  return forward,right,up
 def project(points,eye,back):
  forward,right,up=axes(back);rows=[]
  for p in points:
   v=_sub(p,eye);z=_dot(v,forward)
   if not math.isfinite(z) or z<=0:raise ValueError('span target behind camera')
   rows.append([_dot(v,right)/(z*tan*aspect),_dot(v,up)/(z*tan)])
  return rows
 total=len(scheduled);angles=[math.radians(12)*r['frame']/max(1,total-1) for r in scheduled]
 # Exact perspective frustum fit at all planned orbit orientations, with a
 # moderate chapter framing cushion to retain distinct closeview magnification.
 distance=.25
 for theta in angles:
  back=orbit(theta);_,right,up=axes(back)
  for p in corners:
   q=_sub(p,center)
   distance=max(distance,_dot(q,back)+max(abs(_dot(q,right))/(aspect*tan*.81),abs(_dot(q,up))/(tan*.81),.04))
 distance*=1.05*1.08
 rows=[]
 for r,theta in zip(scheduled,angles):
  i=r['sourceStep'];back=orbit(theta);eye=_add(center,_mul(back,distance))
  if max(abs(x) for q in project(corners,eye,back) for x in q)>.81:raise ValueError('chapter outside fitted safe frame')
  if max(abs(x) for q in project(_corners(bounds[i]),eye,back) for x in q)>.95:raise ValueError('span target outside safe frame')
  focal=_mul(_add(*bounds[i]),.5)
  rows.append({**r,'screenCenterCandidate':project([focal],eye,back)[0],
               'camera':{**original,'target':center.copy(),'eye':eye},'yawDegrees':math.degrees(theta),'distance':distance})
 plan={'fps':fps,'frames':rows,'sourceGroup':group,'durationSeconds':total/fps,'sourceCamera':original,
       'sourceStart':start,'sourceStepCount':end-start+1,'prebuiltContextCount':start-1,'glbSha256':proof['glbSha256'],
       'scope':'verified chapter-local native GLB view; prior built prefix retained; original operations unchanged'}
 if semantic_policy is not None:plan['semanticPolicy']=semantic_policy
 if anchor_policy is not None:plan['anchorPolicy']=anchor_policy
 view=(_registered_chapter_view(proof,start,end,center)
       if chapter_view and semantic_policy in (SEMANTIC_POLICY_V2,SEMANTIC_POLICY) and not (visibility_close or visibility_auto) else None)
 if view:
  # Reproject every selected state, including growth frames, without rescheduling.
  cut,shots,description=view
  poses={}
  for i in range(cut['start'],cut['end']+1):
   if not shots or i<cut.get('cameraStart',cut['start']) or not (chapter_view_step(cut,i) or i==cut.get('enclosed',{}).get('step')
        or any(p['step']==i for p in cut.get('enclosedParts',()))):continue
   eye,target=next((e,t) for last,e,t in shots if i<=last)
   delta=_sub(eye,target);back=_unit(delta)
   yaw=math.degrees(math.atan2(delta[0],delta[2])-math.atan2(origin[0],origin[2]))
   if max(abs(x) for q in project(_corners(bounds[i]),eye,back) for x in q)>.81:
    raise ValueError('chapter view outside fitted safe frame')
   poses[i]=(eye,target,back,yaw,math.hypot(*delta))
  for r in rows:
   i=r['sourceStep']
   if i not in poses:continue
   eye,target,back,yaw,distance=poses[i]
   focal=_mul(_add(*bounds[i]),.5)
   r.update(camera={**original,'eye':eye.copy(),'target':target.copy()},
            screenCenterCandidate=project([focal],eye,back)[0],yawDegrees=yaw,distance=distance)
  plan['chapterView']=cut
  plan['scope']+='; '+description
 if visibility_close or visibility_auto:
  from arachne_visibility_proof import source_meshes,choose_terminal_close,choose_first_blocked_pair
  selector=choose_first_blocked_pair if visibility_auto else choose_terminal_close
  close=selector(plan,source_meshes(doc,binary,spec['steps'],end))
  shared=close['camera'];back=_unit(_sub(shared['eye'],shared['target']))
  registered_yaw=math.degrees(math.atan2(origin[0],origin[2]))
  relative_yaw=(close['yawDegrees']-registered_yaw+180)%360-180
  for r in rows:
   i=r['sourceStep']
   if i not in close['steps']:continue
   focal=_mul(_add(*bounds[i]),.5)
   # Intentional hard cut at the first target. Both states retain identical
   # camera and exact source prefixes, not a continuous flying trajectory.
   r.update(mode='visibility-close',why='occluded neighboring parts: independent view' if visibility_auto else 'occluded terminal part: independent view',
            camera=shared.copy(),screenCenterCandidate=project([focal],shared['eye'],back)[0],
            yawDegrees=relative_yaw,distance=close['distance'])
  plan['visibilityClose']=close
  plan['scope']+=('; independent neighboring close shot chosen from original GLB first-hit candidates; native runtime visibility required' if visibility_auto else '; independent terminal close shot chosen from original GLB first-hit candidates; native runtime visibility required')
 return plan

def _verify_span_plan(spec,plan,glb,proof):
 if glb is None or proof is None:raise ValueError('span requires verified original GLB and source proof')
 start=plan.get('sourceStart');count=plan.get('sourceStepCount')
 if type(start) is not int or type(count) is not int:raise ValueError('invalid span range')
 visibility='visibilityClose' in plan
 cfg=plan.get('visibilityClose')
 if visibility and not isinstance(cfg,dict):raise ValueError('invalid visibility close evidence')
 auto=bool(visibility and cfg.get('policy')=='first-blocked-pair-v1')
 if visibility and 'policy' in cfg and not auto:raise ValueError('unknown visibility policy')
 # Old, uncut V2 plans still have to reproduce their original orbit exactly.
 # Current plans opt in explicitly; archive plans without the policy retain their old proof.
 if 'anchorPolicy' in plan and plan['anchorPolicy']!=EXACT_PIXEL_POLICY:
  raise ValueError('unknown chapter anchor policy')
 expected=make_span(spec,glb,proof,start,start+count-1,plan['fps'],visibility_close=visibility and not auto,visibility_auto=auto,semantic_policy=plan.get('semanticPolicy'),chapter_view='chapterView' in plan,anchor_policy=plan.get('anchorPolicy'))
 fields=('fps','sourceGroup','durationSeconds','sourceCamera','sourceStart','sourceStepCount','prebuiltContextCount','glbSha256','scope')
 if any(plan.get(k)!=expected[k] for k in fields):raise ValueError('span range or evidence mismatch')
 if len(plan.get('frames',[]))!=len(expected['frames']):raise ValueError('span frame schedule mismatch')
 def close(a,b):return type(a) in (int,float) and math.isfinite(a) and abs(a-b)<=1e-8
 def vec(a,b):return isinstance(a,list) and len(a)==len(b) and all(close(x,y) for x,y in zip(a,b))
 def evidence_equal(a,b):
  # All discrete counts/IDs remain exact, while independent platform floating
  # point camera/projected coordinates may differ at tiny roundoff scale.
  if type(b) is float:return close(a,b)
  if type(b) is dict:return type(a) is dict and a.keys()==b.keys() and all(evidence_equal(a[k],b[k]) for k in b)
  if type(b) is list:return type(a) is list and len(a)==len(b) and all(evidence_equal(x,y) for x,y in zip(a,b))
  return type(a) is type(b) and a==b
 if 'visibilityClose' in expected and not evidence_equal(plan.get('visibilityClose'),expected['visibilityClose']):
  raise ValueError('terminal close visibility evidence mismatch')
 # These archived plans proved only the later camera cut. Both versions
 # share identical camera rows. Never upgrade old pixel evidence implicitly.
 archived_views={
  'n19-checkout-v2':CHECKOUT_V1,
  'n19-side-bookcase-v2':{'policy':'n19-side-bookcase-v1','start':421,'end':544},
  'n20-clock-dial-weights-v2':{'policy':'n20-clock-dial-weights-v1','start':1011,'end':1051},
 }
 archived=archived_views.get(expected.get('chapterView',{}).get('policy'))
 if archived and evidence_equal(plan.get('chapterView'),archived):
  expected['chapterView']=archived
 if 'chapterView' in plan and ('chapterView' not in expected or not evidence_equal(plan['chapterView'],expected['chapterView'])):
  raise ValueError('chapter view evidence mismatch')
 for a,b in zip(plan['frames'],expected['frames']):
  if any(a.get(k)!=b[k] for k in ('frame','sourceStep','mode','representative','why')):raise ValueError('span teaching schedule mismatch')
  if not all(close(a.get(k),b[k]) for k in ('distance','yawDegrees')):raise ValueError('span camera scalar mismatch')
  if not vec(a.get('screenCenterCandidate'),b['screenCenterCandidate']):raise ValueError('span projected target mismatch')
  ac,bc=a.get('camera',{}),b['camera']
  if ac.keys()!=bc.keys():raise ValueError('span camera fields mismatch')
  for k in bc:
   if k in ('eye','target','up'):
    if not vec(ac[k],bc[k]):raise ValueError('span camera vector mismatch')
   elif ac[k]!=bc[k]:raise ValueError('span camera metadata mismatch')
 return expected['frames']

LAYOUT_PREFIX='verified-first-chapter-layout-v1'

def make_layout_prefix(spec,glb,proof,fps=12,*,anchor_policy=None):
 # Retain the proven numeric schedule, but permit it in the current renderer
 # only when the entire first archived chapter is the exact native prefix.
 from arachne_glb_bounds import verified_document,step_world_bounds
 if anchor_policy not in (None,EXACT_PIXEL_POLICY):raise ValueError('unknown layout anchor policy')
 if spec.get('schema')!='arachne-full-derived-v1' or not isinstance(proof,dict):
  raise ValueError('layout prefix requires verified original source')
 if type(fps) is not int or fps<1 or 24%fps:raise ValueError('capture fps must divide 24')
 chapters=spec['chapters'];steps=spec['steps']
 if len(chapters)<2 or chapters[0].get('endPartCount')!=0 or chapters[1].get('index')!=1:
  raise ValueError('layout prefix requires first original chapter')
 end=chapters[1]['endPartCount']
 if type(end) is not int or not 1<=end<len(steps) or chapters[1]['partCount']!=end or [i+1 for i,r in enumerate(steps) if r['chapter']==1]!=list(range(1,end+1)):
  raise ValueError('layout prefix must exactly cover first archived chapter')
 groups=[g for g in derive(spec)['groups'] if g['chapter']==1 and g['end']==end]
 if len(groups)!=1:raise ValueError('no unique layout ending at first chapter boundary')
 doc,binary=verified_document(glb,proof)
 for step in steps[:end]:
  lo,hi=step_world_bounds(doc,binary,step);p=step['params']
  expected=[x-y/2 for x,y in zip(p['position'],p['size'])]+[x+y/2 for x,y in zip(p['position'],p['size'])]
  if any(abs(a-b)>1e-5 for a,b in zip(lo+hi,expected)):
   raise ValueError('numeric layout differs from actual GLB world bounds')
 plan=make(spec,groups[0],fps)
 plan.update(layoutPrefix=LAYOUT_PREFIX,sourceStart=1,prebuiltContextCount=0,glbSha256=proof['glbSha256'])
 if anchor_policy is not None:plan['anchorPolicy']=anchor_policy
 return plan

def _verify_layout_prefix(spec,plan,glb,proof):
 if plan.get('layoutPrefix')!=LAYOUT_PREFIX or glb is None or proof is None:
  raise ValueError('layout prefix requires original GLB and proof')
 if 'anchorPolicy' in plan and plan['anchorPolicy']!=EXACT_PIXEL_POLICY:raise ValueError('unknown layout anchor policy')
 expected=make_layout_prefix(spec,glb,proof,plan['fps'],anchor_policy=plan.get('anchorPolicy'))
 def equal(a,b):
  if type(b) is float:return type(a) in (int,float) and math.isfinite(a) and abs(a-b)<1e-8
  if type(b) is dict:return type(a) is dict and a.keys()==b.keys() and all(equal(a[k],b[k]) for k in b)
  if type(b) is list:return type(a) is list and len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
  return type(a) is type(b) and a==b
 supplied={k:v for k,v in plan.items() if k!='stepsSha256'}
 if not equal(supplied,expected):raise ValueError('layout prefix camera/schedule/source evidence mismatch')
 return expected['frames']


def verify_teaching_plan(spec,plan,glb=None,proof=None):
 """Reject unsupported teaching claims even if geometry/video hashes match.
 No comparison of platform-dependent floating point camera coordinates.
 """
 if 'anchorPolicy' in plan and 'layoutPrefix' not in plan and plan.get('sourceGroup',{}).get('kind')!=SPAN_KIND:
  raise ValueError('anchor policy requires a verified semantic chapter span')
 if 'chapterView' in plan and ('layoutPrefix' in plan or plan.get('sourceGroup',{}).get('kind')!=SPAN_KIND):
  raise ValueError('chapter view requires a verified chapter span')
 if 'layoutPrefix' in plan:return _verify_layout_prefix(spec,plan,glb,proof)
 if plan.get('sourceGroup',{}).get('kind')==SPAN_KIND:
  return _verify_span_plan(spec,plan,glb,proof)
 if 'visibilityClose' in plan:raise ValueError('terminal visibility close requires a verified chapter span')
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


def write_or_verify_chapters(spec,glb,proof,source_sha,out,*,verify=False):
 out=Path(out);steps=spec['steps'];entries=[];cursor=0;fps=12
 if not isinstance(source_sha,str) or len(source_sha)!=64 or any(c not in '0123456789abcdef' for c in source_sha) or proof.get('stepsSha256')!=source_sha:
  raise ValueError('chapter index requires original source steps digest')
 if not verify:out.mkdir(parents=True,exist_ok=False)
 if out.is_symlink() or not out.is_dir():raise ValueError('invalid chapter plan directory')
 for ordinal,c in enumerate(spec['chapters']):
  if c['index']!=ordinal:raise ValueError('invalid chapter chronology')
  end=c['endPartCount']
  if ordinal==0:
   if end!=0 or c['partCount']!=0:raise ValueError('invalid empty chapter')
   continue
  start=cursor+1
  if type(end) is not int or not start<=end<=len(steps) or c['partCount']!=end-cursor:raise ValueError('chapter coverage mismatch')
  # The validated V8 layout-prefix sequence is retained when it applies;
  # no generic shortcut replaces its distinct camera phases or detail holds.
  prefix=None;first_layout_reason=None
  if start==1:
   applicable=[g for g in derive(spec)['groups'] if g['chapter']==1 and g['end']==end]
   if end==len(steps):
    first_layout_reason='whole-course first chapter; use verified chapter plan'
   elif len(applicable)!=1:
    first_layout_reason='no unique numeric layout ending at first chapter boundary'
   else:
    # An applicable proven route becomes a requirement: a GLB mismatch
    # or bad source proof is an error, not permission to degrade silently.
    prefix=make_layout_prefix(spec,glb,proof,fps,anchor_policy=None if verify else EXACT_PIXEL_POLICY)
  name=f'chapter-{start:06d}-{end:06d}.json';path=out/name
  if verify:
   if path.is_symlink() or not path.is_file():raise ValueError('missing chapter plan')
   plan=json.loads(path.read_text(encoding='utf-8'))
   if (plan.get('stepsSha256')!=source_sha or plan.get('sourceStart')!=start or
       plan.get('sourceStepCount')!=end-start+1 or plan.get('fps')!=fps):raise ValueError('chapter index plan binding mismatch')
   if prefix is not None:
    if plan.get('layoutPrefix')!=LAYOUT_PREFIX:raise ValueError('proven first layout prefix bypassed')
   elif plan.get('semanticPolicy') not in SEMANTIC_POLICIES:raise ValueError('chapter semantic policy missing')
   verify_teaching_plan(spec,plan,glb=glb,proof=proof)
  else:
   plan=prefix if prefix is not None else make_span(spec,glb,proof,start,end,fps,semantic_policy=SEMANTIC_POLICY,anchor_policy=EXACT_PIXEL_POLICY)
   plan['stepsSha256']=source_sha
   path.write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  entry={'kind':'director','chapter':ordinal,'start':start,'end':end,'planFile':name,'planSha256':hashlib.sha256(path.read_bytes()).hexdigest(),'encodedFrameCount':len(plan['frames'])*24//fps,'policy':LAYOUT_PREFIX if prefix is not None else plan['semanticPolicy']}
  if first_layout_reason is not None:entry['firstLayoutNotApplicable']=first_layout_reason
  entries.append(entry)
  cursor=end
 if cursor!=len(steps):raise ValueError('incomplete native chapter coverage')
 annex=spec.get('glassAnnex')
 if proof.get('glassAnnex',False) is not bool(annex):raise ValueError('material annex differs from original source proof')
 total=cursor+int(bool(annex))
 if annex:
  if annex.get('kind')!='material-transform-not-native-part-add' or annex.get('chapter')!=len(spec['chapters']):raise ValueError('invalid source material annex')
  entries.append({'kind':'fixed-native-material-annex','chapter':len(spec['chapters']),'start':total,'end':total,'planFile':None,'planSha256':None,'encodedFrameCount':24})
 index={'schema':'arachne-native-chapter-index-v1','sourceStepsSha256':source_sha,'glbSha256':proof['glbSha256'],'sourceTotalSteps':total,'entries':entries,'complete':False}
 path=out/'chapter-index.json'
 if verify:
  if path.is_symlink() or json.loads(path.read_text(encoding='utf-8'))!=index:raise ValueError('chapter index tampered')
 else:path.write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 return index


if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('steps',type=Path);parser.add_argument('output',type=Path)
 parser.add_argument('--span-start',type=int);parser.add_argument('--span-end',type=int)
 parser.add_argument('--layout-prefix',action='store_true')
 parser.add_argument('--semantic-span',action='store_true',help='conservative all-source-state semantic chapter schedule')
 parser.add_argument('--all-chapters',action='store_true',help='write verified source-bound chapter plans and index to output directory')
 parser.add_argument('--verify-existing',action='store_true')
 visibility=parser.add_mutually_exclusive_group()
 visibility.add_argument('--visibility-close',action='store_true',help='opt-in verified terminal shared close shot for a chapter span')
 visibility.add_argument('--visibility-auto',action='store_true',help='opt-in first blocked consecutive representative pair shared close shot')
 args=parser.parse_args();p=args.steps;d=json.loads(p.read_text(encoding='utf-8'));source_sha=hashlib.sha256(p.read_bytes()).hexdigest()
 if (args.span_start is None)!=(args.span_end is None):parser.error('both --span-start and --span-end are required')
 if (args.visibility_close or args.visibility_auto or args.semantic_span) and args.span_start is None:parser.error('visibility or semantic span mode requires an exact chapter span')
 if args.all_chapters and (args.span_start is not None or args.layout_prefix or args.verify_existing):parser.error('all chapters cannot be combined with other plan modes')
 if args.verify_existing or args.layout_prefix or args.all_chapters:
  if args.span_start is not None or args.visibility_close or args.visibility_auto:parser.error('layout prefix/verification cannot be mixed with span creation')
  proof=json.loads((p.parent/'proof.json').read_text(encoding='utf-8'))
  if proof.get('stepsSha256')!=source_sha:raise ValueError('steps differ from verified source')
  glb=(p.parent/'model.glb').read_bytes()
  if args.all_chapters or (args.verify_existing and args.output.is_dir()):
   index=write_or_verify_chapters(d,glb,proof,source_sha,args.output,verify=args.verify_existing)
   print('verified chapter index',len(index['entries']),'segments',index['sourceTotalSteps'],'source states');sys.exit(0)
  if args.verify_existing:
   if args.output.is_symlink():raise ValueError('symbolic plan path')
   plan=json.loads(args.output.read_text(encoding='utf-8'))
   if plan.get('stepsSha256')!=source_sha or not (plan.get('layoutPrefix')==LAYOUT_PREFIX or plan.get('sourceGroup',{}).get('kind')==SPAN_KIND):raise ValueError('verified chapter plan marker/source missing')
   verify_teaching_plan(d,plan,glb=glb,proof=proof);print('verified exact chapter plan');sys.exit(0)
  plan=make_layout_prefix(d,glb,proof,anchor_policy=EXACT_PIXEL_POLICY)
 elif args.span_start is not None:
  proof=json.loads((p.parent/'proof.json').read_text(encoding='utf-8'))
  if proof.get('stepsSha256')!=source_sha:raise ValueError('span steps differ from verified source')
  plan=make_span(d,(p.parent/'model.glb').read_bytes(),proof,args.span_start,args.span_end,visibility_close=args.visibility_close,visibility_auto=args.visibility_auto,semantic_policy=SEMANTIC_POLICY if args.semantic_span else None,anchor_policy=EXACT_PIXEL_POLICY if args.semantic_span and not (args.visibility_close or args.visibility_auto) else None)
 else:
  g=derive(d)['groups'][0];plan=make(d,g)
 plan['stepsSha256']=source_sha
 args.output.write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 pairs=list(zip(plan['frames'],plan['frames'][1:]))
 if 'visibilityClose' in plan:
  cuts=[b['frame'] for a,b in pairs if (a['mode']=='visibility-close')!=(b['mode']=='visibility-close')]
  continuous=[abs(b['yawDegrees']-a['yawDegrees'])*plan['fps'] for a,b in pairs if b['frame'] not in cuts]
  print('frames',len(plan['frames']),'duration',plan['durationSeconds'],'steps',len({r['sourceStep'] for r in plan['frames']}),'max continuous yaw velocity',max(continuous,default=0),'editorial hard cuts at capture frames',cuts)
 else:
  print('frames',len(plan['frames']),'duration',plan['durationSeconds'],'steps',len({r['sourceStep'] for r in plan['frames']}),'max yaw velocity',max(abs(b['yawDegrees']-a['yawDegrees'])*plan['fps'] for a,b in pairs))
