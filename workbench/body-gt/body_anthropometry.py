"""Semantic rest-body tape probe. Measurements in metres, no fitted body claim.

Reuse the foot-last triangle/plane primitive, but do not close holes with radial
envelopes or convex hulls. Report an unavailable reading rather than silently
guessing a missing/ambiguous contour.
"""
from pathlib import Path
import sys
import itertools
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent/"foot_last"))
from foot_last_lib import section_segments

def section_loops(segments, tolerance=1e-5):
    """Join geometric seam endpoints within tolerance; accept only degree-2 cycles."""
    nodes=[]; buckets={}; edges=set()
    for segment in segments:
        ij=[]
        for p in segment:
            cell=tuple(np.floor(p/tolerance).astype(int))
            neighbors=(i for off in itertools.product((-1,0,1),repeat=2)
                       for i in buckets.get(tuple(a+b for a,b in zip(cell,off)),()))
            candidates=[i for i in neighbors if np.linalg.norm(nodes[i]-p)<=tolerance]
            if candidates:
                i=min(candidates,key=lambda i:np.linalg.norm(nodes[i]-p))
            else:
                i=len(nodes);nodes.append(p.copy());buckets.setdefault(cell,[]).append(i)
            ij.append(i)
        if ij[0]!=ij[1]:edges.add(tuple(sorted(ij)))
    adj={i:set() for e in edges for i in e}
    for a,b in edges:adj[a].add(b);adj[b].add(a)
    unvisited=set(adj);loops=[];invalid=0
    while unvisited:
        seed=min(unvisited);component={seed};stack=[seed]
        while stack:
            for j in adj[stack.pop()]-component:
                component.add(j);stack.append(j)
        unvisited-=component
        if len(component)<3 or any(len(adj[i])!=2 for i in component):
            invalid+=1;continue
        path=[seed];prev=None;cur=seed
        while True:
            nxt=min(adj[cur]-({prev} if prev is not None else set()))
            if nxt==seed:break
            path.append(nxt);prev,cur=cur,nxt
        if len(path)!=len(component):
            invalid+=1;continue
        loops.append(np.asarray([nodes[i] for i in path]))
    return loops,invalid

def _cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]

def _center_on_boundary(loop,point,tol=1e-9):
    q=np.roll(loop,-1,axis=0);d=q-loop;p=np.asarray(point)-loop
    u=np.clip(np.sum(p*d,axis=1)/np.sum(d*d,axis=1),0,1)
    return bool(np.any(np.linalg.norm(p-u[:,None]*d,axis=1)<=tol))

def _simple_loop(loop,tol=1e-9):
    n=len(loop);q=np.roll(loop,-1,axis=0);edge=q-loop
    prev=np.roll(loop,1,axis=0)-loop
    if np.any((np.abs(_cross2(prev,edge))<=tol*np.maximum(np.linalg.norm(prev,axis=1),np.linalg.norm(edge,axis=1))) & (np.sum(prev*edge,axis=1)>0)):
        return False
    lo=np.minimum(loop,q);hi=np.maximum(loop,q)
    for i in range(n-2):
        ids=np.arange(i+2,n-(i==0))
        ids=ids[np.all(hi[ids]+tol>=lo[i],axis=1)&np.all(lo[ids]-tol<=hi[i],axis=1)]
        if not len(ids):continue
        a,b=loop[i],q[i];c,d=loop[ids],q[ids]
        ab=b-a;cd=d-c
        x,y=_cross2(ab,c-a),_cross2(ab,d-a)
        z,w=_cross2(cd,a-c),_cross2(cd,b-c)
        t=tol*np.linalg.norm(ab);s=tol*np.linalg.norm(cd,axis=1)
        if np.any(~(((x>t)&(y>t))|((x<-t)&(y<-t))|((z>s)&(w>s))|((z<-s)&(w<-s)))):
            return False
    return True

def contains(loop, point):
    p=np.asarray(point); q=np.roll(loop,-1,axis=0)
    cross=(loop[:,1]>p[1])!=(q[:,1]>p[1])
    a,b=loop[cross],q[cross]
    return bool(np.count_nonzero(a[:,0]+(p[1]-a[:,1])*(b[:,0]-a[:,0])/(b[:,1]-a[:,1])>p[0])%2)

