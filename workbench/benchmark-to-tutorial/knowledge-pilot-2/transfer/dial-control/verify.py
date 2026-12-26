#!/usr/bin/env python3
"""Read-only geometry audit of the GLB extracted from the actual native archive."""
import collections, json, math, pathlib, struct, sys, zipfile
out=pathlib.Path(sys.argv[1])
blob=(out/'final.glb').read_bytes()
with zipfile.ZipFile(out/'final.arcd') as z:
    assert blob==z.read('registration/model.glb')
magic,version,whole,json_size,json_type=struct.unpack_from('<4sIIII',blob)
assert (magic,version,whole,json_type)==(b'glTF',2,len(blob),0x4E4F534A)
doc=json.loads(blob[20:20+json_size])
bin_size,bin_type=struct.unpack_from('<II',blob,20+json_size)
assert bin_type==0x004E4942
data=blob[28+json_size:28+json_size+bin_size]

def accessor(i):
    a=doc['accessors'][i]; v=doc['bufferViews'][a['bufferView']]
    offset=v.get('byteOffset',0)+a.get('byteOffset',0)
    code={5121:'B',5123:'H',5125:'I',5126:'f'}[a['componentType']]
    n={'SCALAR':1,'VEC3':3}[a['type']]
    fmt='<'+code*n
    stride=v.get('byteStride',struct.calcsize(fmt))
    return [struct.unpack_from(fmt,data,offset+j*stride) for j in range(a['count'])]

def transform(n,p):
    if 'matrix' in n:
        m=n['matrix']
        return tuple(sum(m[4*j+i]*p[j] for j in range(3))+m[12+i] for i in range(3))
    x,y,z,w=n.get('rotation',[0,0,0,1])
    a,b,c=[i*j for i,j in zip(p,n.get('scale',[1,1,1]))]
    u,v,s=(2*(y*c-z*b),2*(z*a-x*c),2*(x*b-y*a))
    r=(a+w*u+y*s-z*v,b+w*v+z*u-x*s,c+w*s+x*v-y*u)
    return tuple(i+j for i,j in zip(r,n.get('translation',[0,0,0])))

def positions(n,prim):
    return [transform(n,p) for p in accessor(prim['attributes']['POSITION'])]

nodes={n['name']:n for n in doc['nodes'] if 'mesh' in n}
assert len(nodes)==49 and len(doc['nodes'])==49
def one(n):
    pp=doc['meshes'][n['mesh']]['primitives']
    assert len(pp)==1
    p=pp[0]
    return positions(n,p), p
def span(v):return max(v)-min(v)
def close(a,b,tol=0.00001): assert abs(a-b)<tol,(a,b)

ring=n=nodes['Meridian brass annulus']
rp,p=one(ring)
dist=[math.hypot(x,z) for x,y,z in rp]
rs=sorted(set(round(x,7) for x in dist))
assert len(rs)==2,rs
close(rs[0],.07);close(rs[1],.09)
ys=[y for x,y,z in rp]
close(min(ys),-.004);close(max(ys),.004)
assert len(set(round(y,7) for y in ys))==2
outer=sorted(set(round(math.atan2(z,x)%(2*math.pi),6) for (x,y,z),r in zip(rp,dist) if r>.08))
gap=max(b-a for a,b in zip(outer,outer[1:]+[outer[0]+2*math.pi]))
outer_min=min(r for r in dist if r>.08)*math.cos(gap/2)
bore_max=max(r for r in dist if r<.08)
def topology(vertices, prim):
    weld={tuple(round(x,7) for x in p) for p in vertices}
    qs=[tuple(round(x,7) for x in p) for p in vertices]
    ix=[i[0] for i in accessor(prim['indices'])]
    edges=collections.Counter()
    direction=collections.Counter()
    for a,b,c in zip(ix[::3],ix[1::3],ix[2::3]):
        for u,v in ((a,b),(b,c),(c,a)):
            assert qs[u]!=qs[v]
            x,y=sorted((qs[u],qs[v]))
            edges[x,y]+=1
            direction[x,y]+=1 if (qs[u],qs[v])==(x,y) else -1
    assert set(edges.values())=={2},collections.Counter(edges.values())
    assert not any(direction.values())
    return dict(welded_vertices=len(weld),edges=len(edges),triangles=len(ix)//3)
ringtop=topology(rp,p)
ringmat=p['material']
rows=[]
for i in range(48):
    major=i%4==0
    name=f'Tick {i:02d} '+('major' if major else 'minor')
    pp,p=one(nodes[name])
    assert p['material']!=ringmat
    angle=math.radians(i*7.5)
    cs,sn=math.cos(angle),math.sin(angle)
    radial=[x*cs+z*sn for x,y,z in pp]
    tangential=[-x*sn+z*cs for x,y,z in pp]
    axial=[y for x,y,z in pp]
    close(span(radial),.012 if major else .006)
    close(max(radial),.088)
    close(span(tangential),.0016)
    close((max(tangential)+min(tangential))/2,0)
    close(min(axial),.004);close(max(axial),.0055)
    assert min(radial)>bore_max and max(math.hypot(x,z) for x,y,z in pp)<outer_min
    assert p['material']==1-ringmat
    topology(pp,p)
    cent=(min(radial)+max(radial))/2
    rows.append(dict(name=name,angle_degrees=i*7.5,radial_length_mm=1000*span(radial),
      radial_outer_end_mm=1000*max(radial),width_mm=1000*span(tangential),
      base_y_mm=1000*min(axial),height_mm=1000*span(axial),center_radius_mm=1000*cent,
      bore_clearance_mm=1000*(min(radial)-bore_max),
      outer_clearance_mm=1000*(outer_min-max(math.hypot(x,z) for x,y,z in pp))))
outcome=dict(editable_nodes=len(nodes),distinct_meshes=len({n['mesh'] for n in nodes.values()}),
    ring_topology=ringtop, ring_vertex_radii_mm=[1000*x for x in rs],
    outer_apothem_lower_bound_mm=1000*outer_min,
    ring_height_mm=1000*span(ys),major=12,minor=36,
    minimum_inner_support_margin_mm=min(r['bore_clearance_mm'] for r in rows),
    minimum_outer_support_margin_mm=min(r['outer_clearance_mm'] for r in rows),
    materials=doc['materials'],ticks=rows)
(out/'geometry.audit.json').write_text(json.dumps(outcome,indent=2)+'\n')
print(json.dumps({k:v for k,v in outcome.items() if k!='ticks'},indent=2))
