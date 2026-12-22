"""Native-size body reference waist fit; not part of the formal course."""
from collections import defaultdict
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit_geometry import _measure, _pair_seam, _points, _rings, _smooth, _write_world_points

EPS = 1e-6


def section_loops(points, triangles, z):
    """Intersect triangles with a horizontal plane and trace closed contours."""
    if any(abs(float(p[2])-z)<1e-8 for p in points):
        raise ValueError("slice meets a raw vertex; declare a nearby nondegenerate slice")
    nodes, adj, edges = {}, defaultdict(set), set()
    for tri in triangles:
        hits = []
        for i,j in zip(tri,(*tri[1:],tri[0])):
            a,b=points[i],points[j]
            h1,h2=a[2]-z,b[2]-z
            if (h1<0)==(h2<0):
                continue
            t=h1/(h1-h2)
            q=(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]))
            key=tuple(round(v/EPS) for v in q)
            nodes.setdefault(key,q); hits.append(key)
        if not hits:
            continue
        if len(hits)!=2 or hits[0]==hits[1]:
            raise ValueError("degenerate section segment")
        a,b=hits
        edge=tuple(sorted(hits))
        if edge in edges:
            raise ValueError("duplicate section segment")
        edges.add(edge); adj[a].add(b); adj[b].add(a)
    if not adj or any(len(ns)!=2 for ns in adj.values()):
        raise ValueError("expected disjoint closed section rings")
    rings=[]; unseen=set(adj)
    while unseen:
        first=min(unseen); prev,cur=first,min(adj[first])
        ring=[nodes[first]]; unseen.remove(first)
        while cur!=first:
            if cur not in unseen:
                raise ValueError("revisited section segment before closure")
            ring.append(nodes[cur]); unseen.remove(cur)
            prev,cur=cur,next(iter(adj[cur]-{prev}))
        rings.append(ring)
    return rings


def _edges(loop):
    return zip(loop,(*loop[1:],loop[0]))


def _area(loop):
    return abs(sum(x*v-y*u for (x,y),(u,v) in _edges(loop)))/2.


def _ray(loop,center,direction):
    ox,oy=center; dx,dy=direction
    out=[]
    for a,b in _edges(loop):
        ax,ay=a[0]-ox,a[1]-oy
        bx,by=b[0]-ox,b[1]-oy
        h1,h2=dx*ay-dy*ax,dx*by-dy*bx
        if (h1>0)==(h2>0):
            continue
        t=h1/(h1-h2)
        k=dx*(ax+(bx-ax)*t)+dy*(ay+(by-ay)*t)
        if k>EPS:
            out.append(k)
    return sorted(out)


def choose_center(loops,x=0.):
    """Largest closed contour crossing the declared midsagittal X line."""
    candidates=[]
    for loop in loops:
        y0=min(y for _,y in loop)-1.
        distances=_ray(loop,(x,y0),(0.,1.))
        if not distances:
            continue
        if len(distances)%2:
            raise ValueError("ambiguous midsagittal crossings")
        a,b=max(zip(distances[::2],distances[1::2]),key=lambda q:q[1]-q[0])
        candidates.append((_area(loop),loop,(x,y0+(a+b)/2.)))
    if not candidates:
        raise ValueError("no closed torso section crosses the declared midsagittal line")
    _,loop,center=max(candidates,key=lambda q:q[0])
    return loop,center


def _outline(loop,center,theta):
    roots=_ray(loop,center,(math.cos(theta),math.sin(theta)))
    if len(roots)%2!=1:
        raise ValueError("radial sample does not start inside the selected contour")
    return roots[-1],len(roots)


def torso_section(obj,z,mid_x):
    mesh=obj.data; mesh.calc_loop_triangles()
    loops=section_loops(_points(obj),[tuple(t.vertices) for t in mesh.loop_triangles],z)
    loop,center=choose_center(loops,mid_x)
    info={"z_m":z,"center_xy":center,"rings_total":len(loops),
          "contour_vertices":len(loop),"perimeter_m":sum(math.dist(a,b) for a,b in _edges(loop)),
          "span_xy_m":[max(p[i] for p in loop)-min(p[i] for p in loop) for i in (0,1)]}
    return loop,center,info


