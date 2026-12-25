"""Rebuild Arachne's quad body in Blender from the topology Arachne resolved.

GLB only stores triangles plus per-triangle face groups, and re-deriving the
polygon rings in Python is where 88 groups got dropped. This reads the face list
dumped by arachne_body_faces.mjs, which uses Arachne's own loadPart, and builds
the same polygons directly.

Geometry and UV are rebuilt in their own domains, the way Blender models them:
one mesh vertex per Arachne vertex id, UV assigned per face corner (mesh loop).
An earlier version created a vertex per (id, uv) pair, which turned every UV
seam into an open edge and inflated the boundary count.
"""
import bpy, json, sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

args = [a for a in sys.argv[sys.argv.index('--') + 1:] if not a.startswith('--')]
faces_json, out = Path(args[0]).resolve(), Path(args[1]).resolve()
out.mkdir(parents=True, exist_ok=True)

d = json.loads(faces_json.read_text())
verts = [tuple(v) for v in d['vertices']]
polygons = [tuple(f['indices']) for f in d['faces']]
corner_uvs = [f['corner_uvs'] for f in d['faces']]

me = bpy.data.meshes.new('Arachne body quads')
me.from_pydata(verts, [], polygons)
me.update()
uv = me.uv_layers.new(name='UVMap')
for p in me.polygons:
    for k, li in enumerate(p.loop_indices):
        u, v = corner_uvs[p.index][k]
        uv.data[li].uv = (u, v)
obj = bpy.data.objects.new('Arachne body quads', me)
bpy.context.collection.objects.link(obj)

body = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Teapot ceramic body'))
dg = bpy.context.evaluated_depsgraph_get()
src_mesh = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
mats = [m.name if m else None for m in src_mesh.materials]
sv = [body.matrix_world @ v.co for v in src_mesh.vertices]
sf = [tuple(p.vertices) for p in src_mesh.polygons]
sm = [mats[p.material_index] for p in src_mesh.polygons]
st = BVHTree.FromPolygons(sv, sf)

# autoQuad duplicates the shell beside the source; align by AABB.
qv = [obj.matrix_world @ v.co for v in me.vertices]
obj.location += Vector([min(v[i] for v in sv) - min(v[i] for v in qv) for i in range(3)])
bpy.context.view_layer.update()
qv = [obj.matrix_world @ v.co for v in me.vertices]

edges = {}
kinds = {}
for f in polygons:
    kinds[len(f)] = kinds.get(len(f), 0) + 1
    for k in range(len(f)):
        a, b = f[k], f[(k + 1) % len(f)]
        e = (a, b) if a < b else (b, a)
        edges[e] = edges.get(e, 0) + 1

# UV seams are counted in the corner domain, not the vertex domain.
loops_by_vertex = {}
for p in me.polygons:
    for li in p.loop_indices:
        vi = me.loops[li].vertex_index
        loops_by_vertex.setdefault(vi, set()).add(
            (round(uv.data[li].uv.x, 6), round(uv.data[li].uv.y, 6)))
seam_vertices = sum(1 for s in loops_by_vertex.values() if len(s) > 1)

qt = BVHTree.FromPolygons(qv, polygons)
cel = tot = 0.0
qmat = []
for p in me.polygons:
    hit = st.find_nearest(obj.matrix_world @ p.center)
    name = sm[hit[2]] if hit and hit[2] is not None else None
    qmat.append(name)
    tot += p.area
    if name and 'Sage' in name:
        cel += p.area
src_cel = sum(src_mesh.polygons[i].area for i, m in enumerate(sm) if m and 'Sage' in m) / sum(p.area for p in src_mesh.polygons)

# Spatial agreement of the material transfer, not just the area ratio.
is_sage = lambda n: bool(n) and 'Sage' in n
q_area_sage = sum(p.area for i, p in enumerate(me.polygons) if is_sage(qmat[i]))
q_sage_true = sum(p.area for i, p in enumerate(me.polygons) if is_sage(qmat[i]) and is_sage(sm[st.find_nearest(obj.matrix_world @ p.center)[2]]))
s_area_sage = sum(src_mesh.polygons[i].area for i, m in enumerate(sm) if is_sage(m))
s_sage_hit = 0.0
for i, p in enumerate(src_mesh.polygons):
    if not is_sage(sm[i]):
        continue
    c = body.matrix_world @ p.center
    hit = qt.find_nearest(c)
    if hit and hit[2] is not None and is_sage(qmat[hit[2]]):
        s_sage_hit += p.area

report = {
    'faces': len(me.polygons), 'face_kinds': kinds,
    'vertices': len(me.vertices),
    'vertex_ids_arachne': d.get('vertex_ids'),
    'seam_corners_arachne': d.get('seam_corners'),
    'seam_vertices_blender': seam_vertices,
    'degenerate_faces': sum(1 for p in me.polygons if len(p.vertices) != len(set(p.vertices))),
    'boundary_edges': sum(1 for n in edges.values() if n == 1),
    'nonmanifold_edges': sum(1 for n in edges.values() if n > 2),
    'boundary_edges_arachne': d.get('boundary_edges_arachne'),
    'surface_error_mm': {'source_to_quad': max(qt.find_nearest(p)[3] for p in sv) * 1000,
                         'quad_to_source': max(st.find_nearest(p)[3] for p in qv) * 1000},
    'source_celadon_area_pct': round(100 * src_cel, 2),
    'reattributed_celadon_area_pct': round(100 * cel / tot, 2),
    'celadon_precision_pct': round(100 * q_sage_true / q_area_sage, 2) if q_area_sage else None,
    'celadon_recall_pct': round(100 * s_sage_hit / s_area_sage, 2) if s_area_sage else None,
    'uv_layer': me.uv_layers.active.name if me.uv_layers.active else None,
    'bounds_mm_quad': [round((max(v[i] for v in qv) - min(v[i] for v in qv)) * 1000, 3) for i in range(3)],
    'bounds_mm_src': [round((max(v[i] for v in sv) - min(v[i] for v in sv)) * 1000, 3) for i in range(3)],
}
for o in bpy.context.scene.objects:
    o.hide_set(o is not obj)
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'body-quad.blend'))
json.dump(report, open(out / 'body-quad-rebuild.json', 'w'), indent=1, ensure_ascii=False)
print('REBUILD', json.dumps(report, ensure_ascii=False))