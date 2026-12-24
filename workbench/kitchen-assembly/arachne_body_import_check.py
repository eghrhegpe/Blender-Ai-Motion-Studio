"""Bring the Arachne autoQuad body back into Blender and grade it against the source.

Isolated experiment: imports the generated GLB into the teapot scene copy, welds
the duplicated corner vertices, then measures surface error, topological defects
and how much of the celadon face range survives if material is re-attributed by
nearest source face.
"""
import bpy, bmesh, json, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index('--') + 1:]
quad_path = Path(args[0]).resolve()
out = Path(args[1]).resolve()
out.mkdir(parents=True, exist_ok=True)

body = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Teapot ceramic body'))
dg = bpy.context.evaluated_depsgraph_get()
src_mesh = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
mats = [m.name if m else None for m in src_mesh.materials]
vw = body.matrix_world
src_v = [vw @ v.co for v in src_mesh.vertices]
src_f = [tuple(p.vertices) for p in src_mesh.polygons]
src_m = [mats[p.material_index] for p in src_mesh.polygons]
src_tree = BVHTree.FromPolygons(src_v, src_f)
celadon = [i for i, m in enumerate(src_m) if m and 'Sage' in m]
celadon_area = sum(src_mesh.polygons[i].area for i in celadon) / sum(p.area for p in src_mesh.polygons)

before = set(bpy.context.scene.objects)
bpy.ops.import_scene.gltf(filepath=str(quad_path))
imported = [o for o in bpy.context.scene.objects if o not in before and o.type == 'MESH']
quad = next(o for o in imported if '四边面' in o.name)

me = quad.data
corner_vertices = len(me.vertices)
# autoQuad duplicates the shell alongside the source: 1.15 x the source width on X.
delta = 1.15 * (max(v.x for v in src_v) - min(v.x for v in src_v))
quad.location.x -= delta
bpy.context.view_layer.update()
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0)
bm.to_mesh(me)
bm.free()
me.update()

qw = quad.matrix_world
qv = [qw @ v.co for v in me.vertices]
qf = [tuple(p.vertices) for p in me.polygons]

edges = {}
for face in qf:
    for i in range(len(face)):
        a, b = face[i], face[(i + 1) % len(face)]
        k = (a, b) if a < b else (b, a)
        edges[k] = edges.get(k, 0) + 1
boundary = sum(1 for n in edges.values() if n == 1)
nonmanifold = sum(1 for n in edges.values() if n > 2)

qtree = BVHTree.FromPolygons(qv, qf)
a_to_b = max(qtree.find_nearest(p)[3] for p in src_v) * 1000
b_to_a = max(src_tree.find_nearest(p)[3] for p in qv) * 1000

# Re-attribute the source's two material ranges by nearest source triangle.
kinds = {}
celadon_faces = 0
celadon_area_out = 0.0
total_area = 0.0
for p in me.polygons:
    kinds[len(p.vertices)] = kinds.get(len(p.vertices), 0) + 1
    c = qw @ p.center
    hit = src_tree.find_nearest(c)
    total_area += p.area
    if hit and hit[2] is not None and src_m[hit[2]] and 'Sage' in src_m[hit[2]]:
        celadon_faces += 1
        celadon_area_out += p.area

report = {
    'quad_vertices_after_weld': len(me.vertices),
    'corner_vertices_before_weld': corner_vertices,
    'quad_faces': len(me.polygons),
    'face_kinds': kinds,
    'quad_share_pct': round(100 * kinds.get(4, 0) / len(me.polygons), 2),
    'boundary_edges': boundary,
    'nonmanifold_edges': nonmanifold,
    'surface_error_mm': {'source_to_quad': a_to_b, 'quad_to_source': b_to_a},
    'source_celadon_area_pct': round(100 * celadon_area, 2),
    'reattributed_celadon_area_pct': round(100 * celadon_area_out / total_area, 2),
    'reattributed_celadon_faces': celadon_faces,
    'alignment_offset_mm': round(delta * 1000, 3),
    'transform': [round(x, 5) for x in quad.location],
    'bounds_mm_quad': [round((max(v[i] for v in qv) - min(v[i] for v in qv)) * 1000, 3) for i in range(3)],
    'bounds_mm_src': [round((max(v[i] for v in src_v) - min(v[i] for v in src_v)) * 1000, 3) for i in range(3)],
}
for o in bpy.context.scene.objects:
    o.hide_set(o is not quad)
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'body-quad-repro.blend'))
json.dump(report, open(out / 'body-quad-check.json', 'w'), indent=1, ensure_ascii=False)
print('CHECK', json.dumps(report, ensure_ascii=False))