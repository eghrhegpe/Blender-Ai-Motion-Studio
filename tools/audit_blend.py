import bpy, bmesh, json, sys, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
blend, outjson = sys.argv[-3], sys.argv[-2]
tag = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=blend)
objects=[o for o in bpy.data.objects if o.type=='MESH']
def bm_of(ob, disable_solidify=False):
    saved={}
    if disable_solidify:
        for m in ob.modifiers:
            if m.type=='SOLIDIFY':
                saved[m.name]=m.show_viewport; m.show_viewport=False
        bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    ev=ob.evaluated_get(dg)
    me=ev.to_mesh()
    bm=bmesh.new(); bm.from_mesh(me)
    bm.transform(ob.matrix_world)
    bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    ev.to_mesh_clear()
    for m in ob.modifiers:
        if m.name in saved: m.show_viewport=saved[m.name]
    bpy.context.view_layer.update()
    return bm
def components(bm):
    parent={v.index:v.index for v in bm.verts}
    def find(a):
        while parent[a]!=a:
            parent[a]=parent[parent[a]]; a=parent[a]
        return a
    for e in bm.edges:
        a,b=find(e.verts[0].index),find(e.verts[1].index)
        if a!=b: parent[b]=a
    return len({find(v.index) for v in bm.verts if v.link_faces})
def boundary_loops(bm):
    bedges=[e for e in bm.edges if len(e.link_faces)==1]
    adj={}
    for e in bedges:
        for v in e.verts: adj.setdefault(v,[]).append(e)
    seen=set(); loops=[]
    for e in bedges:
        if e in seen: continue
        stack=[e]; seen.add(e); es=[]
        while stack:
            x=stack.pop(); es.append(x)
            for v in x.verts:
                for n in adj[v]:
                    if n not in seen: seen.add(n); stack.append(n)
        vs={v for ed in es for v in ed.verts}
        degs=sorted(len({ed for ed in adj[v]}) for v in vs)
        xs=[v.co for v in vs]
        lo=Vector((min(p.x for p in xs),min(p.y for p in xs),min(p.z for p in xs)))
        hi=Vector((max(p.x for p in xs),max(p.y for p in xs),max(p.z for p in xs)))
        loops.append(dict(edges=len(es),verts=len(vs),center=[round(x,4) for x in (lo+hi)/2],size=[round(x,4) for x in (hi-lo)],deg_ok=all(d==2 for d in degs)))
    return bedges,loops
def self_intersections(bm):
    verts=[v.co.copy() for v in bm.verts]
    polys=[[v.index for v in f.verts] for f in bm.faces]
    tree=BVHTree.FromPolygons(verts,polys,all_triangles=False)
    pairs=tree.overlap(tree)
    strict=[]
    for i,j in pairs:
        if i>=j: continue
        if set(polys[i]).intersection(polys[j]): continue
        strict.append((i,j))
    return tree, len(pairs), len(strict), strict[:10]
def thickness(tree,bm):
    ds=[]
    for f in bm.faces:
        c=f.calc_center_median(); n=f.normal.copy()
        o=c+n*5e-5
        hit=tree.ray_cast(o,-n,0.08)
        if hit and hit[0] is not None:
            d=(hit[0]-o).length
            if d>3e-4: ds.append(d)
    if not ds: return None
    ds.sort(); n=len(ds)
    return dict(samples=n,median=round(ds[n//2],5),p10=round(ds[int(n*.1)],5),p90=round(ds[int(n*.9)],5),min=round(ds[0],5),max=round(ds[-1],5),within_2_6mm=round(sum(0.002<=d<=0.006 for d in ds)/n,3),within_1_3mm=round(sum(0.001<=d<=0.003 for d in ds)/n,3))
def metrics(ob,disable=False):
    bm=bm_of(ob,disable)
    bedges,loops=boundary_loops(bm)
    tree,pairs,strict,strict_sample=self_intersections(bm)
    nonman=sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
    loose=sum(1 for e in bm.edges if len(e.link_faces)==0)
    bm.normal_update()
    vol=bm.calc_volume(signed=True)
    area=sum(f.calc_area() for f in bm.faces)
    xs=[v.co for v in bm.verts]
    lo=[min(p[k] for p in xs) for k in range(3)]; hi=[max(p[k] for p in xs) for k in range(3)]
    V,E,F=len(bm.verts),len(bm.edges),len(bm.faces)
    res=dict(verts=V,edges=E,faces=F,euler=V-E+F,components=components(bm),boundary_edges=len(bedges),boundary_loops=len(loops),loops=loops,
             nonmanifold_edges=nonman,loose_edges=loose,volume=round(vol,6),area=round(area,5),
             bbox=dict(lo=[round(x,4) for x in lo],hi=[round(x,4) for x in hi],size=[round(hi[k]-lo[k],4) for k in range(3)]),
             self_overlap_pairs=pairs,self_intersections_nonadjacent=strict,self_sample=strict_sample,
             thickness=thickness(tree,bm) if not disable else None)
    bm.free()
    return res, tree
report=dict(tag=tag,blend=blend,objects={},cross_object_overlaps={})
trees={}
for ob in objects:
    m,tree=metrics(ob)
    report['objects'][ob.name]=m; trees[ob.name]=tree
    if any(mod.type=='SOLIDIFY' for mod in ob.modifiers):
        pm,_=metrics(ob,disable=True)
        report['objects'][ob.name]['pre_solidify']=pm
names=list(trees)
for i in range(len(names)):
    for j in range(i+1,len(names)):
        a,b=names[i],names[j]
        pairs=trees[a].overlap(trees[b])
        if pairs:
            report['cross_object_overlaps'][a+' / '+b]=len(pairs)
open(outjson,'w',encoding='utf8').write(json.dumps(report,ensure_ascii=False,indent=2))
print('AUDIT_OK',outjson)
