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

args = [a for a in sys.argv[sys.argv.index('--') + 1:]]
glb_path, out_path = Path(args[0]).resolve(), Path(args[1]).resolve()
want_mesh = int(args[2]) if len(args) > 2 else None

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


# pick the mesh that actually carries quad groups
candidates = [(i, n) for i, n in enumerate(doc['nodes']) if n.get('mesh') is not None]
if want_mesh is None:
    best, best_groups = None, -1
    for i, nd in candidates:
        prim = doc['meshes'][nd['mesh']]['primitives'][0]
        g = (prim.get('extras') or {}).get('arachneFaceGroups')
        if g is None:
            continue
        uniq = len(set(g))
        if uniq > best_groups:
            best, best_groups = i, uniq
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

tris = [(idx[i], idx[i + 1], idx[i + 2]) for i in range(0, len(idx), 3)]
by_group = defaultdict(list)
for t, g in zip(tris, groups):
    by_group[g].append(t)

polys, corner_uvs, kinds, group_sizes = [], [], Counter(), Counter()
uv_conflicts = 0
open_rings = 0
degraded = 0
degenerate_groups = 0
for g, ts in by_group.items():
    group_sizes[len(ts)] += 1
    if len(ts) < 2:
        open_rings += 1
        continue
    # weld within the group only: a UV seam must not split the ring
    local = {}
    ring_ids = []
    for t in ts:
        for k in t:
            ring_ids.append((k, uv[k]))
    dir_edges = Counter()
    for t in ts:
        for k in range(3):
            a, b = vid[t[k]], vid[t[(k + 1) % 3]]
            dir_edges[(a, b)] += 1
    # an interior edge appears once in each direction
    interior = set()
    for (a, b), c in dir_edges.items():
        if dir_edges.get((b, a)) and (b, a) not in interior:
            interior.add((a, b))
            interior.add((b, a))
    keep = [(a, b) for (a, b), c in dir_edges.items()
            if (a, b) not in interior and a != b]
    nxt = {}
    for a, b in keep:
        if a in nxt:
            open_rings += 1
        nxt[a] = b
    ring = []
    if keep:
        start = keep[0][0]
        cur = start
        while True:
            ring.append(cur)
            cur = nxt.get(cur)
            if cur is None or cur == start:
                break
    if len(ring) < 3 or len(ring) != len(keep):
        # Two corners landed on the same position (a quad that is really a
        # triangle in float32). Keep the face by de-duplicating in triangle
        # order instead of dropping it.
        ring, seen = [], set()
        for t in ts:
            for v in t:
                w = vid[v]
                if w not in seen:
                    seen.add(w)
                    ring.append(w)
        if len(ring) < 3:
            degenerate_groups += 1
            continue
        degraded += 1
    # corner UV: take the UV the triangle gave that vertex in this group
    lookup = {}
    for t in ts:
        for k in range(3):
            v = vid[t[k]]
            u = uv[t[k]]
            if v in lookup and (abs(lookup[v][0] - u[0]) > 1e-6 or abs(lookup[v][1] - u[1]) > 1e-6):
                uv_conflicts += 1
            lookup.setdefault(v, u)
    polys.append(tuple(ring))
    corner_uvs.append([lookup[v] for v in ring])
    kinds[len(ring)] += 1

me = bpy.data.meshes.new('Arachne quads from GLB')
me.from_pydata(verts, [], polys)
me.update()
layer = me.uv_layers.new(name='UVMap')
for p in me.polygons:
    for k, li in enumerate(p.loop_indices):
        layer.data[li].uv = corner_uvs[p.index][k]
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
    'rings_degraded_to_polygon': degraded,
    'groups_unbuildable': degenerate_groups,
    'ring_warnings': open_rings,
    'uv_conflicts': uv_conflicts,
}
Path(out_path).parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out_path))
json.dump(report, open(str(out_path) + '.json', 'w'), indent=1, ensure_ascii=False)
print('GLBQUAD', json.dumps(report, ensure_ascii=False))