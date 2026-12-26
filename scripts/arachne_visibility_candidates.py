"""Bounded camera candidates for an *independent* context-preserving close shot.

Pure geometry only: candidates fit all corners of a supplied group AABB but
do not assert visibility. Native first-hit raycast remains the authority.
No scene names, step numbers, external dependencies, or mutable state.
"""
from itertools import product
import math

def _dot(a,b): return sum(x*y for x,y in zip(a,b))
def _sub(a,b): return tuple(x-y for x,y in zip(a,b))
def _add(a,b): return tuple(x+y for x,y in zip(a,b))
def _mul(a,s): return tuple(x*s for x in a)
def _cross(a,b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def _unit(a):
    length=math.sqrt(_dot(a,a))
    if length<1e-12: raise ValueError('degenerate camera direction')
    return _mul(a,1/length)
def _finite3(v):
    return isinstance(v,(list,tuple)) and len(v)==3 and all(type(x) in (float,int) and math.isfinite(x) for x in v)
def _angle_diff(a,b): return abs((a-b+180)%360-180)
def _axes(back):
    forward=_mul(back,-1); right=_unit(_cross(forward,(0,1,0)))
    return forward,right,_cross(right,forward)
def _bounds(boxes):
    boxes=tuple(boxes)
    if not boxes or any(len(b)!=2 or not all(_finite3(v) for v in b) or any(a>b_ for a,b_ in zip(*b)) for b in boxes):
        raise ValueError('invalid finite world bounds')
    lo=tuple(min(b[0][i] for b in boxes) for i in range(3)); hi=tuple(max(b[1][i] for b in boxes) for i in range(3))
    if max(_sub(hi,lo))<=0: raise ValueError('empty camera group')
    return lo,hi

def close_candidates(bounds,registered,*,aspect=16/9,margin=.84,min_distance=.12):
    """Yield deterministic bounded candidates, nearest orientation first.

    All bounds are world-vertex extrema of a real semantic group (e.g. the
    terminal subassembly). They may include not-yet-built pieces for framing
    only; callers must retain the exact earlier visible prefix for raycast.
    Full group fit is guaranteed at the provided projection and aspect.
    Raycast, eye collision, native readback and card placement are *not*
    inferred by this function.
    """
    if registered.get('projection')!='perspective' or tuple(registered.get('up',()))!=(0,1,0):
        raise ValueError('requires perspective Y-up registered camera')
    if not _finite3(registered.get('eye')) or not _finite3(registered.get('target')):
        raise ValueError('invalid camera vectors')
    fov=registered.get('fov')
    if not isinstance(fov,(int,float)) or not 5<fov<120 or not math.isfinite(fov) or not all(math.isfinite(x) for x in (aspect,margin,min_distance)) or not (aspect>0 and 0<margin<1 and min_distance>0):
        raise ValueError('invalid projection or fit parameters')
    lo,hi=_bounds(bounds); center=_mul(_add(lo,hi),.5)
    rel=[_sub(p,center) for p in product(*zip(lo,hi))]
    v=_sub(registered['eye'],registered['target']); horiz=math.hypot(v[0],v[2])
    if horiz<1e-9: raise ValueError('source yaw undefined')
    yaw=math.degrees(math.atan2(v[0],v[2])); el=math.degrees(math.atan2(v[1],horiz))
    base=round(yaw/15)*15
    # Relative finite yaw stencil; absolute elevation stencil includes
    # below-object viewpoints but is not tailored to any specific geometry.
    yaws=sorted({(a+180)%360-180 for a in (yaw,base,*(base+d for d in (-90,-60,-30,-15,15,30,60,90)))})
    elevations=sorted({max(-65.,min(65.,el)), -55., -35., -25., -15., -5., 0., 15., 30., 45., 60.})
    tan=math.tan(math.radians(fov)/2)
    angles=sorted(product(yaws,elevations),key=lambda pair:(_angle_diff(pair[0],yaw)+abs(pair[1]-el),_angle_diff(pair[0],yaw),pair))
    results=[]
    for a,e in angles:
        ar,er=math.radians(a),math.radians(e)
        back=(math.sin(ar)*math.cos(er),math.sin(er),math.cos(ar)*math.cos(er))
        f,r,u=_axes(back)
        # Exact perspective group fit: depth = distance-dot(q,back).
        fit=max(min_distance,max(_dot(q,back)+max(abs(_dot(q,r))/(tan*aspect*margin),abs(_dot(q,u))/(tan*margin),.05) for q in rel))
        for factor in (1.02,1.12,1.27):
            dist=fit*factor; eye=_add(center,_mul(back,dist))
            depths=[dist-_dot(q,back) for q in rel]
            max_ndc=max(max(abs(_dot(q,r))/(z*tan*aspect),abs(_dot(q,u))/(z*tan)) for q,z in zip(rel,depths))
            assert min(depths)>=.05-1e-10 and max_ndc<=margin+1e-10
            results.append({'camera':{**registered,'eye':list(eye),'target':list(center)},'yawDegrees':a,'elevationDegrees':e,'distance':dist,'maxGroupNDC':max_ndc})
    return results
