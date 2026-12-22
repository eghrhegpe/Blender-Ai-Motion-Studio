"""Conservative clearance measurements against a closed non-convex body component.

Blender-only experiment helper; no scene or mesh modification. Rigid alignment
must be supplied by the caller. Unknown ray votes are never treated as clear.
"""
from collections import Counter, defaultdict
from pathlib import Path
import math
import sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine.geometry_math import triangles_intersect
from engine.geometry_structure import face_components, orientation_consistent
from fit_pose_probe import _evaluated_surfaces, _surface

RAYS = tuple(Vector(d).normalized() for d in ((1, .173, .319), (.257, 1, .419), (.371, .219, 1)))
CONTACT = 1e-6
STEP = 2e-7


def closed_components(vertices, faces):
    """Return oriented closed components using the shared topology probes."""
    if any(len(set(f))!=len(f) or len(f)<3 or min(f)<0 or max(f)>=len(vertices)
           for f in faces):
        raise ValueError("invalid face indices")
    if not orientation_consistent(faces,closed=True):
        raise ValueError("body surface not consistently oriented and closed")
    _,labels=face_components(faces)
    groups=defaultdict(list)
    for label,face in zip(labels,faces):
        groups[label].append(face)
    return sorted(((sorted({i for face in group for i in face}),group)
                   for group in groups.values()),key=lambda c:-len(c[0]))


def _triangulate_quads(faces):
    if any(len(f) != 4 for f in faces):
        raise ValueError("expected native four-sided reference faces")
    return [t for a,b,c,d in faces for t in ((a,b,c),(a,c,d))]


