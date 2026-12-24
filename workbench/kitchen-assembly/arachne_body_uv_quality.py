"""Measure the UV that autoQuad produced for the body: distortion, flips, islands, overlap."""
import bpy, json, sys
import numpy as np
from pathlib import Path
from collections import defaultdict

out = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
out.mkdir(parents=True, exist_ok=True)

obj = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and 'quads' in o.name)
me = obj.data
uv = me.uv_layers.active.data
polys = [list(p.loop_indices) for p in me.polygons]
vdim = len(me.vertices)

uv_area, v3_area, stretch, angle_err = [], [], [], []
flipped = zero_uv = 0
uv_min = [1e9, 1e9]
uv_max = [-1e9, -1e9]
edge_owner = defaultdict(list)

for lps in polys:
    uvs = [(uv[i].uv.x, uv[i].uv.y) for i in lps]
    pts = [me.vertices[me.loops[i].vertex_index].co for i in lps]
    a_uv = 0.0
    for i in range(len(uvs)):
        x1, y1 = uvs[i]
        x2, y2 = uvs[(i + 1) % len(uvs)]
        a_uv += x1 * y2 - x2 * y1
    a_uv *= 0.5
    uv_area.append(a_uv)
    v3_area.append(me.polygons[len(uv_area) - 1].area)
    for x, y in uvs:
        uv_min[0] = min(uv_min[0], x); uv_min[1] = min(uv_min[1], y)
        uv_max[0] = max(uv_max[0], x); uv_max[1] = max(uv_max[1], y)
    # 3D normal vs UV winding
    n = me.polygons[len(uv_area) - 1].normal
    if abs(a_uv) < 1e-12:
        zero_uv += 1
    elif a_uv < 0:
        flipped += 1
    # per-edge length ratio
    ratios = []
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        u1, u2 = uvs[i], uvs[(i + 1) % len(uvs)]
        l3 = (p - q).length
        lu = ((u1[0] - u2[0]) ** 2 + (u1[1] - u2[1]) ** 2) ** 0.5
        if l3 > 1e-9:
            ratios.append(lu / l3)
        edge_owner[(me.loops[lps[i]].vertex_index, me.loops[lps[(i + 1) % len(pts)]].vertex_index)].append(len(uv_area) - 1)
    if ratios:
        stretch.append(max(ratios) / max(min(ratios), 1e-12))
    # angle error: interior angles
    for i in range(len(pts)):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        ua, ub, uc = uvs[i - 1], uvs[i], uvs[(i + 1) % len(uvs)]
        v1, v2 = (a - b), (c - b)
        if v1.length < 1e-9 or v2.length < 1e-9:
            continue
        ang3 = v1.angle(v2)
        w1 = np.array([ua[0] - ub[0], ua[1] - ub[1]])
        w2 = np.array([uc[0] - ub[0], uc[1] - ub[1]])
        n1, n2 = np.linalg.norm(w1), np.linalg.norm(w2)
        if n1 < 1e-12 or n2 < 1e-12:
            continue
        angu = np.arccos(np.clip(w1.dot(w2) / (n1 * n2), -1, 1))
        angle_err.append(abs(np.degrees(ang3 - angu)))

uv_area = np.array(uv_area)
v3_area = np.array(v3_area)

# islands: faces sharing an edge whose endpoint UVs match belong together
parent = list(range(len(polys)))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[rb] = ra
uv_by_loop = {i: (uv[i].uv.x, uv[i].uv.y) for i in range(len(uv))}
for lps in polys:
    for i in range(len(lps)):
        pass
# uv seam-aware island by vertex + uv key
key_faces = defaultdict(list)
for fi, lps in enumerate(polys):
    for li in lps:
        v = me.loops[li].vertex_index
        key_faces[(v, round(uv[li].uv.x, 6), round(uv[li].uv.y, 6))].append(fi)
for faces in key_faces.values():
    for f in faces[1:]:
        union(faces[0], f)
islands = len({find(i) for i in range(len(polys))})

# overlap: rasterise each UV triangle into a 512^2 counter
N = 512
count = np.zeros((N, N), dtype=np.int16)
for p in me.polygons:
    lps = list(p.loop_indices)
    tri = [(uv[i].uv.x, uv[i].uv.y) for i in lps]
    tris = [(tri[0], tri[1], tri[2])] if len(tri) == 3 else [(tri[0], tri[1], tri[2]), (tri[0], tri[2], tri[3])]
    for t in tris:
        xs = [pt[0] * N for pt in t]
        ys = [pt[1] * N for pt in t]
        x0, x1 = max(int(min(xs)), 0), min(int(max(xs)) + 1, N)
        y0, y1 = max(int(min(ys)), 0), min(int(max(ys)) + 1, N)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        def edge(ax, ay, bx, by):
            return (bx - ax) * (gy - ay) - (by - ay) * (gx - ax)
        d1 = edge(xs[0], ys[0], xs[1], ys[1])
        d2 = edge(xs[1], ys[1], xs[2], ys[2])
        d3 = edge(xs[2], ys[2], xs[0], ys[0])
        inside = ((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0))
        count[y0:y1, x0:x1] += inside.astype(np.int16)
covered = int((count > 0).sum())
overlap = int((count > 1).sum())

report = {
    'faces': len(polys), 'uv_layer': me.uv_layers.active.name,
    'uv_islands': islands,
    'uv_range': [[round(v, 4) for v in uv_min], [round(v, 4) for v in uv_max]],
    'flipped_faces': flipped, 'zero_uv_area_faces': zero_uv,
    'stretch_p50_p95_max': [round(float(np.percentile(stretch, 50)), 2), round(float(np.percentile(stretch, 95)), 2), round(float(np.max(stretch)), 2)],
    'angle_error_deg_p50_p95_max': [round(float(np.percentile(angle_err, 50)), 2), round(float(np.percentile(angle_err, 95)), 2), round(float(np.max(angle_err)), 2)],
    'uv_raster_pixels_covered_pct': round(100 * covered / (N * N), 2),
    'uv_raster_overlap_pct': round(100 * overlap / (N * N), 3),
    'texel_density_px_per_mm_at_1024': round(1024 * float(np.sqrt((uv_area.sum()) / (v3_area.sum()))), 2),
    'uv_area_sum': round(float(uv_area.sum()), 4),
    'surface_area_m2': round(float(v3_area.sum()), 6),
}
json.dump(report, open(out / 'uv-quality.json', 'w'), indent=1, ensure_ascii=False)
print('UV', json.dumps(report, ensure_ascii=False))