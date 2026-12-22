import bpy, sys, math, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
V = np.array([list(M @ v.co) for v in me.vertices])
# vertices near +X axis, y within +/- 0.08, x>0.8, z>1.85
sel = (np.abs(V[:,1])<0.12) & (V[:,0]>0.8) & (V[:,2]>1.85)
pts = V[sel]
order = np.lexsort((pts[:,2], pts[:,0]))
for p in pts[order]:
    print('  r %.3f z %.3f y %.3f' % (math.hypot(p[0],p[1]), p[2], p[1]))
# face normals near rim
print('POLYS near rim:')
for p in me.polygons:
    c = M @ np.array(p.center)
    if c[2] > 1.97 and abs(c[1])<0.15 and c[0]>0.8:
        n = M.to_3x3() @ p.normal
        print('  c r %.3f z %.3f n (%.2f,%.2f,%.2f) nverts %d area %.5f' % (math.hypot(c[0],c[1]), c[2], n[0], n[1], n[2], len(p.vertices), p.area))
