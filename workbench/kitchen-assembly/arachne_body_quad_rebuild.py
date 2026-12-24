"""Rebuild Arachne's quad body in Blender from the topology Arachne resolved.

GLB only stores triangles plus per-triangle face groups, and re-deriving the
polygon rings in Python is where 88 groups got dropped. This reads the face list
dumped by arachne_body_faces.mjs, which uses Arachne's own loadPart, and builds
the same polygons directly.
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
uvs = d['uvs']
polygons = [tuple(f['indices']) for f in d['faces']]

me = bpy.data.meshes.new('Arachne body quads')
me.from_pydata(verts, [], polygons)
me.update()
uv = me.uv_layers.new(name='UVMap')
for p in me.polygons:
    for k, li in enumerate(p.loop_indices):
        uv.data[li].uv = uvs[polygons[p.index][k]]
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

qt = BVHTree.FromPolygons(qv, polygons)
cel = tot = 0.0
for p in me.polygons:
    hit = st.find_nearest(obj.matrix_world @ p.center)
    tot += p.area
    if hit and hit[2] is not None and sm[hit[2]] and 'Sage' in sm[hit[2]]:
        cel += p.area
src_cel = sum(src_mesh.polygons[i].area for i, m in enumerate(sm) if m and 'Sage' in m) / sum(p.area for p in src_mesh.polygons)
report = {
    'faces': len(me.polygons), 'face_kinds': kinds,
    'vertices': len(me.vertices),
    'degenerate_faces': sum(1 for p in me.polygons if len(p.vertices) != len(set(p.vertices))),
    'boundary_edges': sum(1 for n in edges.values() if n == 1),
    'nonmanifold_edges': sum(1 for n in edges.values() if n > 2),
    'surface_error_mm': {'source_to_quad': max(qt.find_nearest(p)[3] for p in sv) * 1000,
                         'quad_to_source': max(st.find_nearest(p)[3] for p in qv) * 1000},
    'source_celadon_area_pct': round(100 * src_cel, 2),
    'reattributed_celadon_area_pct': round(100 * cel / tot, 2),
    'uv_layer': me.uv_layers.active.name if me.uv_layers.active else None,
    'bounds_mm_quad': [round((max(v[i] for v in qv) - min(v[i] for v in qv)) * 1000, 3) for i in range(3)],
    'bounds_mm_src': [round((max(v[i] for v in sv) - min(v[i] for v in sv)) * 1000, 3) for i in range(3)],
}
for o in bpy.context.scene.objects:
    o.hide_set(o is not obj)
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'body-quad.blend'))
json.dump(report, open(out / 'body-quad-rebuild.json', 'w'), indent=1, ensure_ascii=False)
print('REBUILD', json.dumps(report, ensure_ascii=False))