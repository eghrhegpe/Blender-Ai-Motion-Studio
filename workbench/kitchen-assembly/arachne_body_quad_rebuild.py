"""Rebuild Arachne's quad output as real four-sided faces in Blender.

GLB stores triangles plus a private per-triangle face-group id (arachneFaceGroups),
so a plain import can only give back triangles. This rebuilds each group as one
polygon, then grades it against the source body.
"""
import bpy, bmesh, json, struct, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
glb = Path(args[0]).resolve()
out = Path(args[1]).resolve()
out.mkdir(parents=True, exist_ok=True)


def read_glb(p):
    data = p.read_bytes()
    jlen = struct.unpack_from('<I', data, 12)[0]
    doc = json.loads(data[20:20 + jlen])
    off = 20 + jlen + 8
    return doc, data[off:off + doc['buffers'][0]['byteLength']]


def acc(doc, bin, i):
    a = doc['accessors'][i]
    bv = doc['bufferViews'][a['bufferView']]
    comps = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]
    fmt = {5126: 'f', 5125: 'I', 5123: 'H'}[a['componentType']]
    size = struct.calcsize('<%d%s' % (comps, fmt))
    stride = bv.get('byteStride', size)
    base = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    return [struct.unpack_from('<%d%s' % (comps, fmt), bin, base + k * stride) for k in range(a['count'])]


doc, bin = read_glb(glb)
node = next(n for n in doc['nodes'] if n.get('mesh') is not None and '四边面' in (n.get('name') or ''))
prim = doc['meshes'][node['mesh']]['primitives'][0]
pos = acc(doc, bin, prim['attributes']['POSITION'])
tris = [t[0] for t in acc(doc, bin, prim['indices'])]
groups = prim['extras']['arachneFaceGroups']

# weld by exact float32 position, gltf Y-up -> blender Z-up
key = lambda v: (round(v[0], 7), round(v[2], 7), round(-v[1], 7))
ids, verts = {}, []
tri_ids = []
for t in range(0, len(tris), 3):
    tri = []
    for j in tris[t:t + 3]:
        v = pos[j]
        k = key(v)
        if k not in ids:
            ids[k] = len(verts)
            verts.append((v[0], -v[2], v[1]))
        tri.append(ids[k])
    tri_ids.append(tri)

by_group = {}
for i, tri in enumerate(tri_ids):
    by_group.setdefault(groups[i], []).append(tri)

faces, bad = [], 0
group_sizes = {}

for gid, group in by_group.items():
    group_sizes[len(group)] = group_sizes.get(len(group), 0) + 1
    if len(group) == 1:
        faces.append(tuple(group[0]))
        continue
    # Rim edges only: the shared diagonal is used twice, exactly like Arachne's boundary().
    emap = {}
    for tri in group:
        for k in range(3):
            a, b = tri[k], tri[(k + 1) % 3]
            kk = (a, b) if a < b else (b, a)
            emap[kk] = None if kk in emap else [a, b]
    rim = [e for e in emap.values() if e]
    nxt = {}
    for a, b in rim:
        nxt.setdefault(a, b)
    if not rim or len(nxt) != len(rim):
        bad += 1
        continue
    start_v = rim[0][0]
    loop, cur = [start_v], nxt[start_v]
    while cur != start_v and len(loop) <= 8:
        loop.append(cur)
        if cur not in nxt:
            break
        cur = nxt[cur]
    if cur != start_v or len(loop) != len(set(loop)) or len(loop) < 3:
        bad += 1
        continue
    faces.append(tuple(loop))

me = bpy.data.meshes.new('Arachne body quads')
me.from_pydata(verts, [], faces)
me.update()
obj = bpy.data.objects.new('Arachne body quads', me)
bpy.context.collection.objects.link(obj)

# align to the source by AABB (autoQuad duplicates the shell sideways)
body = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Teapot ceramic body'))
dg = bpy.context.evaluated_depsgraph_get()
src_mesh = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
mats = [m.name if m else None for m in src_mesh.materials]
sv = [body.matrix_world @ v.co for v in src_mesh.vertices]
sf = [tuple(p.vertices) for p in src_mesh.polygons]
sm = [mats[p.material_index] for p in src_mesh.polygons]
st = BVHTree.FromPolygons(sv, sf)

qv = [obj.matrix_world @ v.co for v in me.vertices]
delta = Vector([min(v[i] for v in sv) - min(v[i] for v in qv) for i in range(3)])
obj.location += delta
bpy.context.view_layer.update()
qv = [obj.matrix_world @ v.co for v in me.vertices]

edges = {}
for face in faces:
    for k in range(len(face)):
        a, b = face[k], face[(k + 1) % len(face)]
        e = (a, b) if a < b else (b, a)
        edges[e] = edges.get(e, 0) + 1
qt = BVHTree.FromPolygons(qv, [tuple(f) for f in faces])
kinds = {}
for f in faces:
    kinds[len(f)] = kinds.get(len(f), 0) + 1
cel_area = tot = 0.0
for p in me.polygons:
    c = obj.matrix_world @ p.center
    hit = st.find_nearest(c)
    tot += p.area
    if hit and hit[2] is not None and sm[hit[2]] and 'Sage' in sm[hit[2]]:
        cel_area += p.area
src_cel = sum(src_mesh.polygons[i].area for i, m in enumerate(sm) if m and 'Sage' in m) / sum(p.area for p in src_mesh.polygons)
report = {
    'faces': len(faces), 'face_kinds': kinds, 'unrecoverable_groups': bad,
    'group_size_histogram': group_sizes,
    'vertices': len(me.vertices),
    'boundary_edges': sum(1 for n in edges.values() if n == 1),
    'nonmanifold_edges': sum(1 for n in edges.values() if n > 2),
    'surface_error_mm': {'source_to_quad': max(qt.find_nearest(p)[3] for p in sv) * 1000,
                         'quad_to_source': max(st.find_nearest(p)[3] for p in qv) * 1000},
    'source_celadon_area_pct': round(100 * src_cel, 2),
    'reattributed_celadon_area_pct': round(100 * cel_area / tot, 2),
    'bounds_mm_quad': [round((max(v[i] for v in qv) - min(v[i] for v in qv)) * 1000, 3) for i in range(3)],
    'bounds_mm_src': [round((max(v[i] for v in sv) - min(v[i] for v in sv)) * 1000, 3) for i in range(3)],
}
for o in bpy.context.scene.objects:
    o.hide_set(o is not obj)
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'body-quad-groups.blend'))
json.dump(report, open(out / 'body-quad-groups.json', 'w'), indent=1, ensure_ascii=False)
print('REBUILD', json.dumps(report, ensure_ascii=False))