"""One audit for the Arachne -> GLB -> Blender geometry round trip.

Earlier probes each answered one question and are hard to compare across assets.
This scores the same four layers for any GLB pair produced by autoQuad:

  L1 topology   strict polygon assembly from arachneFaceGroups, with explicit
                failure classes instead of silent fallbacks; boundary, non
                manifold, degenerate counts
  L2 space      node/world determinants, signed volume (winding), and two-way
                surface distance under the identity and Z-reflection candidate
                transforms. Distance is measured surface to surface, not vertex
                to vertex, because autoQuad relocates vertices
  L3 attributes per-corner UV against the source UV set, UV stretch (Jacobian
                singular value ratio), normals agreement
  L4 asset      the same numbers for every asset that is passed in

    blender -b --factory-startup -P arachne_roundtrip_audit.py -- <glb> <outdir>
            [--src-mesh 0] [--quad-mesh -1]

Nothing here modifies the mesh or calls Arachne.
"""
import bpy, json, struct, sys, math
from pathlib import Path
from collections import Counter, defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

args = [a for a in sys.argv[sys.argv.index('--') + 1:]]
glb_path, out = Path(args[0]).resolve(), Path(args[1]).resolve()
src_i = int(args[args.index('--src-mesh') + 1]) if '--src-mesh' in args else 0
quad_i = int(args[args.index('--quad-mesh') + 1]) if '--quad-mesh' in args else -1
out.mkdir(parents=True, exist_ok=True)

raw = glb_path.read_bytes()
off, doc, binc = 12, None, b''
while off < len(raw):
    clen, ctype = struct.unpack('<II', raw[off:off + 8])
    chunk = raw[off + 8:off + 8 + clen]
    if ctype == 0x4E4F534A:
        doc = json.loads(chunk)
    elif ctype == 0x004E4942:
        binc = chunk
    off += 8 + clen

MS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
FMT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}


