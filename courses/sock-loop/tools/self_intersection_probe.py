import bpy, bmesh, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
blend = sys.argv[sys.argv.index('--')+1]
bpy.ops.wm.open_mainfile(filepath=blend)
dg = bpy.context.evaluated_depsgraph_get()
for ob in bpy.context.scene.objects:
    if ob.type != 'MESH': continue
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    vs = [ob.matrix_world @ v.co for v in bm.verts]
    tris = [tuple(v.index for v in f.verts) for f in bm.faces]
    tree = BVHTree.FromPolygons(vs, tris)
    pairs = tree.overlap(tree)
    adj = set()
    hit = []
    for a,b in pairs:
        if a>=b: continue
        if set(tris[a]) & set(tris[b]): continue
        hit.append((a,b))
    print('OBJ', ob.name, 'verts', len(vs), 'tris', len(tris), 'nonadjacent overlaps', len(hit))
    if hit:
        pts = []
        for a,b in hit:
            c = sum((vs[i] for i in tris[a]), Vector())/3
            pts.append((c.x,c.y,c.z))
        arr = np.array(pts)
        print('  overlap centroid bbox', arr.min(0).round(4), arr.max(0).round(4))
        # cluster by z bands
        zs = arr[:,2]
        for lo in np.arange(0, 0.45, 0.05):
            n = int(((zs>=lo)&(zs<lo+0.05)).sum())
            if n: print(f'   z[{lo:.2f},{lo+0.05:.2f}): {n}')
        ys = arr[:,1]
        for lo in np.arange(-0.16, 0.08, 0.04):
            n = int(((ys>=lo)&(ys<lo+0.04)).sum())
            if n: print(f'   y[{lo:.2f},{lo+0.04:.2f}): {n}')
    ev.to_mesh_clear()
