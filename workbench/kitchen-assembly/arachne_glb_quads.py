"""Rebuild Arachne's quad topology straight from its exported GLB.

Arachne writes the polygon grouping into the primitive as
`extras.arachneFaceGroups` (one group id per triangle), but Blender's glTF
importer drops primitive extras, so an ordinary import only ever gives back
triangles. This reads the GLB itself and reassembles the polygons:

  - vertices are welded exactly the way Arachne does it, by float32 bit pattern
    with -0 folded into 0 (see edit_vertex_ids in the Rust sources); no distance
    threshold, so nothing beyond Arachne's own rule gets merged
  - triangles sharing a face group id are stitched into one ring by deleting the
    edges that appear twice inside the group
  - UV is kept per face corner, so a seam stays a UV seam and not a gap

    blender -b -P arachne_glb_quads.py -- <file.glb> <out.blend> [mesh-index]

The mesh index defaults to the last mesh in the file, which is the quad copy.
"""
import bpy, json, struct, sys
from collections import Counter, defaultdict
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

args = [a for a in sys.argv[sys.argv.index('--') + 1:]]
flags = [a for a in args if a.startswith('--')]
pos_args = [a for a in args if not a.startswith('--')]
glb_path, out_path = Path(pos_args[0]).resolve(), Path(pos_args[1]).resolve()
want_mesh = int(pos_args[2]) if len(pos_args) > 2 else None

raw = glb_path.read_bytes()
magic, version, total = struct.unpack('<III', raw[:12])
assert magic == 0x46546C67, 'not a GLB'
off, doc, bin_chunk = 12, None, b''
while off < len(raw):
    clen, ctype = struct.unpack('<II', raw[off:off + 8])
    chunk = raw[off + 8:off + 8 + clen]
    if ctype == 0x4E4F534A:
        doc = json.loads(chunk)
    elif ctype == 0x004E4942:
        bin_chunk = chunk
    off += 8 + clen

MODE_SIZE = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
FMT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}


def read_accessor(i):
    acc = doc['accessors'][i]
    n = MODE_SIZE[acc['type']]
    fmt, size = FMT[acc['componentType']]
    bv = doc['bufferViews'][acc['bufferView']]
    start = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = bv.get('byteStride') or n * size
    out = []
    for k in range(acc['count']):
        base = start + k * stride
        out.append(struct.unpack_from('<' + fmt * n, bin_chunk, base))
    return out


