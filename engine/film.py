from lesson_ir import snapshot
import overlay
from scene import *
import gpu
from camera_track import ViewHistory, run_track
from cage_motion import nearest_cage_motion
from cage_surface import closest_cage_surface
from PIL import Image,ImageDraw
import theme
from math import *
from bisect import bisect_right
from collections import OrderedDict
import numpy as np,functools,os,subprocess,perf
meshes,snaps=json.loads((out/'mesh.json').read_text(encoding='utf8'))
perf.inc('snapshot.file_parse')
meshes={k:np.asarray(v) for k,v in meshes.items()}
mats=[m['color'] for m in L.get('materials',[])]
      
_camera_events=[];_camera_blends=[]
for _i,(_st,_b) in enumerate(zip(S,starts)):
    if not _st['view']:continue
    _room=(starts[_i+1]-_b)*.6 if _i+1<len(starts) else 1.
    _camera_events.append((_st['view'],_b))
    _camera_blends.append(min(_st.get('view_dur') or .38,max(_room,.38)))
view_history=ViewHistory(L['view'],_camera_events,ease,_camera_blends)
close_steps=[(st['op'],b) for st,b in zip(S,starts) if st['op'] in ('BOUNDARY','LOOP','EXIT')]
_cursor_pivots=overlay.cursor_pivots
axis_turn=overlay.axis_turn

@functools.lru_cache(maxsize=16)
def _median_rotation_radial(i):
 key,loc,rot,scale,_=snaps[i][-1]
 prior=meshes[key][:,:3]*scale@matrix(rot).T+loc
 radial=(prior.min(0)+prior.max(0))/2-loc
 radial['XYZ'.index(S[i]['args'][0])]=0
 return radial

def guide_center(i,rows):
 pivot=_cursor_pivots[i]
 if pivot is not None and S[i]['op'] in ('G','R','S'):return pivot
 if S[i]['op']=='R' and not S[i]['in_edit']:return np.array(snaps[i][-1][1])
 return (rows[-1][:,:3].min(0)+rows[-1][:,:3].max(0))/2

def matrix(rot):
 x,y,z=rot
 return np.array([[cos(z),-sin(z),0],[sin(z),cos(z),0],[0,0,1]])@np.array([[cos(y),0,sin(y)],[0,1,0],[-sin(y),0,cos(y)]])@np.array([[1,0,0],[0,cos(x),-sin(x)],[0,sin(x),cos(x)]])
@functools.lru_cache(None)
def cage(i):
 perf.inc('film.cage')
 # Nearest point and face normal on the previous (low-poly) surface for every vertex of snapshot i+1.
 a=meshes[snaps[i][-1][0]];A=a[:,:3].reshape(-1,3,3);N=a[:,3:6].reshape(-1,3,3)
 P=meshes[snaps[i+1][-1][0]][:,:3]
 return closest_cage_surface(A,N,P)
@functools.lru_cache(maxsize=16)
def cage_motion(i,key):
 rec=overlay.topo[i]
 return nearest_cage_motion(meshes[key][:,:3],np.array(rec['v']),np.array(rec['origins']))

def _verified_cage_motion(points,cage,origins):
 # Only use nearest lookup for points proven to be actual cage corners.
 if not np.allclose(nearest_cage_motion(points,cage,np.zeros_like(cage)),
                    points,atol=1e-7,rtol=0):return None
 return nearest_cage_motion(points,cage,origins)

@functools.lru_cache(maxsize=8)
def _array_scale_surface(i,key):
 # Constant local-pitch Array is affine through a full-cage edit. Recover
 # the copy index from disjoint projected intervals, never nearest-match
 # a translated copy directly to the original cage.
 if S[i]['op']!='S' or not S[i]['in_edit']:return None
 before,end=snaps[i][-1],snaps[i+1][-1]
 if (end[0]!=key or before[1:4]!=end[1:4] or before[-1]!=end[-1]
     or end[2:4]!=[[0.,0.,0.],[1.,1.,1.]]):return None
 stacks=overlay._modifier_stacks()
 if stacks is None or stacks[i][-1][1]!=['ARRAY'] or stacks[i+1][-1][1]!=['ARRAY']:return None
 m=next((S[j] for j in range(i-1,-1,-1)
         if S[j]['op']=='ARRAY' and snaps[j+1][-1][-1]==end[-1]),None)
 if m is None:return None
 axis,count,pitch=m['args'];k='XYZ'.index(axis);count=int(count);pitch=float(pitch)
 loc=np.asarray(end[1])
 rec=overlay.topo[i]
 cage=np.asarray(rec['v'],float)-loc;origins=np.asarray(rec['origins'],float)-loc
 if sorted(rec['sel'][0])!=list(range(len(cage))) or cage.shape!=origins.shape:return None
 if max(np.ptp(cage[:,k]),np.ptp(origins[:,k]))>=abs(pitch)-2e-7:return None
 prior=meshes[before[0]];current=meshes[key]
 if prior.shape!=current.shape:return None
 pos=current[:,:3];sign=np.sign(pitch)
 layer=np.floor((pos[:,k]*sign-(cage[:,k]*sign).min()+1e-7)/abs(pitch))
 if not ((layer>=0)&(layer<count)).all():return None
 points=pos.copy();points[:,k]-=layer*pitch
 motion=_verified_cage_motion(points,cage,origins)
 if motion is None or not np.allclose(pos-motion,prior[:,:3],atol=1e-7,rtol=0):return None
 return prior