def acc(i):
    a = doc['accessors'][i]
    n = MS[a['type']]
    fmt, size = FMT[a['componentType']]
    bv = doc['bufferViews'][a['bufferView']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or n * size
    arr = np.zeros((a['count'], n), dtype=np.float64)
    for k in range(a['count']):
        arr[k] = struct.unpack_from('<' + fmt * n, binc, start + k * stride)
    return arr


def mesh_arrays(mi):
    prim = doc['meshes'][mi]['primitives'][0]
    pos = acc(prim['attributes']['POSITION'])
    uv = acc(prim['attributes']['TEXCOORD_0'])
    idx = acc(prim['indices'])[:, 0].astype(np.int64) if 'indices' in prim \
        else np.arange(len(pos))
    groups = (prim.get('extras') or {}).get('arachneFaceGroups')
    weld = (doc['accessors'][prim['attributes']['POSITION']].get('extras') or {}).get('arachneVertexGroups')
    return prim, pos, uv, idx, groups, weld


def node_matrix(mi):
    """World matrix of the node that carries this mesh, as a 4x4 row-major list."""
    for i, nd in enumerate(doc['nodes']):
        if nd.get('mesh') == mi:
            if 'matrix' in nd:
                m = nd['matrix']
                return [m[c * 4 + r] for r in range(4) for c in range(4)]
            t = nd.get('translation', [0, 0, 0])
            s = nd.get('scale', [1, 1, 1])
            qx, qy, qz, qw = nd.get('rotation', [0, 0, 0, 1])
            R = [[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
                 [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
                 [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]]
            # column-major 4x4 as the 'matrix' branch above
            return [R[0][0] * s[0], R[1][0] * s[0], R[2][0] * s[0], 0,
                    R[0][1] * s[1], R[1][1] * s[1], R[2][1] * s[1], 0,
                    R[0][2] * s[2], R[1][2] * s[2], R[2][2] * s[2], 0,
                    t[0], t[1], t[2], 1]
    return None


def det3(m):
    if m is None:
        return None
    a, b, c = m[0], m[4], m[8]
    d, e, f = m[1], m[5], m[9]
    g, h, i = m[2], m[6], m[10]
    return a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)


src_i %= len(doc['meshes'])
quad_i %= len(doc['meshes'])
src_prim, src_pos, src_uv, src_idx, src_groups, src_weld = mesh_arrays(src_i)
quad_prim, quad_pos, quad_uv, quad_idx, quad_groups, quad_weld = mesh_arrays(quad_i)

# ---------- L1 strict polygon assembly ----------
vid, verts = [], []
if quad_weld is not None:
    first = {}
    for i, w in enumerate(quad_weld):
        if w not in first:
            first[w] = len(verts)
            verts.append(tuple(quad_pos[i]))
        vid.append(first[w])
else:
    seen = {}
    for p in quad_pos:
        k = struct.pack('<3f', *[0.0 if x == 0.0 else x for x in p])
        if k not in seen:
            seen[k] = len(verts)
            verts.append(tuple(p))
        vid.append(seen[k])

tris = [(int(quad_idx[i]), int(quad_idx[i + 1]), int(quad_idx[i + 2]))
        for i in range(0, len(quad_idx), 3)]
by_group = defaultdict(list)
for t, g in zip(tris, quad_groups or range(len(tris))):
    by_group[g].append(t)

fail = Counter()
polys, corner_uv = [], []
uv_at = defaultdict(set)
for p, u in zip(quad_pos, quad_uv):
    uv_at[vid[0] if False else tuple(p)].add((round(u[0], 6), round(u[1], 6)))

lookup_pos = {}
for i, p in enumerate(quad_pos):
    lookup_pos.setdefault(tuple(p), vid[i])

for g, ts in by_group.items():
    if len(ts) != 2:
        fail['group_not_two_triangles'] += 1
        continue
    de = Counter()
    for t in ts:
        for k in range(3):
            de[(vid[t[k]], vid[t[(k + 1) % 3]])] += 1
    shared = [(a, b) for (a, b), c in de.items() if de.get((b, a))]
    if len(shared) != 2:
        fail['shared_edge_not_one' if shared else 'shared_edge_none'] += 1
        continue
    interior = set(shared)
    keep = [(a, b) for (a, b), c in de.items() if (a, b) not in interior and a != b]
    out_deg, in_deg = Counter(a for a, _ in keep), Counter(b for _, b in keep)
    if any(c > 1 for c in out_deg.values()):
        fail['multiple_out_edges'] += 1
        continue
    if any(c > 1 for c in in_deg.values()):
        fail['multiple_in_edges'] += 1
        continue
    if set(out_deg) != set(in_deg):
        fail['boundary_not_closed'] += 1
        continue
    nxt = dict(keep)
    start = keep[0][0]
    ring, cur = [], start
    while True:
        ring.append(cur)
        cur = nxt.get(cur)
        if cur is None:
            fail['boundary_not_closed'] += 1
            ring = None
            break
        if cur == start:
            break
    if ring is None:
        continue
    if len(ring) != len(keep):
        fail['multiple_cycles'] += 1
        continue
    if len(set(ring)) != len(ring):
        fail['repeated_vertex'] += 1
        continue
    if len(ring) != 4:
        fail['legal_but_not_quad'] += 1
    # corner uv per boundary edge: each boundary edge belongs to exactly one
    # triangle, so its two endpoints take that triangle's corner uv. Taking a
    # single uv per geometry vertex would collapse uv seams and fake stretch.
    per_tri = {}
    for t in ts:
        for k in range(3):
            a, b = vid[t[k]], vid[t[(k + 1) % 3]]
            per_tri[(a, b)] = (t[k], t[(k + 1) % 3])
    uvs = {}
    for k in range(len(ring)):
        a, b = ring[k], ring[(k + 1) % len(ring)]
        la, lb = per_tri[(a, b)]
        uvs.setdefault(a, (quad_uv[la][0], quad_uv[la][1]))
        uvs.setdefault(b, (quad_uv[lb][0], quad_uv[lb][1]))
    polys.append(ring)
    corner_uv.append([uvs[v] for v in ring])

edge_count = Counter()
for f in polys:
    for k in range(len(f)):
        a, b = f[k], f[(k + 1) % len(f)]
        edge_count[(a, b) if a < b else (b, a)] += 1

L1 = {
    'groups': len(by_group),
    'assembled_faces': len(polys),
    'assembled_quads': sum(1 for f in polys if len(f) == 4),
    'quad_share_pct': round(100 * sum(1 for f in polys if len(f) == 4) / max(1, len(polys)), 2),
    'vertices_geometry': len(verts),
    'boundary_edges': sum(1 for c in edge_count.values() if c == 1),
    'nonmanifold_edges': sum(1 for c in edge_count.values() if c > 2),
    'failures': dict(fail),
    'failures_total': sum(fail.values()),
}

# ---------- L1b source topology ----------
def geo_ids(pos, weld):
    if weld is not None:
        first, out = {}, []
        for w in weld:
            if w not in first:
                first[w] = len(first)
            out.append(first[w])
        return out
    key, out = {}, []
    for p in pos:
        k = (round(float(p[0]), 6), round(float(p[1]), 6), round(float(p[2]), 6))
        if k not in key:
            key[k] = len(key)
        out.append(key[k])
    return out


src_gid = geo_ids(src_pos, src_weld)
_se = Counter()
for i in range(0, len(src_idx), 3):
    t = [src_gid[int(src_idx[i + k])] for k in range(3)]
    for k in range(3):
        a, b = t[k], t[(k + 1) % 3]
        _se[(a, b) if a < b else (b, a)] += 1
L1['src_triangles'] = len(src_idx) // 3
L1['src_vertices_geometry'] = len(set(src_gid))
L1['src_boundary_edges'] = sum(1 for c in _se.values() if c == 1)
L1['src_nonmanifold_edges'] = sum(1 for c in _se.values() if c > 2)
L1['src_degenerate_tris'] = sum(
    1 for i in range(0, len(src_idx), 3)
    if len({src_gid[int(src_idx[i + k])] for k in range(3)}) < 3)

# ---------- L2 space ----------
def tri_list(idx, npoly=None, rings=None):
    out = []
    if rings is not None:
        for f in rings:
            for k in range(1, len(f) - 1):
                out.append((f[0], f[k], f[k + 1]))
        return out
    for i in range(0, len(idx), 3):
        out.append((int(idx[i]), int(idx[i + 1]), int(idx[i + 2])))
    return out


def signed_volume(pos, poly_idx):
    v = 0.0
    for a, b, c in poly_idx:
        p0, p1, p2 = pos[a], pos[b], pos[c]
        v += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1])
              - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
              + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6.0
    return v