def world_matrix(node_index):
    parents = {}
    for i, nd in enumerate(doc.get('nodes', [])):
        for c in nd.get('children', []):
            parents[c] = i
    m = None
    chain = []
    i = node_index
    while i is not None:
        chain.append(i)
        i = parents.get(i)
    for i in reversed(chain):
        nd = doc['nodes'][i]
        if 'matrix' in nd:
            local = nd['matrix']  # column-major
        else:
            t = nd.get('translation', [0, 0, 0])
            r = nd.get('rotation', [0, 0, 0, 1])
            s = nd.get('scale', [1, 1, 1])
            x, y, z, w = r
            rot = [
                1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0,
                2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0,
                2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0,
                0, 0, 0, 1,
            ]
            local = [
                rot[0] * s[0], rot[1] * s[0], rot[2] * s[0], 0,
                rot[4] * s[1], rot[5] * s[1], rot[6] * s[1], 0,
                rot[8] * s[2], rot[9] * s[2], rot[10] * s[2], 0,
                t[0], t[1], t[2], 1,
            ]
        if m is None:
            m = local[:]
        else:
            a, b = local, m
            m = [sum(a[r + 4 * k] * b[k + 4 * c] for k in range(4)) for r in range(4) for c in range(4)]
    return m or [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def apply(m, p):
    return [sum(m[r + 4 * k] * p[k] for k in range(3)) + m[12 + r] for r in range(3)]


def invert(m):
    from mathutils import Matrix
    M = Matrix([[m[c * 4 + r] for c in range(4)] for r in range(4)])
    inv = M.inverted()
    return [inv[r][c] for c in range(4) for r in range(4)]


# pick the mesh that actually carries quad groups
candidates = [(i, n) for i, n in enumerate(doc['nodes']) if n.get('mesh') is not None]
if want_mesh is None:
    best, best_score = None, (-1, -1)
    for i, nd in candidates:
        prim = doc['meshes'][nd['mesh']]['primitives'][0]
        g = (prim.get('extras') or {}).get('arachneFaceGroups')
        if g is None:
            continue
        sizes = Counter(g)
        # Arachne writes a face group for the source mesh too, where every group
        # holds one triangle. The quad output is the one whose groups hold more
        # than one, so rank by largest group first and only then by count.
        score = (max(sizes.values()), len(sizes))
        if score > best_score:
            best, best_score = i, score
    node_index = best
else:
    node_index = [i for i, nd in candidates if nd['mesh'] == doc['meshes'].index(doc['meshes'][want_mesh])][0]

node = doc['nodes'][node_index]
prim = doc['meshes'][node['mesh']]['primitives'][0]
groups = (prim.get('extras') or {}).get('arachneFaceGroups')
if groups is None:
    raise SystemExit('this primitive has no arachneFaceGroups; nothing to reassemble')
pos = read_accessor(prim['attributes']['POSITION'])
uv = read_accessor(prim['attributes']['TEXCOORD_0'])
idx = [v[0] for v in read_accessor(prim['indices'])] if 'indices' in prim else list(range(len(pos)))
m = world_matrix(node_index)

# Vertex identity: Arachne prefers the weld table it wrote into the accessor
# (arachneVertexGroups) and only falls back to hashing positions when that is
# absent. Using the table matters — hashing positions merges a few vertices the
# table keeps apart, which turns a handful of quads into degenerate triangles.
weld_groups = (doc['accessors'][prim['attributes']['POSITION']].get('extras') or {}).get('arachneVertexGroups')
identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
unit = all(abs(m[i] - identity[i]) < 1e-12 for i in range(16))
vid, verts = [], []
if weld_groups:
    first = {}
    for i, w in enumerate(weld_groups):
        if w not in first:
            first[w] = len(verts)
            p = pos[i]
            q = p if unit else apply(m, p)
            verts.append((q[0], -q[2], q[1]))
        vid.append(first[w])
    weld_source = 'arachneVertexGroups'
else:
    # Arachne's fallback: exact float32 bit pattern, -0 folded into 0.
    seen = {}
    for p in pos:
        key = struct.pack('<3f', *[0.0 if x == 0.0 else x for x in p])
        if key not in seen:
            seen[key] = len(verts)
            q = p if unit else apply(m, p)
            verts.append((q[0], -q[2], q[1]))
        vid.append(seen[key])
    weld_source = 'position-bits'

# The source mesh keeps its own node transform. Arachne bakes that transform
# into the vertices it writes back, so the rebuilt mesh lives in scene space
# while the Blender source object still carries rotation on the object. Align
# to the source node when asked, so the result can replace the source object.
src_node = next((i for i, nd in enumerate(doc['nodes'])
                 if nd.get('mesh') is not None and nd['mesh'] != node['mesh']), None)
src_matrix = world_matrix(src_node) if src_node is not None else None
# keep a world-space copy: the material lookup compares against the source's
# world frame, which is what Arachne bakes into the vertices it writes back
verts_world = [v for v in verts]
if '--align-to-source' in args and src_matrix is not None:
    inv = invert(src_matrix)
    verts = [apply(inv, v) for v in verts]
    aligned = True
else:
    aligned = False

tris = [(idx[i], idx[i + 1], idx[i + 2]) for i in range(0, len(idx), 3)]
by_group = defaultdict(list)
for t, g in zip(tris, groups):
    by_group[g].append(t)

polys, corner_uvs, kinds, group_sizes = [], [], Counter(), Counter()
uv_seam_vertices = 0
refused = Counter()
refused_examples = []
dedup_fallback = 0
coincident_corners = 0


def refuse(g, why):
    """A face group we cannot prove is a simple closed polygon is not built.

    Silently degrading it would produce a face that looks normal and is wrong,
    which is exactly the failure mode this round is trying to remove.
    """
    refused[why] += 1
    if len(refused_examples) < 20:
        refused_examples.append([int(g), why])


def ring_self_intersects(pts):
    """True only when two ring edges actually cross in 3D.

    A planar projection would flag every non-planar quad whose fourth corner
    lands across a diagonal, which is a normal shape here, not a defect.
    """
    P = [Vector(q) for q in pts]
    n = len(P)
    eps = 1e-7
    for i in range(n):
        a0, a1 = P[i], P[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            b0, b1 = P[j], P[(j + 1) % n]
            d1, d2, r = a1 - a0, b1 - b0, a0 - b0
            A, B, C = d1.dot(d1), d1.dot(d2), d2.dot(d2)
            D, E = d1.dot(r), d2.dot(r)
            den = A * C - B * B
            if den < 1e-18:
                continue
            s_, t_ = (B * E - C * D) / den, (A * E - B * D) / den
            if -1e-9 <= s_ <= 1 + 1e-9 and -1e-9 <= t_ <= 1 + 1e-9:
                if ((a0 + d1 * s_) - (b0 + d2 * t_)).length < eps:
                    return True
    return False


for g, ts in sorted(by_group.items()):
    group_sizes[len(ts)] += 1
    de = Counter()
    degenerate = False
    for t in ts:
        a, b, c = vid[t[0]], vid[t[1]], vid[t[2]]
        if len({a, b, c}) < 3:
            degenerate = True
        for x, y in ((a, b), (b, c), (c, a)):
            de[(x, y)] += 1
    if degenerate:
        refuse(g, 'degenerate_triangle')
        continue
    if any(c > 1 for c in de.values()):
        refuse(g, 'edge_used_twice_same_direction')
        continue
    interior = {(a, b) for (a, b) in de if (b, a) in de}
    keep = [(a, b) for (a, b) in de if (a, b) not in interior]
    if len(ts) == 2:
        if len(interior) != 2:
            refuse(g, 'two_triangles_without_one_shared_edge')
            continue
        if len(keep) != 4:
            refuse(g, 'two_triangles_boundary_not_4_edges')
            continue
    out_deg = Counter(a for a, _ in keep)
    in_deg = Counter(b for _, b in keep)
    if out_deg and max(out_deg.values()) > 1:
        refuse(g, 'multiple_out_edges')
        continue
    if in_deg and max(in_deg.values()) > 1:
        refuse(g, 'multiple_in_edges')
        continue
    if not keep or set(out_deg) != set(in_deg):
        refuse(g, 'boundary_not_closed')
        continue
    nxt = dict(keep)
    start = keep[0][0]
    ring, cur = [], start
    broke = False
    while True:
        ring.append(cur)
        cur = nxt.get(cur)
        if cur is None:
            broke = True
            break
        if cur == start:
            break
    if broke:
        refuse(g, 'ring_walk_broke')
        continue
    if len(ring) != len(keep):
        refuse(g, 'multiple_cycles')
        continue
    if len(set(ring)) != len(ring):
        refuse(g, 'repeated_vertex')
        continue
    # Two ring corners can sit on one float32 position while the weld table
    # still calls them different vertices. Merging them by position would be
    # guessing topology from coordinates again, so keep the four corners and
    # only record it: such a face is a geometrically collapsed quad.
    coincident = len({(round(verts[v][0], 9), round(verts[v][1], 9),
                       round(verts[v][2], 9)) for v in ring}) < len(ring)
    if coincident:
        coincident_corners += 1
    if not coincident and ring_self_intersects([verts[v] for v in ring]):
        refuse(g, 'boundary_self_intersects')
        continue

    # corner UV: prefer the uv the owning triangle gave that corner; a boundary
    # edge belongs to exactly one triangle, so this keeps uv seams intact
    per_edge, vuv = {}, {}
    for t in ts:
        for k in range(3):
            a_, b_ = vid[t[k]], vid[t[(k + 1) % 3]]
            per_edge[(a_, b_)] = (uv[t[k]], uv[t[(k + 1) % 3]])
            vuv.setdefault(vid[t[k]], uv[t[k]])
    corners, missing = [], False
    for k, v in enumerate(ring):
        a_, b_ = v, ring[(k + 1) % len(ring)]
        pair = per_edge.get((a_, b_))
        if pair is not None:
            corners.append(pair[0])
        elif v in vuv:
            corners.append(vuv[v])
        else:
            missing = True
            break
    if missing or len(corners) != len(ring):
        refuse(g, 'corner_uv_missing')
        continue
    polys.append(tuple(ring))
    corner_uvs.append([(u[0], u[1]) for u in corners])
    kinds[len(ring)] += 1

# ---------- per-face material restore (labels) ----------
# `--single` merges material slots for transport. The labels ride along in the
# source primitive's extras, so the split is data, not a guess. autoQuad parks
# its output beside the source, so every lookup is shifted by the centroid
# difference first.
face_material = None
material_report = None
src_extras = {}
src_mesh_index = None
for _i, _nd in enumerate(doc['nodes']):
    if _nd.get('mesh') is not None and _nd['mesh'] != node['mesh']:
        _cand = doc['meshes'][_nd['mesh']]['primitives'][0].get('extras') or {}
        if 'arachneSourceTriMaterials' in _cand:
            src_extras = _cand
            src_mesh_index = _nd['mesh']
            break

if src_extras and polys:
    mat_names = src_extras['arachneSourceMaterialNames']
    tri_mats = src_extras['arachneSourceTriMaterials']
    s_prim = doc['meshes'][src_mesh_index]['primitives'][0]
    s_pos = read_accessor(s_prim['attributes']['POSITION'])
    s_idx = [v[0] for v in read_accessor(s_prim['indices'])] if 'indices' in s_prim else list(range(len(s_pos)))
    s_tris = [(int(s_idx[i]), int(s_idx[i + 1]), int(s_idx[i + 2])) for i in range(0, len(s_idx), 3)]
    if len(tri_mats) != len(s_tris):
        material_report = {'error': 'label count %d does not match %d source triangles'
                                    % (len(tri_mats), len(s_tris))}
    else:
        s_bl = [apply(src_matrix, tuple(p)) if src_matrix else tuple(p) for p in s_pos]
        s_bl = [(p[0], -p[2], p[1]) for p in s_bl]
        s_tree = BVHTree.FromPolygons(s_bl, s_tris, all_triangles=True)

        def tri_centroid(p0, p1, p2):
            return Vector(((p0[0] + p1[0] + p2[0]) / 3,
                           (p0[1] + p1[1] + p2[1]) / 3,
                           (p0[2] + p1[2] + p2[2]) / 3))

        # Align by bounding box, not centroid: autoQuad subdivides unevenly, so
        # the area-weighted centroid of the output sits a few millimetres off
        # and every label near a material border flips.
        def box(pts, ids):
            xs = [pts[i][0] for i in ids]
            ys = [pts[i][1] for i in ids]
            zs = [pts[i][2] for i in ids]
            return Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))

        src_c = box(s_bl, range(len(s_bl)))
        quad_c = box(verts_world, range(len(verts_world)))
        shift = src_c - quad_c

        face_material, mixed, unresolved, mixed_faces = [], 0, 0, []
        for f in polys:
            votes = Counter()
            for k in range(1, len(f) - 1):
                c = tri_centroid(verts_world[f[0]], verts_world[f[k]], verts_world[f[k + 1]]) + shift
                hit = s_tree.find_nearest(c)
                if hit is None or hit[2] is None:
                    unresolved += 1
                    continue
                votes[tri_mats[hit[2]]] += 1
            if not votes:
                face_material.append(0)
                unresolved += 1
                continue
            if len(votes) > 1:
                mixed += 1
                if len(mixed_faces) < 200:
                    mixed_faces.append([len(face_material),
                                        {mat_names[k]: v for k, v in votes.items()}])
            face_material.append(votes.most_common(1)[0][0])

        def tri_area(p0, p1, p2):
            u = Vector(p1) - Vector(p0)
            v = Vector(p2) - Vector(p0)
            return u.cross(v).length / 2

        src_area = Counter()
        for (a, b, c), m in zip(s_tris, tri_mats):
            src_area[m] += tri_area(s_bl[a], s_bl[b], s_bl[c])
        out_area = Counter()
        for f, m in zip(polys, face_material):
            for k in range(1, len(f) - 1):
                out_area[m] += tri_area(verts[f[0]], verts[f[k]], verts[f[k + 1]])
        s_tot, o_tot = sum(src_area.values()) or 1, sum(out_area.values()) or 1
        # Area share is the physical check: face counts drift because autoQuad
        # subdivides unevenly, but the total area per material must survive.
        material_report = {
            'material_names': mat_names,
            'faces_per_material': {mat_names[k]: v for k, v in Counter(face_material).items()},
            'area_share_src_pct': {mat_names[k]: round(100 * v / s_tot, 3) for k, v in sorted(src_area.items())},
            'area_share_quad_pct': {mat_names[k]: round(100 * v / o_tot, 3) for k, v in sorted(out_area.items())},
            'mixed_material_groups': mixed,
            'mixed_examples': mixed_faces[:20],
            'unresolved_faces': unresolved,
            'alignment_shift_m': [round(float(x), 6) for x in shift],
        }