@functools.lru_cache(maxsize=8)
def _mirror_scale_surface(i,key):
 # One unmerged native mirror is linear for a full-cage scale that stays
 # strictly in its original half-spaces. Verify reflected corner motion
 # against both real snapshots before using it, never assume row identity.
 if S[i]['op']!='S' or not S[i]['in_edit']:return None
 before,end=snaps[i][-1],snaps[i+1][-1]
 identity=[[0.,0.,0.],[0.,0.,0.],[1.,1.,1.]]
 if end[0]!=key or before[1:4]!=identity or end[1:4]!=identity or before[-1]!=end[-1]:return None
 stacks=overlay._modifier_stacks()
 if stacks is None or stacks[i][-1][1]!=['MIRROR'] or stacks[i+1][-1][1]!=['MIRROR']:return None
 m=next((S[j] for j in range(i-1,-1,-1)
         if S[j]['op']=='MIRROR' and snaps[j+1][-1][-1]==end[-1]),None)
 if m is None or len(m['args'])!=1:return None
 rec=overlay.topo[i]
 cage=np.asarray(rec['v'],float);origins=np.asarray(rec['origins'],float)
 if sorted(rec['sel'][0])!=list(range(len(cage))) or cage.shape!=origins.shape:return None
 prior=meshes[before[0]];current=meshes[key]
 if prior.shape!=current.shape:return None
 pos=current[:,:3];sign=np.ones_like(pos)
 for axis in m['args'][0]:
  k='XYZ'.index(axis)
  side=np.sign(cage[0,k])
  if not ((cage[:,k]*side>1e-7).all() and (origins[:,k]*side>1e-7).all()):return None
  sign[:,k]=np.where(pos[:,k]*side>0,1.,-1.)
 reflected=pos*sign
 # Each reflected corner must actually be a source cage point, not just
 # a nearest point on a different modifier's surface.
 motion=_verified_cage_motion(reflected,cage,origins)
 if motion is None or not np.allclose(pos-motion*sign,prior[:,:3],atol=1e-7,rtol=0):return None
 return prior

@functools.lru_cache(maxsize=8)
def _edit_rotation_surface(i,key):
 # Never apply cage vertex IDs to an evaluated modifier surface. Also verify
 # the exported corner order matches the recorded edit topology at the endpoint.
 if overlay.edit_rotation_plan(i) is None:return None
 k,loc,rot,scale,name=snaps[i+1][-1]
 if k!=key:return None
 rec=overlay.topo[i];ids=np.asarray(rec.get('triangles',[]),int)
 end=np.asarray(rec['v'],float);v=meshes[key][:,:3]
 if not len(ids) or len(ids)!=len(v) or ids.min()<0 or ids.max()>=len(end):return None
 world=v*scale@matrix(rot).T+loc
 if not np.allclose(world,end[ids],atol=1e-6,rtol=1e-7):return None
 return ids

NO_MORPH_OPS=('ARRAY','ADD','CYL','TOR','CIRC','CRAD','APPLY','PLANE','FILL','DELETE_FACE','BRIDGE','PIVOT','MODAPPLY','SPIN')  # SPIN: one snapshot per step, no usable vertex correspondence; frame cache keys on snapshot index
_GEO_CACHE=OrderedDict()
_FIT_CACHE=OrderedDict()
_GEO_CACHE_MAX=6

def _cache_get(cache,key):
 if key is None:return None
 val=cache.get(key)
 if val is not None:cache.move_to_end(key)
 return val

def _cache_put(cache,key,val):
 if key is None:return
 cache[key]=val;cache.move_to_end(key)
 while len(cache)>_GEO_CACHE_MAX:cache.popitem(last=False)

