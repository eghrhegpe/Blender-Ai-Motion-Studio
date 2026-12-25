"""Probe two repairs for the warped faces: fall back to triangles, or subdivide once.

Both variants start from the rebuilt quad body and touch only the faces whose
worst interior-angle error is above a threshold.
"""
import bpy, bmesh, json, sys, math
import numpy as np
from pathlib import Path

argv = sys.argv[sys.argv.index('--') + 1:]
out = Path(argv[0]).resolve()
threshold = float(argv[1]) if len(argv) > 1 else 10.0
out.mkdir(parents=True, exist_ok=True)

src = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and 'quads' in o.name)


def face_err(me, p, uv):
    lps = list(p.loop_indices)
    pts = [me.vertices[me.loops[i].vertex_index].co for i in lps]
    uvs = [(uv[i].uv.x, uv[i].uv.y) for i in lps]
    e = 0.0
    for i in range(len(pts)):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        ua, ub, uc = uvs[i - 1], uvs[i], uvs[(i + 1) % len(uvs)]
        v1, v2 = a - b, c - b
        if v1.length < 1e-9 or v2.length < 1e-9:
            continue
        w1 = np.array([ua[0] - ub[0], ua[1] - ub[1]])
        w2 = np.array([uc[0] - ub[0], uc[1] - ub[1]])
        n1, n2 = np.linalg.norm(w1), np.linalg.norm(w2)
        if n1 < 1e-12 or n2 < 1e-12:
            continue
        e = max(e, abs(math.degrees(v1.angle(v2) - math.acos(max(-1, min(1, w1.dot(w2) / (n1 * n2)))))))
    return e


def stats(obj, label):
    me = obj.data
    uv = me.uv_layers.active.data
    errs = [face_err(me, p, uv) for p in me.polygons]
    a = np.array(errs)
    kinds = {}
    for p in me.polygons:
        kinds[len(p.vertices)] = kinds.get(len(p.vertices), 0) + 1
    return {'label': label, 'faces': len(a), 'face_kinds': kinds,
            'err_p50': round(float(np.percentile(a, 50)), 2),
            'err_p90': round(float(np.percentile(a, 90)), 2),
            'err_p95': round(float(np.percentile(a, 95)), 2),
            'err_max': round(float(a.max()), 2),
            'gt10_pct': round(float((a > 10).mean() * 100), 2),
            'gt20_pct': round(float((a > 20).mean() * 100), 2)}


def duplicate(name):
    ob = src.copy()
    ob.data = src.data.copy()
    ob.name = name
    bpy.context.collection.objects.link(ob)
    for o in bpy.context.view_layer.objects:
        o.hide_set(o is not ob)
    ob.hide_set(False)
    return ob


base = stats(src, 'as-is')

# variant A: triangulate warped faces
a_obj = duplicate('variant-tri')
me = a_obj.data
uv = me.uv_layers.active.data
warped = [p.index for p in me.polygons if face_err(me, p, uv) > threshold]
bm = bmesh.new()
bm.from_mesh(me)
bm.faces.ensure_lookup_table()
targets = [bm.faces[i] for i in warped]
bmesh.ops.triangulate(bm, faces=targets, quad_method='BEAUTY', ngon_method='BEAUTY')
bm.to_mesh(me)
bm.free()
me.update()
a_stat = stats(a_obj, 'triangulated')

# variant B: subdivide warped faces once
b_obj = duplicate('variant-subdiv')
me = b_obj.data
uv = me.uv_layers.active.data
warped = [p.index for p in me.polygons if face_err(me, p, uv) > threshold]
bm = bmesh.new()
bm.from_mesh(me)
bm.faces.ensure_lookup_table()
edges = set()
for i in warped:
    edges.update(bm.faces[i].edges)
bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=1, use_grid_fill=True)
bm.to_mesh(me)
bm.free()
me.update()
b_stat = stats(b_obj, 'subdivided')

report = {'threshold_deg': threshold, 'warped_faces': len(warped), 'base': base,
          'variant_triangulated': a_stat, 'variant_subdivided': b_stat}
json.dump(report, open(out / 'repair-probe.json', 'w'), indent=1, ensure_ascii=False)
print('PROBE', json.dumps(report, ensure_ascii=False))
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'repair-probe.blend'))