me = bpy.data.meshes.new('Arachne quads from GLB')
me.from_pydata(verts, [], polys)
me.update()
layer = me.uv_layers.new(name='UVMap')
for p in me.polygons:
    for k, li in enumerate(p.loop_indices):
        layer.data[li].uv = corner_uvs[p.index][k]
# ---------- per-face material assign ----------
if face_material is not None:
    for name in material_report.get('material_names', []):
        me.materials.append(bpy.data.materials.get(name) or bpy.data.materials.new(name))
    for p, m in zip(me.polygons, face_material):
        p.material_index = m

obj = bpy.data.objects.new('Arachne quads from GLB', me)
bpy.context.collection.objects.link(obj)

edge_count = Counter()
for f in polys:
    for k in range(len(f)):
        a, b = f[k], f[(k + 1) % len(f)]
        edge_count[(a, b) if a < b else (b, a)] += 1

report = {
    'source_glb': glb_path.name,
    'mesh_index': node['mesh'], 'mesh_name': doc['meshes'][node['mesh']].get('name'),
    'triangles_in_glb': len(tris),
    'groups': len(by_group), 'group_size_histogram': dict(group_sizes),
    'faces': len(polys), 'face_kinds': dict(kinds),
    'quad_share_pct': round(100 * kinds.get(4, 0) / max(1, len(polys)), 2),
    'vertices': len(verts),
    'vertex_identity': weld_source,
    'accessor_vertices': len(pos),
    'boundary_edges': sum(1 for c in edge_count.values() if c == 1),
    'nonmanifold_edges': sum(1 for c in edge_count.values() if c > 2),
    'coincident_corners_collapsed': coincident_corners,
    'refused_groups': dict(refused),
    'refused_groups_total': sum(refused.values()),
    'refused_examples': refused_examples,
    'uv_seam_vertices': uv_seam_vertices,
    'aligned_to_source_node': aligned,
    'material': material_report,
}
Path(out_path).parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out_path))
json.dump(report, open(str(out_path) + '.json', 'w'), indent=1, ensure_ascii=False)
print('GLBQUAD', json.dumps(report, ensure_ascii=False))