def _state(t):
 perf.inc('history.scan_steps',1)
 i=max(0,bisect_right(starts,t)-1)
 q=(t-starts[i])*2/duration(S[i]['op'])
 u=ease((q-.47)/1.15)
 return i,q,u

def _geo_key(i,q,u):
 if S[i]['op'] in NO_MORPH_OPS:return (i,snapshot(i,q))
 if u==0.0 or u==1.0:
  if S[i]['op']!='SMOOTH' or ease((q-.55)/1.07) in (0.0,1.0):
   return (i,snapshot(i,q),u)
 return None

def _evaluate(i,q,u,surface=True):
 op=S[i]['op'];prev=snaps[i];curr=snaps[snapshot(i,q)]
 rows=[];pts_list=[];blobs=[];names=[]
 for j,(key,loc,rot,scale,name) in enumerate(curr):
  if surface:names.append(name)
  v=meshes[key];pos=v[:,:3].copy() if surface else v[:,:3];n=v[:,3:6] if surface else None
  turn_mat=None
  if j==len(curr)-1 and op not in NO_MORPH_OPS:
   before=prev[-1];loc,rot,scale=(1-u)*np.array(before[1:4])+u*np.array([loc,rot,scale])
   # World-axis multiplication is required even for median rotation of
   # an already-rotated object. Preserve exact native snapshot endpoints.
   pivot=_cursor_pivots[i]
   if op=='R' and not S[i]['in_edit'] and 0<u<1:
    if pivot is None:pivot=np.array(before[1])
    turn=axis_turn(S[i]['args'][0],radians(float(S[i]['args'][1]))*u)
    loc=pivot+turn@(np.array(before[1])-pivot)
    turn_mat=turn@matrix(before[2])
   rec=overlay.topo[i] if i<len(overlay.topo) else None
   arc_ids=_edit_rotation_surface(i,key) if op=='R' and S[i]['in_edit'] and u<1 else None
   if arc_ids is not None:
    points=overlay.edit_rotation_points(i,u)[arc_ids]
    pos=(points-loc)@matrix(rot)/scale
   elif op in ('I','E','BEVEL','G','S','R','PS','SOFT','TS','PG','PGF') and rec and 'origins' in rec and q>=.48 and u<1:
    if len(rec['origins'])==len(rec['v']):
     origins=np.array(rec['origins'])[rec['triangles']]
     local=(origins-loc)@matrix(rot)/scale
     if len(local)==len(pos):
      pos=local*(1-u)+pos*u
     else:
      # Evaluated modifier corners lack cage IDs. For an identity-transform
      # edit scale, accept a correspondence only when reversing the measured
      # cage motion reproduces the actual prior evaluated corner rows.
      verified=_mirror_scale_surface(i,key) if op=='S' else None
      if verified is None and op=='S':verified=_array_scale_surface(i,key)
      if verified is not None:
       pos=verified[:,:3]*(1-u)+pos*u
       if surface:n=verified[:,3:6]*(1-u)+n*u
      else:
       motion=cage_motion(i,key)
       prior=meshes[before[0]]
       identity=[[0.,0.,0.],[0.,0.,0.],[1.,1.,1.]]
       if (op=='S' and before[1:4]==curr[-1][1:4]==identity
           and prior.shape==v.shape
           and np.allclose(pos-motion,prior[:,:3],atol=1e-7,rtol=0)):
        pos=prior[:,:3]*(1-u)+pos*u
        if surface:n=prior[:,3:6]*(1-u)+n*u
       else:
        # Preserve the legacy approximate path when correspondence is unknown.
        pos=pos+motion*(1-u)
   if op=='BEND' and u<1 and prev:
    pk=prev[-1][0];a0=meshes[pk]
    if len(a0)==len(v):
     pos=a0[:,:3]*(1-u)+pos*u
     if surface:n=a0[:,3:6]*(1-u)+n*u
   if op=='CREASE' and u<1 and prev:
    pk=prev[-1][0];a0=meshes[pk]
    if len(a0)==len(v):
     pos=a0[:,:3]*(1-u)+pos*u
     if surface:n=a0[:,3:6]*(1-u)+n*u
   if op in ('SUB','SOLID','BEVMOD') and u<1:
    bp,bn=cage(i)
    pos=bp*(1-u)+pos*u
    if surface:n=bn*(1-u)+n*u
   if op=='SMOOTH':
    pk=prev[-1][0]
    if len(meshes[pk])==len(v):
     us=ease((q-.55)/1.07)
     if surface:n=meshes[pk][:,3:6]*(1-us)+n*us
   if op=='RAD':
    center=pos.copy();center[:,2]=0;center/=np.linalg.norm(center,axis=1)[:,None]
    target=float(S[i]['args'][0]) if S[i]['args'] else .2
    pos=center+(pos-center)*(1+(.25/target-1)*(1-u))
   if op=='CRAD':
    # F9 改半径：从默认半径 1 m 缩到参数值
    pos=pos*(1+(1/float(S[i]['args'][0])-1)*(1-u))
  mat=matrix(rot) if turn_mat is None else turn_mat;pts=pos*scale@mat.T+loc
  pts_list.append(pts)
  if surface:
   tag=np.full(len(pos),j+1.)
   mid=v[:,6] if v.shape[1]>6 else np.zeros(len(v))
   rows.append(np.column_stack([pts,n/scale@mat.T,tag,mid]))
   lo=pts.min(0);hi=pts.max(0)
   if lo[2]<.04:blobs.append([*loc[:2],*((hi-lo)[:2]*.66+.05)])
 return pts_list,rows,blobs,names

