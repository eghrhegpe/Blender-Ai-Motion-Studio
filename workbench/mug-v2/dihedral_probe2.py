import bpy, sys, math, bmesh, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
V = {v.index: np.array(list(M @ v.co)) for v in bm.verts}
angles = []
for e in bm.edges:
    if len(e.link_faces) == 2:
        f1, f2 = e.link_faces
        d = float(np.clip(np.array(f1.normal) @ np.array(f2.normal), -1, 1))
        a = math.degrees(math.acos(d))
        p = (V[e.verts[0].index] + V[e.verts[1].index]) / 2
        angles.append((a, p.tolist()))
vals = np.array([a for a, _ in angles])
print("ALL max %.1f p99 %.1f" % (vals.max(), np.percentile(vals, 99)), flush=True)
body = [(a, p) for a, p in angles if p[2] < 1.86]
bv = np.array([a for a, _ in body])
print("z<1.86 edges", len(bv), "max %.1f p99 %.1f p95 %.1f" % (bv.max(), np.percentile(bv, 99), np.percentile(bv, 95)), flush=True)
for th in (20, 25, 30, 35, 40):
    print("  >", th, int((bv > th).sum()), flush=True)
for a, p in sorted(body, reverse=True)[:15]:
    print("  sharp %.1f at %s" % (a, np.round(p, 3).tolist()), flush=True)
h = [(a, p) for a, p in angles if p[0] > 1.05 and 0.2 < p[2] < 1.75]
hv = np.array([a for a, _ in h])
print("handle edges", len(hv), "max %.1f p99 %.1f" % (hv.max(), np.percentile(hv, 99)), flush=True)