def fit_body(body_obj,waist_z,ease=.010,mode="fit",mid_x=0.):
    """Fit current skirt; static positions baseline, leak leaves band unadapted."""
    if mode not in {"fit","static","leak","envelope"} or not all(math.isfinite(x) for x in (waist_z,ease,mid_x)) or not 0<=ease<=.04:
        raise ValueError("expected explicit finite waist Z, 0..40mm radial ease, and known mode")
    body=bpy.context.scene.objects["Skirt_Main"]
    band=bpy.context.scene.objects["Skirt_Waistband"]
    skirt_points,band_points=map(_points,(body,band))
    hem,top=_rings(body,skirt_points); base,upper=_rings(band,band_points)
    mapping=_pair_seam(skirt_points,top,band_points,base)
    n=top["vertices"]
    source_center=sum((skirt_points[i] for i in top["vertex_list"]),Vector((0,0,0)))/n
    before=_measure(skirt_points,band_points,hem,top,base,upper,mapping)
    torso,center,info=torso_section(body_obj,waist_z,mid_x)
    target_center=Vector((*center,waist_z))
    samples=[]
    for i in top["vertex_list"]:
        p=skirt_points[i]-source_center
        angle=math.atan2(p.y,p.x)%math.tau
        radius,roots=_outline(torso,center,angle)
        samples.append((angle,(radius+ease)/p.xy.length-1.,roots))
    samples.sort()
    if any(samples[j][0]-samples[j-1][0]<1e-7 for j in range(1,len(samples))):
        raise ValueError("skirt waist angular samples must be unique")
    cyclic=[(samples[-1][0]-math.tau,*samples[-1][1:]),*samples,
            (samples[0][0]+math.tau,*samples[0][1:])]

    # Only the upper 140 mm (pelvis region), not the entire skirt.
    # Every extra radius is justified by a measured slice at that height.
    section_cache={}
    grew=[]
    def fit_one(point,*,on_band):
        p=point-source_center
        ang=math.atan2(p.y,p.x)%math.tau
        lo,hi=next((a,b) for a,b in zip(cyclic,cyclic[1:]) if a[0]<=ang<=b[0])
        f=(ang-lo[0])/(hi[0]-lo[0])
        stretch=lo[1]+(hi[1]-lo[1])*f
        depth=-p.z/before["body_length_m"]
        effect=1. if on_band else 1.-_smooth(depth/.65)
        if mode=="static" or mode=="leak" and on_band:
            effect=0.
        factor=1.+effect*stretch
        if mode=="envelope" and -.14<=p.z<=.04+EPS:
            z=target_center.z+p.z
            # Exact float is the key: do not round body height to force a hit.
            if z not in section_cache:
                section_cache[z]=torso_section(body_obj,z,mid_x)[0]
            radius,_=_outline(section_cache[z],center,ang)
            extra=max(0.,radius+ease-p.xy.length*factor)
            grew.append(extra)
            factor+=extra/p.xy.length
        return target_center+Vector((p.x*factor,p.y*factor,p.z))

    next_skirt=[fit_one(p,on_band=False) for p in skirt_points]
    next_band=[fit_one(p,on_band=True) for p in band_points]
    if mode in {"fit","envelope"}:
        for i,j in mapping.items():
            next_band[j]=next_skirt[i].copy()
    _write_world_points(body,next_skirt); _write_world_points(band,next_band)
    bpy.context.view_layer.update()
    after=_measure(_points(body),_points(band),hem,top,base,upper,mapping)
    return {"mode":mode,"reference":info,"ease_m":ease,"before":before,"after":after,
            "matched_vertices":n,"matched_edges":top["edges"],
            "multi_hit_waist_rays":sum(row[2]>1 for row in samples),
            "extra_radius_max_mm":max(grew,default=0.)*1000,
            "extra_section_count":len(section_cache),
            "scope":"radial outer envelope; ease is not signed surface distance"}