def _geometry(i,q,u,key,surface=True):
 cache=_GEO_CACHE if surface else _FIT_CACHE
 val=_cache_get(cache,key)
 if val is None:
  val=_evaluate(i,q,u,surface)
  if key is not None:
   # Readers may reuse projections by identity only for immutable cache entries.
   for array in val[1] if surface else val[0]:array.setflags(write=False)
   if surface:val=(val[0],gpu._certify_rows(val[1]),val[2],val[3])
  _cache_put(cache,key,val)
 return val

def data(t):
 perf.inc('film.data')
 i,q,u=_state(t)
 key=_geo_key(i,q,u)
 if key is None:
  pts_list,rows,blobs,names=_evaluate(i,q,u)
 else:
  pts_list,rows,blobs,names=_geometry(i,q,u,key)
 return i,q,rows,blobs,names

def positions(t):
 """Return evaluated world-space corner positions without raster-only attributes."""
 i,q,u=_state(t)
 return i,q,_geometry(i,q,u,_geo_key(i,q,u),surface=False)[0]

def camera(t):
 view,active=view_history.sample(t)
 perf.inc('history.scan_steps',max(1,active))
 az=radians(view[0]);el=radians(view[1])
 c,s,h,g=cos(az),sin(az),sin(el),cos(el)
 return np.array([c,s,0]),np.array([-s*h,c*h,g]),np.array([s*g,-c*g,h])

def _fit_values(pts,right,up):
 if not pts:return (210,0,0)
 a=(pts[0] if len(pts)==1 else np.vstack(pts))@np.array([right,up]).T
 lo=a.min(0);hi=a.max(0);size=hi-lo
 if max(size)<1e-6:return (210,0,0)
 z=min(790/max(size[0],1e-6),505/max(size[1],1e-6))
 # 小尺寸物体（如 0.16 m 圆环）不再被 227 上限卡住；大物体保持 V14 原取景
 # Explicit shared course presentation can fill the viewport at true scale.
 if max(size)>=1 and not (os.environ.get('MOTION_STUDIO_SHARED_PRESENTATION')=='1' and L.get('camera_fit')=='frame'):z=min(z,227)
 return z,*((hi+lo)/2)

def fit(t):
 right,up,_=camera(t)
 i,q,u=_state(t);key=_geo_key(i,q,u)
 pts_list=_geometry(i,q,u,key,surface=False)[0]
 return _fit_values(pts_list,right,up)

frames=round((end+4)*30)
def fit_track():
 result=np.empty((frames,3))
 memo={}
 for n in range(frames):
  t=n/30
  right,up,_=camera(t)
  i,q,u=_state(t);key=_geo_key(i,q,u)
  if key is None:
   pts=_evaluate(i,q,u,surface=False)[0]
   result[n]=_fit_values(pts,right,up)
  else:
   fk=(key,right.tobytes(),up.tobytes())
   val=memo.get(fk)
   if val is None:
    pts=_geometry(i,q,u,key,surface=False)[0]
    val=_fit_values(pts,right,up)
    memo[fk]=val
   result[n]=val
 for j in range(3):
  result[:,j]=np.convolve(np.pad(result[:,j],(24,24),mode='edge'),np.hanning(49)/24,mode='valid')
 return result
track=run_track(Path.cwd(),os.environ.get('MOTION_STUDIO_RUN_TRACK'),frames,fit_track)