class BodyClearance:
    def __init__(self, vertices, faces, *, waist_z, leg_z):
        v=np.asarray(vertices,dtype=float)
        if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all():
            raise ValueError("invalid reference coordinates")
        comps=closed_components(v,faces)
        # A component containing a waist and both lower legs must be unique.
        # Use explicit physical height anchors, not bbox-normalised height.
        def covers_body(c):
            p=v[c[0]]
            upper=p[np.abs(p[:,2]-waist_z)<.04]
            lower=p[np.abs(p[:,2]-leg_z)<.06]
            return (len(upper)>0 and len(lower)>0 and upper[:,0].min()<0<upper[:,0].max()
                    and lower[:,0].min()<-.04 and lower[:,0].max()>.04)
        viable=[c for c in comps if covers_body(c)]
        if len(viable)!=1:
            raise ValueError(f"ambiguous torso/legs component, candidates={len(viable)}")
        ids, fs = viable[0]
        self.summary={"component_count":len(comps),"component_sizes":[len(c[0]) for c in comps],
                      "selected_vertices":len(ids),"selected_quads":len(fs),
                      "waist_z_m":waist_z,"leg_z_m":leg_z}
        self.tris=_triangulate_quads(fs)
        indices=np.asarray(self.tris,dtype=np.int64)
        vv=v[indices]
        areas=np.linalg.norm(np.cross(vv[:,1]-vv[:,0],vv[:,2]-vv[:,0]),axis=1)
        if float(areas.min())<1e-14:
            raise ValueError("body has degenerate evaluated triangle")
        self.v=v
        self.tree=BVHTree.FromPolygons([tuple(q) for q in v],self.tris,all_triangles=True)
        self.triangle_coords=[tuple(map(tuple,q)) for q in vv]
        self.triangle_array=vv
        self.fallback_count=0
        self.lo=v[ids].min(axis=0); self.hi=v[ids].max(axis=0)
        self.length=float(np.linalg.norm(self.hi-self.lo))*3

    def _parity(self,p,d):
        p=Vector(p)
        remain=self.length; count=0
        # Body size bounds bound the ray; safeguard against repeated hits.
        for _ in range(128):
            hit, normal, idx, dist=self.tree.ray_cast(p,d,remain)
            if idx is None:
                return bool(count%2)
            if dist is None or dist<0 or abs(normal.dot(d))<1e-7:
                return None
            count+=1
            p=hit+d*STEP
            remain-=dist+STEP
            if remain<=0:
                return bool(count%2)
        return None

    def point(self,p):
        if np.any(p<self.lo-CONTACT) or np.any(p>self.hi+CONTACT):
            return "outside",None
        loc,normal,idx,d=self.tree.find_nearest(Vector(p))
        if idx is None:
            return "unknown",None
        if d<=CONTACT:
            return "contact",float(d)
        votes=[self._parity(p,r) for r in RAYS]
        if None in votes or len(set(votes))!=1:
            # For ambiguous parity only, evaluate the oriented solid angle
            # over the complete closed component independently in float64.
            self.fallback_count+=1
            a,b,c=np.moveaxis(self.triangle_array-np.asarray(p,dtype=float),1,0)
            na,nb,nc=map(lambda x:np.linalg.norm(x,axis=1),(a,b,c))
            det=np.einsum("ij,ij->i",a,np.cross(b,c))
            ab=np.einsum("ij,ij->i",a,b)
            bc=np.einsum("ij,ij->i",b,c)
            ca=np.einsum("ij,ij->i",c,a)
            wind=float(np.arctan2(det,na*nb*nc+ab*nc+bc*na+ca*nb).sum()/(2*math.pi))
            # Integer ±1 means inside irrespective of global orientation;
            # larger winding or a nonintegral sum stays unknown.
            if abs(wind)<1e-3:
                return "outside",float(d)
            if abs(abs(wind)-1)<1e-3:
                return "inside",float(d)
            return "unknown",float(d)
        return ("inside" if votes[0] else "outside"),float(d)

    def measure(self,surface):
        vertices,triangles,bvh=surface
        witnesses={i for i,j in bvh.overlap(self.tree)
                   if triangles_intersect(triangles[i],self.triangle_coords[j])}
        counts=Counter(); depths=[]; margins=[]
        self.fallback_count=0
        for p in vertices:
            label,d=self.point(p); counts[label]+=1
            if label=="inside":
                depths.append(d)
            if label=="outside" and d is not None:
                margins.append(d)
        return {"inside_vertices":counts["inside"],"contact_vertices":counts["contact"],
                "unknown_vertices":counts["unknown"],"intersecting_triangles":len(witnesses),
                "evaluated_vertices":len(vertices),"solid_angle_fallbacks":self.fallback_count,
                "inside_depth_mm": {"max":max(depths)*1e3,"p95":float(np.percentile(depths,95))*1e3} if depths else None,
                "outside_clearance_min_mm":min(margins)*1e3 if margins else None,
                "clear_on_measured_samples":not (witnesses or counts["inside"] or counts["unknown"] or counts["contact"])}

    def measure_skirt(self):
        return {name:self.measure(s) for name,s in _evaluated_surfaces().items()}


def self_test():
    # Outward-oriented 0.2m cube containing the two physical test anchors.
    v=[(-.1,-.1,-.1),(.1,-.1,-.1),(.1,.1,-.1),(-.1,.1,-.1),
       (-.1,-.1,.1),(.1,-.1,.1),(.1,.1,.1),(-.1,.1,.1)]
    f=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    body=BodyClearance(v,f,waist_z=.1,leg_z=-.1)
    inputs={
        "separated": ([(-.03,0,.2),(.03,0,.2),(0,.03,.2)],(0,0)),
        "crossing_vertices_outside": ([(-.2,-.2,0),(.2,-.2,0),(0,.2,0)],(0,1)),
        "fully_inside": ([(-.03,0,0),(.03,0,0),(0,.03,0)],(3,0)),
        "touch": ([(-.03,0,.1),(.03,0,.1),(0,.03,.1)],(0,0))}
    for name,(p,expected) in inputs.items():
        m=body.measure(_surface(p,[(0,1,2)]))
        assert (m["inside_vertices"],m["intersecting_triangles"])==expected,(name,m)
        assert m["unknown_vertices"]==0,(name,m)
        if name=="touch":
            assert m["contact_vertices"]==3 and not m["clear_on_measured_samples"]
    try:
        BodyClearance(v,f[:-1],waist_z=.1,leg_z=-.1)
    except ValueError:
        pass
    else:
        raise AssertionError("open body accepted")
    return len(inputs)+1


if __name__=="__main__":
    print("BODY_CLEARANCE_CONTROLS",self_test())
