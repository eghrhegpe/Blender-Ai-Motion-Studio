#!/usr/bin/env python3
"""Check native GLB geometry and tick footprint against the actual polygonal annulus."""
import sys,math,json,zipfile
from pathlib import Path
from collections import Counter
from glb_helpers import glb,accessor
root=Path(sys.argv[1] if len(sys.argv)>1 else 'result')
d,b=glb(root/'final.glb')
with zipfile.ZipFile(root/'final.arcd') as z:
    assert z.testzip() is None and z.read('registration/model.glb')==(root/'final.glb').read_bytes()
def node_geometry(n):
    assert n['rotation'][0]==n['rotation'][2]==0
    qy,qw=n['rotation'][1::2]
    c=qw*qw-qy*qy
    s=2*qy*qw
    tx,ty,tz=n['translation']
    p=d['meshes'][n['mesh']]['primitives'][0]
    src=accessor(d,b,p['attributes']['POSITION'])
    v=[(c*x+s*z+tx,y+ty,-s*x+c*z+tz) for x,y,z in
       (tuple(q*s for q,s in zip(point,n['scale'])) for point in src)]
    idx=[k for k, in accessor(d,b,p['indices'])]
    faces=[idx[i:i+3] for i in range(0,len(idx),3)]
    edges=Counter()
    for i,j,k in faces:
        a,t,u=v[i],v[j],v[k]
        aa,bb=[tuple(a-b for a,b in zip(x,a)) for x in (t,u)]
        assert sum((aa[l]*bb[m]-aa[m]*bb[l])**2 for l,m in [(0,1),(1,2),(2,0)])>1e-20
        for i,j in [(i,j),(j,k),(k,i)]:
            edges[tuple(sorted((v[i],v[j])))]+=1
    return v,faces,edges,p['material']
nodes=d['nodes']
assert len(nodes)==49 and len({n['extras']['arachnePart']['id'] for n in nodes})==49
v,faces,edges,mat=node_geometry(nodes[0])
top=max(y for x,y,z in v)
ir,orr=min(math.hypot(x,z) for x,y,z in v),max(math.hypot(x,z) for x,y,z in v)
assert abs(ir-.070)<1e-8 and abs(orr-.090)<1e-8 and abs(top-.004)<1e-8
# Convex outer polygon: apothem derived from ring's maximum angular gap.
angles=sorted(set(round(math.atan2(z,x)%(2*math.pi),6) for x,y,z in v if math.hypot(x,z)>.08))
gaps=[(j-i)%(2*math.pi) for i,j in zip(angles,angles[1:]+angles[:1])]
apothem=orr*math.cos(max(gaps)/2)
metrics={'parts':len(nodes),'ring_triangles':len(faces),'ring_edge_usage':dict(Counter(edges.values())),
         'outer_diameter_mm':orr*2000,'bore_diameter_mm':ir*2000,'ring_axial_mm':(top-min(y for x,y,z in v))*1000,
         'ring_outer_facet_apothem_mm':apothem*1000,'ring_outer_max_chord_sagitta_mm':(orr-apothem)*1000}
assert set(edges.values())=={2}
tot=len(faces)
maxerrors=Counter()
for i,n in enumerate(nodes[1:]):
    v,f,e,mat=node_geometry(n); tot+=len(f)
    assert set(e.values())=={2} and mat==(1 if i%4==0 else 2)
    a=math.tau*i/48
    c,s=math.cos(a),math.sin(a)
    r=[x*c+z*s for x,y,z in v]
    w=[-x*s+z*c for x,y,z in v]
    yy=[y for x,y,z in v]
    measures={'radial_length':(max(r)-min(r),.012 if i%4==0 else .006),
              'radial_outer':(max(r),.088),'tangential_center':((max(w)+min(w))/2,0),
              'tangential_width':(max(w)-min(w),.0016),
              'axial_height':(max(yy)-min(yy),.0015),'axial_lower':(min(yy),top)}
    for k,(val,exp) in measures.items():
        assert abs(val-exp)<1e-8,(i,k,val,exp)
        maxerrors[k]=max(maxerrors[k],1000*abs(val-exp))
    # Entire convex tick footprint, not just vertices, is radially supported.
    assert min(r)>ir and max(math.hypot(x,z) for x,y,z in v)<apothem
print(json.dumps(dict(**metrics,ring_outer_segments=round(math.tau/max(gaps)),total_triangles=tot,
                        major=12,minor=36,supported=48,tick_errors_mm=dict(maxerrors)),indent=2))