MAG_CORNERS=((626,470),(34,470),(626,36),(34,36))
MAG_GIZMO=(820,20,940,100)   # keep the axis gizmo readable
MAG_PULL=.74
THEME=theme.active(course=L.get('theme'))
def font(n,b=True):return theme.font(THEME,n,b)
white='#f0f3f7';muted='#9faab9';orange='#ffa444';rgb=['#f56178','#96d661','#5daaff']
def layout(t,a):
 right,up,eye=camera(t);zoom,mx,my=track[min(frames-1,round(t*30))]
 if a:
  xy=np.vstack(a)[:,:3]@np.array([right,up]).T-[mx,my]
  zoom=min(zoom,422/abs(xy[:,0]).max(),281/abs(xy[:,1]).max())
 close=0.
 perf.inc('history.scan_steps', max(1, len(close_steps)))
 for op, b in close_steps:
  if op in ('BOUNDARY','LOOP'): close=max(close,ease((t-b+.5)/1.2))
  if op=='EXIT': close*=1-ease((t-b+.45)/1.1)
 if close and a:
  zoom=min(zoom,(422-149*close)/abs(xy[:,0]).max())
 origin=(472-zoom*mx-158*close,414+zoom*my)
 def vec(*v):return zoom*np.dot(right,v),-zoom*np.dot(up,v)
 return right,up,eye,zoom,close,origin,vec

MAG_OPS=('LOOP','BOUNDARY','BEVEL','CLEAR')
def magnifier(t):
 """Is the step on screen at t one that shows a ×6 edge-detail panel?"""
 i=max(0,bisect_right(starts,t)-1)
 return i<len(S) and S[i]['op'] in MAG_OPS

def detail_target(rec,eye):
 """A real sharp edge on the subject, for the detail window to sit on.

 `rec['target']` is the centroid of whatever is selected; on a whole-object bevel
 that lands in the middle of a face, so the window showed two flat walls and no
 edge. Pick the sharpest camera-facing edge instead.
 """
 try:
  verts=np.asarray(rec['v'],dtype=float)[:,:3]
  faces=rec.get('f') or []
 except (KeyError,TypeError,ValueError):
  return None
 normals=[]
 for f in faces:
  ring=verts[list(f)]
  n=np.zeros(3)
  for a,b in zip(ring,np.roll(ring,-1,axis=0)):n+=np.cross(a,b)
  length=np.linalg.norm(n);normals.append(n/length if length>1e-12 else None)
 adj={}
 for fi,f in enumerate(faces):
  loop=list(f)
  for a,b in zip(loop,loop[1:]+loop[:1]):
   adj.setdefault((min(a,b),max(a,b)),[]).append(fi)
 best=None
 for (a,b),fs in adj.items():
  if len(fs)!=2:continue
  n0,n1=normals[fs[0]],normals[fs[1]]
  if n0 is None or n1 is None:continue
  if float(np.dot((n0+n1)/2,eye))<=.05:continue
  sharp=1.-float(np.dot(n0,n1))
  if best is None or sharp>best[0]:best=(sharp,(verts[a]+verts[b])/2)
 return None if best is None else best[1]


