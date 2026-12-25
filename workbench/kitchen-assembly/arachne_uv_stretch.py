"""Measure UV stretch the way a renderer sees it: per rendered triangle, not per
polygon corner.

An earlier probe scored each polygon by its largest interior-angle error. That
number is not comparable across triangulated, subdivided and untouched meshes,
because the number of scored polygons and their types change. This measures the
UV Jacobian of every triangle Blender actually draws:

    J = d(u,v) / d(x,y)      (2x2, in the triangle's own tangent frame)
    K = sigma_max / sigma_min, with sigma = singular values of J

K = 1 means no directional stretch. Every triangle is weighted by its 3D area,
degenerate triangles are counted separately instead of being skipped, and the
source and quad meshes are compared at the same surface positions by projecting
source triangle centroids onto the quad surface.

    blender -b <scene.blend> -P arachne_uv_stretch.py -- <outdir> [quad-object] [source-glb]
The source baseline is the Smart UV copy that went into Arachne (a GLB), because
the source .blend has no UV layer at all.
"""
import bpy, json, sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

args = [a for a in sys.argv[sys.argv.index('--') + 1:]]
out = Path(args[0]).resolve()
out.mkdir(parents=True, exist_ok=True)
quad_name = args[1] if len(args) > 1 else 'Arachne body quads'
src_glb = args[2] if len(args) > 2 else None
align = '--align' in args

quad = next((o for o in bpy.context.scene.objects
             if o.type == 'MESH' and o.name.startswith(quad_name)), None)
if quad is None:
    raise SystemExit('no quad object matching ' + quad_name)
if src_glb:
    before_import = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=src_glb)
    new_meshes = [o for o in bpy.context.scene.objects
                  if o not in before_import and o.type == 'MESH']
    if not new_meshes:
        raise SystemExit('source glb has no mesh')
    src = new_meshes[0]
    src_me = src.data
else:
    src = next(o for o in bpy.context.scene.objects
               if o.type == 'MESH' and o.name.startswith('Teapot ceramic body'))
    dg = bpy.context.evaluated_depsgraph_get()
    src_me = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
src_me.calc_loop_triangles()
quad_me = quad.data
quad_me.calc_loop_triangles()


def stretch(me, mw):
    """Return per-rendered-triangle (3D area, K, centroid) in world space."""
    uvd = me.uv_layers.active.data
    rows = []
    degenerate = 0
    for lt in me.loop_triangles:
        li = lt.loops
        p = [mw @ me.vertices[me.loops[i].vertex_index].co for i in li]
        t = [uvd[i].uv for i in li]
        e1, e2 = p[1] - p[0], p[2] - p[0]
        du1 = np.array([t[1].x - t[0].x, t[1].y - t[0].y])
        du2 = np.array([t[2].x - t[0].x, t[2].y - t[0].y])
        area3 = e1.cross(e2).length / 2
        area_uv = abs(du1[0] * du2[1] - du1[1] * du2[0]) / 2
        q1 = e1.normalized() if e1.length > 0 else Vector((1, 0, 0))
        n = e1.cross(e2)
        if n.length < 1e-14 or area3 < 1e-12 or area_uv < 1e-16:
            degenerate += 1
            continue
        n.normalize()
        q2 = n.cross(q1)
        a, b, c = e1.length, e2.dot(q1), e2.dot(q2)
        M = np.array([[a, b], [0.0, c]])
        if abs(a * c) < 1e-18:
            degenerate += 1
            continue
        U = np.array([du1, du2]).T          # columns: du1, du2
        J = U @ np.linalg.inv(M)
        if not np.all(np.isfinite(J)):
            degenerate += 1
            continue
        s = np.linalg.svd(J, compute_uv=False)
        # A near-singular J means the UV triangle is a sliver; its ratio is
        # numerical noise, not a texture defect. Count it, do not score it.
        if s.min() <= 1e-6 * s.max() or s.max() <= 1e-12:
            degenerate += 1
            continue
        rows.append((area3, float(s.max() / s.min()), (p[0] + p[1] + p[2]) / 3, float(s.min())))
    return rows, degenerate


