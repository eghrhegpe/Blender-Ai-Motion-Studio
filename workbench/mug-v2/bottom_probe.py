import bpy, math, sys, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
pts = np.array([list(M @ v.co) for v in me.vertices])
print('evaluated', len(pts), 'bbox', pts.min(0).round(3), pts.max(0).round(3), flush=True)
r = np.hypot(pts[:, 0], pts[:, 1])
z = pts[:, 2]
for z0 in (0.0, 0.02, 0.05, 0.1, 0.2, 0.333, 0.5, 1.0, 1.5, 1.9):
    band = (z >= z0) & (z < z0 + 0.03) & (r > 0.5) & (pts[:, 0] < 0.6)
    if band.sum() < 8:
        print('z', z0, 'n', int(band.sum()))
        continue
    ang = np.arctan2(pts[band, 1], pts[band, 0])
    rr = r[band]
    bins = np.floor((ang + math.pi) / (2 * math.pi) * 64).astype(int) % 64
    vals = np.array([rr[bins == k].mean() if (bins == k).any() else np.nan for k in range(64)])
    print('z', z0, 'n', int(band.sum()), 'r mean', round(float(np.nanmean(vals)), 4),
          'p2p', round(float(np.nanmax(vals) - np.nanmin(vals)), 5), flush=True)
