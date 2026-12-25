"""Where does the quad body's UV drift sit? Classify faces by angle error.

Outputs a JSON cross-tab (curvature, UV seam, planarity, region) and a
false-colour render of the error bands.
"""
import bpy, json, sys, math
import numpy as np
from pathlib import Path

argv = sys.argv[sys.argv.index('--') + 1:]
out = Path(argv[0]).resolve()
out.mkdir(parents=True, exist_ok=True)
render = '--render' in argv

obj = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and 'quads' in o.name)
me = obj.data
uv = me.uv_layers.active.data
mw = obj.matrix_world

# UV seam edges: an edge keyed by (vertex, uv) used by exactly one face.
def loop_key(p, i):
    li = p.loop_indices[i % len(p.loop_indices)]
    return (me.loops[li].vertex_index, round(uv[li].uv.x, 6), round(uv[li].uv.y, 6))

uv_edge_count = {}
for p in me.polygons:
    for i in range(len(p.loop_indices)):
        k = tuple(sorted([loop_key(p, i), loop_key(p, i + 1)]))
        uv_edge_count[k] = uv_edge_count.get(k, 0) + 1

def face_err(p):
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

# neighbour normals -> curvature proxy
normals = [p.normal.copy() for p in me.polygons]
vfaces = {}
for p in me.polygons:
    for v in p.vertices:
        vfaces.setdefault(v, []).append(p.index)
curv = [0.0] * len(me.polygons)
for p in me.polygons:
    nb = set()
    for v in p.vertices:
        nb.update(vfaces[v])
    nb.discard(p.index)
    worst = 0.0
    for j in nb:
        worst = max(worst, math.degrees(normals[p.index].angle(normals[j])))
    curv[p.index] = worst

rows = []
for p in me.polygons:
    err = face_err(p)
    pts = [mw @ me.vertices[v].co for v in p.vertices]
    c = sum(pts, pts[0] * 0) / len(pts)
    # planarity: max distance of the 4 corners from the face plane
    n = p.normal
    plan = max(abs((q - p.center).dot(n)) for q in pts) / max(math.sqrt(p.area), 1e-9)
    seam = any(uv_edge_count[tuple(sorted([loop_key(p, i), loop_key(p, i + 1)]))] == 1
               for i in range(len(p.loop_indices)))
    if c.x < -0.055:
        region = 'handle'
    elif c.x > 0.085 and c.z > 0.045:
        region = 'spout'
    elif c.z < 0.012:
        region = 'base'
    elif c.z > 0.098:
        region = 'rim'
    else:
        region = 'body'
    rows.append({'err': err, 'curv': curv[p.index], 'plan': plan, 'seam': seam,
                 'region': region, 'area': p.area})

def summarize(key):
    groups = {}
    for r in rows:
        groups.setdefault(r[key], []).append(r)
    outg = {}
    for k, g in groups.items():
        e = np.array([x['err'] for x in g])
        outg[str(k)] = {'faces': len(g), 'mean_err': round(float(e.mean()), 2),
                        'gt10_pct': round(float((e > 10).mean() * 100), 2)}
    return outg

# planarity quintiles
pla = np.array([r['plan'] for r in rows])
q = np.quantile(pla, [0.2, 0.4, 0.6, 0.8])
def plan_bucket(v):
    return 'Q1' if v <= q[0] else 'Q2' if v <= q[1] else 'Q3' if v <= q[2] else 'Q4' if v <= q[3] else 'Q5'
for r in rows:
    r['plan_q'] = plan_bucket(r['plan'])
    r['curv_bucket'] = '<10' if r['curv'] < 10 else '10-30' if r['curv'] < 30 else '30-60' if r['curv'] < 60 else '60+'

err = np.array([r['err'] for r in rows])
rep = {
    'faces': len(rows),
    'err_p50_p90_p95_max': [round(float(x), 2) for x in np.percentile(err, [50, 90, 95, 100])],
    'gt10_pct': round(float((err > 10).mean() * 100), 2),
    'gt20_pct': round(float((err > 20).mean() * 100), 2),
    'by_planarity_quintile': summarize('plan_q'),
    'by_curvature': summarize('curv_bucket'),
    'by_region': summarize('region'),
    'by_uv_seam': summarize('seam'),
    'corr_err_planarity': round(float(np.corrcoef(err, pla)[0, 1]), 3),
    'corr_err_curvature': round(float(np.corrcoef(err, [r['curv'] for r in rows])[0, 1]), 3),
}
json.dump(rep, open(out / 'uv-error-analysis.json', 'w'), indent=1, ensure_ascii=False)
print('ANALYSIS', json.dumps(rep, ensure_ascii=False))

if render:
    bands = [(0, 2, (0.05, 0.1, 0.5, 1)), (2, 5, (0.05, 0.5, 0.85, 1)), (5, 10, (0.1, 0.8, 0.2, 1)),
             (10, 20, (0.95, 0.75, 0.05, 1)), (20, 999, (0.9, 0.05, 0.05, 1))]
    for lo, hi, col in bands:
        m = bpy.data.materials.new(f'band{lo}')
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        em = nt.nodes.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = col
        em.inputs['Strength'].default_value = 1.0
        outn = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(em.outputs[0], outn.inputs['Surface'])
        me.materials.append(m)
    base = len(me.materials) - len(bands)
    for p, r in zip(me.polygons, rows):
        e = r['err']
        idx = next(i for i, (lo, hi, _) in enumerate(bands) if lo <= e < hi)
        p.material_index = base + idx
    for o in bpy.context.view_layer.objects:
        o.hide_set(o is not obj)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.resolution_x = 900
    sc.render.resolution_y = 760
    sc.eevee.taa_render_samples = 24
    if sc.world is None:
        sc.world = bpy.data.worlds.new('W')
    sc.world.use_nodes = True
    sc.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.02, 0.02, 0.02, 1)
    cd = bpy.data.cameras.new('c')
    cam = bpy.data.objects.new('c', cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.type = 'ORTHO'
    cd.ortho_scale = 0.34
    xs = [mw @ v.co for v in me.vertices]
    cx = (min(v.x for v in xs) + max(v.x for v in xs)) / 2
    for name, ang in (('front', 0), ('back', math.pi)):
        cam.location = (cx + 1.2 * math.sin(ang), -1.2 * math.cos(ang), 0.06)
        cam.rotation_euler = (math.pi / 2, 0, ang)
        sc.render.filepath = str(out / f'error-{name}.png')
        bpy.ops.render.render(write_still=True)
    print('RENDERED', out)