def measure_section(v,f,z,center):
    v=np.asarray(v,dtype=float);f=np.asarray(f)
    if (v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all()
            or f.ndim!=2 or f.shape[1]!=3 or not np.issubdtype(f.dtype,np.integer)
            or not len(f) or f.min()<0 or f.max()>=len(v)
            or not np.isfinite(z) or np.shape(center)!=(2,) or not np.isfinite(center).all()):
        raise ValueError("expected finite indexed metre triangles and a 2D centre")
    # A plane exactly through mesh vertices can have ambiguous coplanar edges.
    # Displace at most a tenth of a micron and record the actual level.
    original_z=z
    for candidate in (z,z+1e-7,z-1e-7):
        if not np.any(np.abs(v[:,2]-candidate)<1e-9):
            z=candidate;break
    else:
        return {"status":"ambiguous_coplanar_plane","plane_z_m":float(original_z),"closed_loops":0,"invalid_components":0,"length_m":None}
    heights=v[f,2]
    crossing=f[(heights.min(axis=1)<z)&(heights.max(axis=1)>z)]
    segments=section_segments(v,crossing,z)
    loops,invalid=section_loops(segments)
    enclosed=[p for p in loops if contains(p,center)]
    state="ok" if len(enclosed)==1 else ("ambiguous_enclosing_loops" if enclosed else "missing_enclosing_loop")
    result={"status":state,"plane_z_m":float(z),"closed_loops":len(loops),"invalid_components":invalid,"length_m":None}
    # If an invalid component exists, a plausible closed loop alone cannot
    # establish the outer skin contour. Fail closed.
    if invalid:
        result["status"]="open_or_branched_section"
    elif any(not _simple_loop(p) for p in loops):
        result["status"]="self_intersecting_section"
    elif any(_center_on_boundary(p,center) for p in loops):
        result["status"]="center_on_boundary"
    if result["status"]=="ok":
        p=enclosed[0]
        result.update(length_m=float(np.linalg.norm(p-np.roll(p,1,axis=0),axis=1).sum()),
                      contour_xy_m=p.tolist(),width_m=float(np.ptp(p[:,0])),depth_m=float(np.ptp(p[:,1])))
    return result

def measure(v,f,joints):
    """The adapter supplies joint centres in the same upright metre coordinates."""
    v=np.asarray(v,dtype=float);f=np.asarray(f)
    j={n:np.asarray(p,dtype=float) for n,p in joints.items()}
    pelvis,chest=j["pelvis"],j["chest"]
    if not chest[2]>pelvis[2]:raise ValueError("expected upright rest coordinates")
    def length(a,b):return float(np.linalg.norm(j[a]-j[b]))
    lengths={"skin_height_m":float(np.ptp(v[:,2])),
        "shoulder_joint_span_m":length("L_shoulder","R_shoulder")}
    for side in ("L","R"):
        def d(a,b):return length(side+"_"+a,side+"_"+b)
        lengths.update({side+"_upperarm_m":d("shoulder","elbow"),side+"_forearm_m":d("elbow","wrist"),
            side+"_arm_m":d("shoulder","elbow")+d("elbow","wrist"),
            side+"_thigh_m":d("hip","knee"),side+"_shin_m":d("knee","ankle"),
            side+"_leg_m":d("hip","knee")+d("knee","ankle")})
        if side+"_middle_tip" in j:lengths[side+"_hand_joint_to_tip_m"]=d("wrist","middle_tip")
    # Explicit semantic proxy, not an ISO waist definition: sample an interval
    # between pelvis and upper chest anchors and take narrowest valid loop.
    grid=[]
    for u in np.linspace(.25,.90,14):
        xyz=pelvis*(1-u)+chest*u
        grid.append(measure_section(v,f,xyz[2],xyz[:2]))
    valid=[(i,r) for i,r in enumerate(grid) if r["status"]=="ok"]
    if valid:
        idx,waist=min(valid,key=lambda ir:ir[1]["length_m"])
        waist=dict(waist,sample_index=idx,at_band_edge=idx in (0,len(grid)-1))
    else:waist={"status":"no_valid_slice","length_m":None}
    hip=measure_section(v,f,pelvis[2],pelvis[:2])
    return {"measurements_m":lengths,"landmarks_m":{n:p.tolist() for n,p in j.items()},
            "waist_proxy":waist,"pelvis_plane_proxy":hip,
            "waist_scan":[{k:v for k,v in r.items() if k!="contour_xy_m"} for r in grid]}