def summarize(rows, degenerate):
    areas = np.array([r[0] for r in rows])
    K = np.array([r[1] for r in rows])
    tot = areas.sum()
    w = areas / tot
    order = np.argsort(K)
    cw = np.cumsum(w[order])
    def wpct(q):
        i = int(np.searchsorted(cw, q))
        return float(K[order[min(i, len(order) - 1)]])
    return {
        'triangles': len(rows), 'degenerate_skipped': degenerate,
        'area_m2': round(float(tot), 8),
        'K_area_weighted_mean': round(float((K * w).sum()), 3),
        'K_p50': round(wpct(.50), 3), 'K_p90': round(wpct(.90), 3),
        'K_p95': round(wpct(.95), 3), 'K_p99': round(wpct(.99), 3),
        'K_max': round(float(K.max()), 3),
        'K_gt2_area_pct': round(float(w[K > 2].sum() * 100), 2),
        'K_gt4_area_pct': round(float(w[K > 4].sum() * 100), 2),
    }


if align:
    # Arachne leaves the quad copy beside the source, so shift it back by AABB
    # before comparing positions.
    sv = [src.matrix_world @ v.co for v in src_me.vertices]
    qv = [quad.matrix_world @ v.co for v in quad_me.vertices]
    quad.location += Vector([min(v[i] for v in sv) - min(v[i] for v in qv) for i in range(3)])
    bpy.context.view_layer.update()
    quad_me = quad.data

src_rows, src_deg = stretch(src_me, src.matrix_world)
quad_rows, quad_deg = stretch(quad_me, quad.matrix_world)
rep = {
    'source_triangle_mesh': summarize(src_rows, src_deg),
    'quad_mesh_rendered_triangles': summarize(quad_rows, quad_deg),
}

# Same-position comparison: every source triangle centroid projected onto the
# quad surface, paired with the K of the quad triangle it lands on.
qt = BVHTree.FromPolygons([quad.matrix_world @ v.co for v in quad_me.vertices],
                          [tuple(t.vertices) for t in quad_me.loop_triangles])
quad_K = [r[1] for r in quad_rows]
src_me.polygons.foreach_get  # no-op keeps linters quiet about unused API
pairs = []
for i, lt in enumerate(src_me.loop_triangles):
    if i >= len(src_rows):
        break
    c = src_rows[i][2]
    hit = qt.find_nearest(c)
    if hit and hit[2] is not None and hit[2] < len(quad_K):
        pairs.append((src_rows[i][0], src_rows[i][1], quad_K[hit[2]]))
if pairs:
    pa = np.array([p[0] for p in pairs])
    ks = np.array([p[1] for p in pairs])
    kq = np.array([p[2] for p in pairs])
    w = pa / pa.sum()
    rep['paired_at_source_centroids'] = {
        'pairs': len(pairs),
        'src_K_area_weighted': round(float((ks * w).sum()), 3),
        'quad_K_area_weighted': round(float((kq * w).sum()), 3),
        'src_K_median': round(float(np.median(ks)), 3),
        'quad_K_median': round(float(np.median(kq)), 3),
        'median_delta': round(float(np.median(kq - ks)), 3),
        'abs_delta_p95': round(float(np.percentile(np.abs(kq - ks), 95)), 3),
        'corr': round(float(np.corrcoef(ks, kq)[0, 1]), 3),
        'quad_K_over_src_ratio_p90': round(float(np.percentile(kq / np.maximum(ks, 1e-9), 90)), 2),
    }
json.dump(rep, open(out / 'uv-stretch.json', 'w'), indent=1, ensure_ascii=False)
print('STRETCH', json.dumps(rep, ensure_ascii=False))