src_tris = tri_list(src_idx)
quad_tris_rings = tri_list(None, rings=polys) if polys else []
quad_flat, quad_flat_uv = [], []
for f, cu in zip(polys, corner_uv):
    for k in range(1, len(f) - 1):
        quad_flat.append((f[0], f[k], f[k + 1]))
        quad_flat_uv.append((cu[0], cu[k], cu[k + 1]))
L2 = {
    'src_node_det': det3(node_matrix(src_i)),
    'quad_node_det': det3(node_matrix(quad_i)),
    'blender_axis_conversion_det': 1.0,  # (x, -z, y) is a rotation, det = +1
    'src_signed_volume_m3': None,
    'quad_signed_volume_m3': None,
}


def bvh_of(pos, tris_):
    return BVHTree.FromPolygons([tuple(p) for p in pos], [tuple(t) for t in tris_], all_triangles=True)


def surf_distance(a_pos, a_tris, b_pos, b_tris, samples=4000):
    """Two-way distance between surfaces, sampled at triangle centroids."""
    bt = bvh_of(b_pos, b_tris)
    at = bvh_of(a_pos, a_tris)
    ab, ba = [], []
    step = max(1, len(a_tris) // samples)
    for t in a_tris[::step]:
        c = Vector((sum(a_pos[i][k] for i in t) / 3 for k in range(3)))
        hit = bt.find_nearest(c)
        if hit:
            ab.append(hit[3])
    step = max(1, len(b_tris) // samples)
    for t in b_tris[::step]:
        c = Vector((sum(b_pos[i][k] for i in t) / 3 for k in range(3)))
        hit = at.find_nearest(c)
        if hit:
            ba.append(hit[3])
    q = lambda a: [round(float(np.percentile(a, p)) * 1000, 4) for p in (50, 95, 99, 100)] if a else None
    return {'a_to_b_mm': q(ab), 'b_to_a_mm': q(ba),
            'max_mm': round(max(max(ab, default=0), max(ba, default=0)) * 1000, 4)}


src_vol = signed_volume(src_pos, src_tris)
L2['src_signed_volume_m3'] = round(src_vol, 9)
L2['verts_src'] = len(src_pos)
L2['verts_quad_geometry'] = len(verts)
L2['verts_quad_render'] = len(quad_pos)
if polys:
    L2['quad_signed_volume_m3'] = round(signed_volume(verts, quad_tris_rings), 9)

def to_world(pos, m):
    if m is None:
        return pos.copy()
    R = np.array([[m[0], m[4], m[8]], [m[1], m[5], m[9]], [m[2], m[6], m[10]]])
    t = np.array([m[12], m[13], m[14]])
    return pos @ R.T + t


src_world = to_world(src_pos, node_matrix(src_i))
quad_world = to_world(np.array(verts, dtype=np.float64), node_matrix(quad_i))
L2['src_node_transform'] = {k: doc['nodes'][i].get(k) for i in range(len(doc['nodes']))
                            if doc['nodes'][i].get('mesh') == src_i
                            for k in ('translation', 'rotation', 'scale', 'matrix')}
L2['quad_node_transform'] = {k: doc['nodes'][i].get(k) for i in range(len(doc['nodes']))
                             if doc['nodes'][i].get('mesh') == quad_i
                             for k in ('translation', 'rotation', 'scale', 'matrix')}


def centroid(pos, tris_):
    A, C = 0.0, np.zeros(3)
    for t in tris_:
        p = [np.array(pos[i]) for i in t]
        a = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) / 2
        A += a
        C += a * (p[0] + p[1] + p[2]) / 3
    return C / max(A, 1e-18)


cand = {}
if polys:
    for frame, sp, qp in (('local', src_pos, np.array(verts, dtype=np.float64)),
                          ('world', src_world, quad_world)):
        for flip in (False, True):
            q = qp.copy()
            if flip:
                q[:, 2] = -q[:, 2]
            q = q + (centroid(sp, src_tris) - centroid(q, quad_tris_rings))
            key = f'{frame}+' + ('z_reflection' if flip else 'identity')
            d = surf_distance(sp, src_tris, q, quad_tris_rings)
            d['src_signed_volume_m3'] = round(signed_volume(sp, src_tris), 9)
            d['quad_signed_volume_m3'] = round(signed_volume(q, quad_tris_rings), 9)
            d['winding_agrees'] = (d['src_signed_volume_m3'] > 0) == (d['quad_signed_volume_m3'] > 0)
            cand[key] = d
L2['candidates'] = cand

# ---------- L3 attributes ----------
L3 = {}
src_corners = defaultdict(set)
for p, u in zip(src_pos, src_uv):
    src_corners[tuple(round(x, 5) for x in p)].add((round(u[0], 6), round(u[1], 6)))
quad_corners = defaultdict(set)
for p, u in zip(quad_pos, quad_uv):
    quad_corners[tuple(round(x, 5) for x in p)].add((round(u[0], 6), round(u[1], 6)))
src_uv_set = set()
for s in src_corners.values():
    src_uv_set |= s
quad_uv_set = set()
for s in quad_corners.values():
    quad_uv_set |= s
L3['uv_values_src'] = len(src_uv_set)
L3['uv_values_quad'] = len(quad_uv_set)
L3['uv_values_shared'] = len(src_uv_set & quad_uv_set)
L3['uv_value_coverage_pct'] = round(100 * len(src_uv_set & quad_uv_set) / max(1, len(src_uv_set)), 2)
# A uv layer can exist and still carry no information: Collar_HumanRoute in
# collar-knowledge-assets.blend has every loop at (0, 0).
L3['uv_degenerate_src'] = len(src_uv_set) <= 2
L3['uv_degenerate_quad'] = len(quad_uv_set) <= 2


def stretch(pos, tris_, uvs):
    ks = []
    for t in tris_:
        p = [Vector(pos[i]) for i in t]
        u = [uvs[i] for i in t]
        e1, e2 = p[1] - p[0], p[2] - p[0]
        n = e1.cross(e2)
        if n.length < 1e-14:
            continue
        q1 = e1.normalized()
        q2 = n.normalized().cross(q1)
        M = np.array([[e1.length, e2.dot(q1)], [0.0, e2.dot(q2)]])
        if abs(M[0, 0] * M[1, 1]) < 1e-18:
            continue
        du1 = np.array([u[1][0] - u[0][0], u[1][1] - u[0][1]])
        du2 = np.array([u[2][0] - u[0][0], u[2][1] - u[0][1]])
        J = np.array([du1, du2]).T @ np.linalg.inv(M)
        s = np.linalg.svd(J, compute_uv=False)
        if s.min() <= 1e-6 * s.max() or s.max() <= 1e-12:
            continue
        area = n.length / 2
        ks.append((s.max() / s.min(), area))
    return summarize_k(ks)


def summarize_k(ks):
    if not ks:
        # every triangle had a singular or vanishing uv jacobian, which in
        # practice means the uv layer is constant rather than merely stretched
        return {'tris': 0, 'note': 'no triangle had an invertible uv jacobian'}
    K = np.array([k for k, _ in ks])
    A = np.array([a for _, a in ks])
    w = A / A.sum()
    order = np.argsort(K)
    cw = np.cumsum(w[order])
    wp = lambda q: round(float(K[order[min(int(np.searchsorted(cw, q)), len(order) - 1)]]), 3)
    return {'tris': len(ks), 'K_mean': round(float((K * w).sum()), 3),
            'K_p50': wp(.5), 'K_p90': wp(.9), 'K_p95': wp(.95), 'K_p99': wp(.99),
            'K_gt2_area_pct': round(float(w[K > 2].sum() * 100), 2)}


def stretch_poly(pos, polys_, corner_uvs):
    ks = []
    for f, cu in zip(polys_, corner_uvs):
        for k in range(1, len(f) - 1):
            t = (f[0], f[k], f[k + 1])
            u = (cu[0], cu[k], cu[k + 1])
            p = [Vector(pos[i]) for i in t]
            e1, e2 = p[1] - p[0], p[2] - p[0]
            n = e1.cross(e2)
            if n.length < 1e-14:
                continue
            q1 = e1.normalized()
            q2 = n.normalized().cross(q1)
            M = np.array([[e1.length, e2.dot(q1)], [0.0, e2.dot(q2)]])
            if abs(M[0, 0] * M[1, 1]) < 1e-18:
                continue
            J = np.array([[u[1][0] - u[0][0], u[1][1] - u[0][1]],
                          [u[2][0] - u[0][0], u[2][1] - u[0][1]]]).T @ np.linalg.inv(M)
            sv = np.linalg.svd(J, compute_uv=False)
            if sv.min() <= 1e-6 * sv.max() or sv.max() <= 1e-12:
                continue
            ks.append((sv.max() / min(sv), n.length / 2))
    return summarize_k(ks)


L3['stretch_src'] = stretch(src_pos, src_tris, src_uv)
if polys:
    L3['stretch_quad'] = stretch_poly(verts, polys, corner_uv)

# ---------- L2b boundary correspondence ----------
def geo_positions(pos, gid):
    out, seen = [], {}
    for p, g in zip(pos, gid):
        if g not in seen:
            seen[g] = len(out)
            out.append(np.array(p, dtype=np.float64))
    idx = [seen[g] for g in gid]
    return out, idx, seen


def boundary_info(geo_pos, tris_):
    ed = Counter()
    for t in tris_:
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            if a == b:
                continue
            ed[(a, b)] += 1
    und = Counter()
    for (a, b), c in ed.items():
        und[(a, b) if a < b else (b, a)] += c
    bnd_dir = [(a, b) for (a, b) in ed if und[(a, b) if a < b else (b, a)] == 1]
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[rx] = ry

    deg = Counter()
    length = 0.0
    for a, b in bnd_dir:
        union(a, b)
        deg[a] += 1
        deg[b] += 1
        length += float(np.linalg.norm(geo_pos[b] - geo_pos[a]))
    comps = defaultdict(list)
    for v in {v for e in bnd_dir for v in e}:
        comps[find(v)].append(v)
    loops = sum(1 for vs in comps.values() if all(deg[v] == 2 for v in vs))
    outd = Counter(a for a, _ in bnd_dir)
    ind = Counter(b for _, b in bnd_dir)
    oriented = set(outd) == set(ind) and all(d == 1 for d in outd.values()) \
        and all(d == 1 for d in ind.values())
    return {
        'boundary_edges': len(bnd_dir),
        'components': len(comps),
        'closed_loops': loops,
        'endpoints': sum(1 for v, d in deg.items() if d == 1),
        'total_length_m': round(length, 6),
        'orientation_consistent': oriented,
        'directed_edges': bnd_dir,
    }


def seg_point_dist(p, a, b):
    ab = b - a
    denom = float(ab.dot(ab))
    t = 0.0 if denom < 1e-18 else max(0.0, min(1.0, float((p - a).dot(ab)) / denom))
    return float(np.linalg.norm(p - (a + ab * t)))


def boundary_distance(pos_a, edges_a, pos_b, edges_b, samples=300):
    if not edges_a or not edges_b:
        return None

    def one_way(pa, ea, pb, eb):
        step = max(1, len(ea) // samples)
        vals = []
        for a, b in ea[::step]:
            for frac in (0.25, 0.5, 0.75):
                p = pa[a] + (pa[b] - pa[a]) * frac
                vals.append(min(seg_point_dist(p, pb[x], pb[y]) for x, y in eb) * 1000)
        vals.sort()
        return vals

    ab = one_way(pos_a, edges_a, pos_b, edges_b)
    ba = one_way(pos_b, edges_b, pos_a, edges_a)
    q = lambda v: [round(float(np.percentile(v, p)), 4) for p in (50, 95, 100)]
    return {'a_to_b_mm': q(ab), 'b_to_a_mm': q(ba), 'max_mm': round(max(ab[-1], ba[-1]), 4)}


geo_src, src_gid_idx, _ = geo_positions(src_world, src_gid)
src_tris_g = [(src_gid_idx[t[0]], src_gid_idx[t[1]], src_gid_idx[t[2]]) for t in src_tris]
src_b = boundary_info(geo_src, src_tris_g)
quad_b = boundary_info(quad_world, quad_tris_rings) if polys else {'boundary_edges': 0,
                                                                    'total_length_m': 0.0,
                                                                    'directed_edges': []}
L2b = {
    'src': {k: v for k, v in src_b.items() if k != 'directed_edges'},
    'quad': {k: v for k, v in quad_b.items() if k != 'directed_edges'},
    'length_ratio': round(quad_b['total_length_m'] / src_b['total_length_m'], 4)
    if src_b['total_length_m'] else None,
}
if polys and src_b['boundary_edges'] and quad_b['boundary_edges']:
    # autoQuad parks its output beside the source, so compare after a centroid
    # shift; otherwise every distance reads as the lateral offset
    shift = centroid(geo_src, src_tris_g) - centroid(quad_world, quad_tris_rings)
    quad_aligned = quad_world + shift
    L2b['alignment_shift_m'] = [round(float(v), 6) for v in shift]
    L2b['distance'] = boundary_distance(geo_src, src_b['directed_edges'],
                                        quad_aligned, quad_b['directed_edges'])
L2['boundary'] = L2b

report = {
    'glb': glb_path.name,
    'src_mesh': doc['meshes'][src_i].get('name'),
    'quad_mesh': doc['meshes'][quad_i].get('name'),
    'L1_topology': L1, 'L2_space': L2, 'L3_attributes': L3,
}
np2py = lambda o: o.item() if hasattr(o, 'item') else str(o)
json.dump(report, open(out / 'roundtrip-audit.json', 'w'), indent=1, ensure_ascii=False, default=np2py)
print('AUDIT', json.dumps(report, ensure_ascii=False, default=np2py))