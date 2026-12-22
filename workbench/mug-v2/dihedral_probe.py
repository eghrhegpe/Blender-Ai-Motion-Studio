import bpy, sys, math, bmesh, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
V = {}
for v in bm.verts:
    V[v.index] = np.array(list(M @ v.co))
angles=[]
for e in bm.edges:
    if len(e.link_faces)==2:
        f1,f2=e.link_faces
        d=float(np.clip(np.array(f1.normal)@np.array(f2.normal),-1,1))
        a=math.degrees(math.acos(d))
        p=(V[e.verts[0].index]+V[e.verts[1].index])/2
        angles.append((a,p.tolist()))
vals=np.array([a for a,_ in angles])
print('poly dihedral edges',len(vals),'max',round(float(vals.max()),2),'p99',round(float(np.percentile(vals,99)),2),'p999',round(float(np.percentile(vals,99.9)),2), flush=True)
for th in (20,30,35,40,45,60):
    print('  >',th,int((vals>th).sum()), flush=True)
for a,p in sorted(angles,reverse=True)[:12]:
    print('  sharp %.1f at %s'%(a,np.round(p,3).tolist()), flush=True)
