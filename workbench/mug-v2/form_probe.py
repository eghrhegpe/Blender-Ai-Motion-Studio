import bpy, sys, math, numpy as np
from collections import defaultdict

bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
V = np.array([list(M @ v.co) for v in me.vertices])
tris = []
for lt in me.loop_triangles:
    tris.append(tuple(lt.vertices))
tris = np.array(tris, int)
print('evaluated V/T', len(V), len(tris), 'bbox', V.min(0).round(3), V.max(0).round(3), flush=True)


def dihedral(tris, V):
    # directed edge -> opposite vertex; face normal
    a = V[tris[:, 0]]; b = V[tris[:, 1]]; c = V[tris[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    n[ok] /= ln[ok, None]
    edges = {}
    for fi, t in enumerate(tris):
        for k in range(3):
            u, w = t[k], t[(k + 1) % 3]
            key = (u, w) if u < w else (w, u)
            edges.setdefault(key, []).append(fi)
    angles = []
    for key, fs in edges.items():
        if len(fs) == 2:
            d = float(np.clip(n[fs[0]] @ n[fs[1]], -1, 1))
            ang = math.degrees(math.acos(d))
            angles.append((ang, key[0], key[1]))
    return angles

ang = dihedral(tris, V)
vals = np.array([a[0] for a in ang])
print('dihedral edges', len(vals), 'max', round(float(vals.max()), 2), 'p99', round(float(np.percentile(vals, 99)), 2), 'p999', round(float(np.percentile(vals, 99.9)), 2), flush=True)
for th in (20, 30, 35, 40, 45, 60):
    print('  >', th, int((vals > th).sum()), flush=True)
# top sharp edges with midpoint
top = sorted(ang, reverse=True)[:12]
for a_, u, w in top:
    mid = (V[u] + V[w]) / 2
    print('  sharp %.1f at %s' % (a_, np.round(mid, 3).tolist()), flush=True)


def slice_loops(axis, at):
    k = 'XYZ'.index(axis)
    segs = []
    for t in tris:
        p = V[list(t)]
        d = p[:, k] - at
        if (d > 0).all() or (d < 0).all():
            continue
        pts = []
        for i in range(3):
            j = (i + 1) % 3
            if (d[i] <= 0 < d[j]) or (d[j] <= 0 < d[i]):
                tt = d[i] / (d[i] - d[j])
                pts.append(p[i] + tt * (p[j] - p[i]))
        if len(pts) == 2:
            segs.append((pts[0], pts[1]))
    # link segments by quantized endpoints
    def key(p):
        return tuple(np.round(p, 5))
    adj = defaultdict(list)
    for i, (a_, b_) in enumerate(segs):
        adj[key(a_)].append((i, b_))
        adj[key(b_)].append((i, a_))
    used = set()
    loops = []
    for i, (a_, b_) in enumerate(segs):
        if i in used:
            continue
        used.add(i)
        loop = [a_, b_]
        cur = b_
        while True:
            nxt = None
            for j, other in adj[key(cur)]:
                if j not in used:
                    used.add(j); nxt = other; break
            if nxt is None:
                break
            loop.append(nxt); cur = nxt
        loops.append(np.array(loop))
    return loops

for at in (0.25, 0.5, 0.8, 1.0, 1.2, 1.5, 1.8, 1.95):
    loops = slice_loops('Z', at)
    info = []
    for loop in loops:
        c = loop[:, :2].mean(0)
        r = np.hypot(loop[:, 0] - c[0], loop[:, 1] - c[1])
        if len(loop) < 8:
            info.append((len(loop), round(float(r.mean()), 3)))
            continue
        mean = r.mean()
        dev = np.abs(r - mean) / mean
        info.append((len(loop), round(float(mean), 4), round(float(dev.max()), 5), round(float(np.sqrt((dev ** 2).mean())), 5)))
    print('slice z=%.2f loops:' % at, info, flush=True)