def panel_for(info,rows,right,up,origin,zoom,label_box,*,protected=()):
 """Fit the detail viewport and its actual title as one visual group.

 The label box is measured at (0,0) with the exact drawing font and anchor.
 Keep the fixed header and axis gizmo clear, then minimize overlap with the
 projected current geometry (including any edit cage and other objects).
 The subject keeps its size; the panel yields, and only shrinks if needed.
 """
 pts=[np.asarray(row[:,:3],dtype=float) for row in rows if len(row)]
 if info is not None and len(info[1]):
  pts.append(np.asarray(info[1],dtype=float)[:,:3])
 # Keep each object's footprint separate: a union would mark genuine empty
 # gaps between a cage and a bystander as occupied.
 models=[]
 for points in pts:
  xy=np.asarray(origin)+zoom*(points@np.array([right,-up]).T)
  x0,y0=xy.min(0);x1,y1=xy.max(0)
  models.append((x0,y0,x1,y1))
 def overlap(a,b):
  return max(0.,min(a[2],b[2])-max(a[0],b[0]))*max(0.,min(a[3],b[3])-max(a[1],b[1]))
 l,t,r,b=label_box
 # Reserve the 53px legacy header (also clears the shared static title).
 # Also reserve the shared 44px footer; a detail panel must not touch
 # the timeline. Right-justify the whole group even with a long title.
 top=max(54+1,54+29-t)
 best=None
 # Prefer the established side locations for every available width, then
 # try a central gap only if no side candidate can avoid the geometry.
 for central in (False,True):
  for w in (300,262,226,190,170,150):
   h=round(w*0.9)
   left=max(24,24-l);right_x=min(936-w,936-r)
   for py in (248,760-h,top):
    for px in ((left+right_x)//2,) if central else (right_x,left):
     panel=(px-1,py-1,px+w+1,py+h+1)
     label=(px+l,py-29+t,px+r,py-29+b)
     if any(not (0<=box[0]<box[2]<=960 and 54<=box[1]<box[3]<=766)
            for box in (panel,label)):continue
     if any(overlap(box,guard)>0 for box in (panel,label) for guard in protected):continue
     area=sum(overlap(box,model) for box in (panel,label) for model in models)
     if area<=0:return px,py,w,h
     if best is None or area<best[0]-1e-6:best=(area,px,py,w,h)
 if best is None:raise ValueError('No in-bounds detail panel and title placement')
 return best[1],best[2],best[3],best[4]


def _axis_gizmo_bounds(vec,zoom):
 pts=[(883.,129.)]
 for k in [1,0,2]:
  gx,gy=vec(*[int(z==k) for z in range(3)])
  pts.append((883+gx/zoom*50,129+gy/zoom*50))
 gx=[p[0] for p in pts];gy=[p[1] for p in pts]
 return [min(gx)-12,min(gy)-12,max(gx)+12,max(gy)+12]


def _draw_axes(d,txt,vec,zoom):
 for k in [1,0,2]:
  x,y=vec(*[int(z==k) for z in range(3)]);x=883+x/zoom*50;y=129+y/zoom*50
  d.line((883,129,x,y),rgb[k],3);d.ellipse((x-12,y-12,x+12,y+12),rgb[k]);txt(x,y,'XYZ'[k],15,'#18202a','mm')

def frame(t,view=None,*,raw=False,verified_detail=False):
 """Legacy frame by default; opt-in raw viewport returns (RGB image, facts).
 The raw path stops before any old lesson shell/op-hud/pointer composition.
 It retains the exact shared terminal depth, selection, model guides, detail
 panel and axis gizmo, and never extracts pixels from a burned-in video."""

 perf.inc('film.frame')
 i,q,a,blobs,objects=data(t);op=S[i]['op'];r=S[i]['chapter'];done=t>=end
 detail_facts=None
 detail_visibility=None
 # Freeze dynamic rows only when a second consumer can reuse packing.
 magnifier_target=overlay.topo[i]['target'] if op in ('LOOP','BOUNDARY','BEVEL','CLEAR') else None
 if magnifier_target and not isinstance(a,gpu._FrozenRows):
  for row in a:row.setflags(write=False)
  a=gpu._certify_rows(a)
 right,up,eye,zoom,close,origin,vec=layout(t if view is None else view,a)
 zoom0=zoom
 finish=ease((t-end)/1.55);gray=np.array([.87,.91,.963]);base=(1-finish)*gray+finish*np.array(L['color'])
 cols=L.get('colors',{})
 tints=[(1-finish)*gray+finish*np.array(cols.get(name,L['color']),float) for name in objects]
 info=overlay.editstate(i,q)
 edit=info is not None
 selected=0 if done or edit else len(a)
 fabric=L.get('material')=='fabric'
 main_overlay=overlay.main_render_args(i,q,info,done,a[-1] if a else None)
 im=gpu.render_terminal(a,right,up,eye,origin,zoom,base,finish,selected,1,blobs,tints,mats,
                        fabric=fabric,overlay_args=main_overlay)
 if edit:overlay.paint_inset(im,i,q,origin,vec)
 target=None
 if verified_detail and op in MAG_OPS:
  from detail_visibility import select_visible_detail
  if magnifier_target:
   detail_visibility=select_visible_detail(info,overlay.topo[i],overlay.topo[i-1] if i>0 else None,
       a,eye,op,detail_target(overlay.topo[i],eye),
       vertex_bevel=op=='BEVEL' and S[i]['args'][-1]=='VERT',phase=q)
  else:
   detail_visibility=dict(status='suppressed',reason='no-recorded-target',testedEdges=0,candidateCount=0)
  if detail_visibility['status']=='visible':
   target=np.asarray(detail_visibility['targetWorld'],dtype=float)
 elif magnifier_target:
  base_target=np.array(magnifier_target)
  found=detail_target(overlay.topo[i],eye)
  target=base_target if found is None else np.asarray(found,dtype=float)
 if target is not None:
  off=np.array(vec(*target))
  # Magnify what the step is about: a 1.5 mm bevel under a fixed ×6 is twelve
  # pixels wide, so the window used to show two flat faces and no edge. Aim the
  # feature at ~46 px and name the size instead of quoting a ratio.
  feature=None
  if op=='BEVEL' and S[i]['args']:
   try:feature=abs(float(S[i]['args'][0]))
   except (TypeError,ValueError):feature=None
  scale=6. if not feature or feature<=0 else max(2.,min(240.,46./(feature*max(zoom,1e-6))))
  perf.inc('film.magnifier')
  # The subject keeps its size; the panel yields, and only shrinks if it must.
  corner=bool(detail_visibility and detail_visibility.get('selectionSource')=='vertex-bevel-origin')
  label=('倒角角点' if corner else '边缘细节') if raw else ('边缘细节     倒角 %.1f mm'%(feature*1000) if feature else '边缘细节     × 6')
  label_font=font(19)
  d=ImageDraw.Draw(im)
  label_box=d.textbbox((0,0),label,font=label_font,anchor='lm')
  px,py,pw,ph=panel_for(info,a,right,up,origin,zoom,label_box,protected=[_axis_gizmo_bounds(vec,zoom)])
  crop=(480-pw//2,405-ph//2,480-pw//2+pw,405-ph//2+ph)
  detail=gpu.render_terminal(a,right,up,eye,np.array([480,405])-scale*off,zoom0*scale,base,0,0,0,[],None,mats,
                             crop=crop,fabric=fabric,overlay_args=overlay.render_args(info))
  d=ImageDraw.Draw(im);x,y=np.array(origin)+off
  ring=max(11.,min(17.,zoom0*(feature or .01)*scale/6))
  d.ellipse((x-ring,y-ring,x+ring,y+ring),outline='#ffb54e',width=2)
  d.line((x+ring,y,px if px>origin[0] else px+pw,py+ph//2),'#ffb54e',2)
  im.paste(detail.crop(crop),(px,py))
  d.rectangle((px-1,py-1,px+pw,py+ph),outline='#ffb54e',width=2)
  d.text((px,py-29),label,font=label_font,fill='#ffd193',anchor='lm')
  if raw:
   detail_facts={'embedded':True,'label':label,'targetWorld':target.tolist(),'targetScreen':[float(x),float(y)],
                 'panelRect':[px,py,pw,ph],'labelBounds':list(d.textbbox((px,py-29),label,font=label_font,anchor='lm')),'sourceCrop':list(crop),'featureM':feature,'scale':scale,
                 'anchorAuthority':(('actual post-bevel edge mapped to prior selected vertex; same-rendered-scene first-surface projection (not GUI input)' if corner else 'actual selected edge; same-rendered-scene first-surface projection (not GUI input)') if verified_detail else 'same projection of camera-facing sharp edge or recorded selection target; no ray-hit claim')}

 d=ImageDraw.Draw(im,'RGBA')
 if op in ('G','S','D','R') and len(S[i]['args'])==2 and .18<q<1.8:
  axis_name=S[i]['args'][0]
  center=guide_center(i,a)
  def project(pt):return tuple(np.array(origin)+vec(*pt))
  for ch in axis_name:
   k='XYZ'.index(ch);v=np.eye(3)[k]
   ends=[project(center-9*v),project(center+9*v)]
   d.line(ends,rgb[k]+'40',9)
   d.line(ends,rgb[k],3)
   for pt in ends:d.ellipse((pt[0]-4,pt[1]-4,pt[0]+4,pt[1]+4),rgb[k])
  x,y=project(center);d.ellipse((x-6,y-6,x+6,y+6),orange,'#292323')
  if op=='R':
   angle=radians(float(S[i]['args'][1]))*ease((q-.47)/1.15)
   if _cursor_pivots[i] is not None:
    if not S[i]['in_edit'] and angle:
     radial=np.array(snaps[i][-1][1])-center
     pts=[project(center+axis_turn(axis_name,b)@radial) for b in np.linspace(0,angle,48)]
     d.line(pts,orange,4)
   elif not S[i]['in_edit'] and angle:
    radial=_median_rotation_radial(i)
    if np.linalg.norm(radial)>1e-6:
     pts=[project(center+axis_turn(axis_name,b)@radial) for b in np.linspace(0,angle,48)]
     d.line(pts,orange,4)
    elif axis_name=='X':
     pts=[project(center+.8*np.array([0,-sin(b),cos(b)])) for b in np.linspace(0,angle,48)]
     d.line(pts,orange,4)
   elif axis_name=='X' and angle:
    pts=[project(center+.8*np.array([0,-sin(b),cos(b)])) for b in np.linspace(0,angle,48)]
    d.line(pts,orange,4)
 if raw:
  canvas=im.copy()
 else:
  canvas=Image.new('RGB',(1440,810),'#21242a');canvas.paste(im)
 d=ImageDraw.Draw(canvas)
 def txt(x,y,l,n=20,col=white,anchor='lm',b=True):d.text((x,y),l,font=font(n,b),fill=col,anchor=anchor)
 def rect(x,y,w,l,fill,r=0):d.rounded_rectangle((x,y,x+w,y+l),r,fill)
 if op in ('PS','PG','PGF') and overlay.topo[i] is not None and overlay.topo[i].get('target') and .1<q<1.9:
  # 比例编辑的影响半径圆环（Blender 按 O 后在视口里显示的圆）
  rec=overlay.topo[i]
  ridx=1 if op=='PS' else 2
  cx,cy=np.array(origin)+np.array(vec(*rec['target']));R=zoom*float(S[i]['args'][ridx])
  ring=[(cx+R*np.cos(b),cy+R*np.sin(b)) for b in np.linspace(0,6.283185,72)]
  d.line(ring+[ring[0]],'#9ed4ff',2)
  d.ellipse((cx-4,cy-4,cx+4,cy+4),fill='#9ed4ff')
  txt(min(max(cx,120),840),max(76,cy-R-16),'影响半径 '+S[i]['args'][ridx]+' m',17,'#bfdcf7','mm',b=False)
 if op=='WIRE' and overlay.topo[i]:
  rec=overlay.topo[i];quads=sum(len(f)==4 for f in rec['f'])
  rect(26,636,392,140,'#181a1f',10)
  txt(48,672,'布线统计',19,orange)
  txt(48,710,f'{len(rec["v"])} 顶点   {len(rec["e"])} 边   {len(rec["f"])} 面',20,white)
  txt(48,746,f'四边面 {quads} / {len(rec["f"])}    原始控制网格',18,muted,b=False)
 if raw:
  _draw_axes(d,txt,vec,zoom)
  selection=None
  if info is not None:
   mode,pts,edges,faces,sel=info
   selection={'mode':mode,'vertexCount':len(pts),'edgeCount':len(edges),'faceCount':len(faces),
              'selectedVertices':list(map(int,sel[0])),'selectedEdges':list(map(int,sel[1])),'selectedFaces':list(map(int,sel[2]))}
  # Same orthographic projection as the raster, not reconstructed from pixels.
  model_rect=None
  if a:
   world=np.vstack(a)[:,:3]
   xy=np.array(origin)+zoom*(world@np.array([right,-up]).T)
   lo,hi=xy.min(0),xy.max(0)
   model_rect=[float(lo[0]),float(lo[1]),float(hi[0]-lo[0]),float(hi[1]-lo[1])]
  gx0,gy0,gx1,gy1=_axis_gizmo_bounds(vec,zoom)
  gizmo_rect=[gx0,gy0,gx1-gx0,gy1-gy0]
  facts={'schema':'bams.raw-viewport.v1','width':canvas.width,'height':canvas.height,'colorMode':canvas.mode,
         'sceneTime':float(t),'viewTime':float(t if view is None else view),'actualStepIndex':i+1,
         'actualPhase':float(q),'snapshotIndex':snapshot(i,q),'objectNames':list(objects),
         'camera':{'basis':'orthographic Z-up','right':right.tolist(),'up':up.tolist(),'eye':eye.tolist(),
                   'origin':list(map(float,origin)),'zoom':float(zoom),'axisGizmoEmbedded':True},
         'modelRect':model_rect,'axisGizmoRect':gizmo_rect,'selection':selection,'detail':detail_facts,'selectionInsetEmbedded':bool(edit and op in ('VERT','EDGE') and q>.5),
         'presentation':{'geometry':'same gpu.render_terminal and editstate as legacy','oldLessonPanel':False,
                         'oldTopBar':False,'oldOpHud':False,'oldPointer':False,'alpha':False}}
  if detail_visibility is not None:
   facts['detailVisibility']=detail_visibility
  return canvas,facts
 brand=L.get('brand','Blender')
 rect(0,0,1440,53,'#181a1f');txt(23,26,brand,22)
 txt(23+int(font(22).getlength(brand))+25,26,('编辑模式' if edit else '物体模式')+'',17,'#ced3dc',b=False)
 txt(1410,26,'建模基础     /     '+L['title'],18,muted,'rm')
 d.polygon([(226,24),(236,24),(231,30)],muted)
 #txt(24,83,'用户正交视图',16,white,b=False);txt(24,110,(f'({len(a)})  '+objects[-1] if a else '空场景'),16,muted,b=False)
 if edit:overlay.hud(d,txt,rect,info,close)
 for k in [1,0,2]:
  x,y=vec(*[int(z==k) for z in range(3)]);x=883+x/zoom*50;y=129+y/zoom*50
  d.line((883,129,x,y),rgb[k],3);d.ellipse((x-12,y-12,x+12,y+12),rgb[k]);txt(x,y,'XYZ'[k],15,'#18202a','mm')
 return canvas
