"""Export a body-only GLB for Arachne: zero-area boolean slivers removed.

Isolated experiment: runs on the evaluated copy already used for Smart UV, so
the production .blend and the source mesh are untouched. With --single the
copied object is collapsed onto one material slot, because Arachne's autoQuad
refuses a node with more than one primitive; the original per-face material
split is recorded so it can be restored when the quad mesh goes back to
Blender.
"""
import bpy, bmesh, json, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index('--') + 1:]
out = Path(args[0]).resolve()
single = '--single' in args
floor = 1e-12
if '--area' in args:
    floor = float(args[args.index('--area') + 1])
out.mkdir(parents=True, exist_ok=True)

body = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('Teapot ceramic body'))
dg = bpy.context.evaluated_depsgraph_get()
mesh = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
copy = bpy.data.objects.new('Teapot body cleaned', mesh)
bpy.context.collection.objects.link(copy)
copy.matrix_world = body.matrix_world.copy()
for o in bpy.context.scene.objects:
    o.select_set(False)
    o.hide_set(o is not copy)

vw = copy.matrix_world
before = (len(mesh.vertices), len(mesh.polygons))
material_names = [m.name if m else None for m in mesh.materials]
material_faces = {}
for p in mesh.polygons:
    material_faces[material_names[p.material_index]] = material_faces.get(material_names[p.material_index], 0) + 1


def snapshot(me):
    return ([vw @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])


src = snapshot(mesh)
bm = bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.triangulate(bm, faces=bm.faces[:])
areas = sorted(f.calc_area() for f in bm.faces)
thin = [f for f in bm.faces if f.calc_area() < floor]
bmesh.ops.delete(bm, geom=thin, context='FACES')
bm.to_mesh(mesh)
bm.free()
mesh.update()
min_area_after = min(p.area for p in mesh.polygons)

if single:
    for p in mesh.polygons:
        p.material_index = 0
    while len(mesh.materials) > 1:
        mesh.materials.pop(index=len(mesh.materials) - 1)

copy.select_set(True)
bpy.context.view_layer.objects.active = copy
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(island_margin=.015)
bpy.ops.object.mode_set(mode='OBJECT')

dst = snapshot(mesh)
A = BVHTree.FromPolygons(src[0], src[1])
B = BVHTree.FromPolygons(dst[0], dst[1])
report = {
    'single_material': single,
    'vertices_before': before[0], 'polygons_before': before[1],
    'vertices_after': len(mesh.vertices), 'polygons_after': len(mesh.polygons),
    'removed_zero_area_faces': len(thin),
    'min_area_m2_before': areas[0], 'min_area_m2_after': min_area_after,
    'area_threshold_m2': floor,
    'source_faces_per_material': material_faces,
    'surface_error_mm': {
        'a_to_b': max(B.find_nearest(q)[3] for q in src[0]) * 1000,
        'b_to_a': max(A.find_nearest(q)[3] for q in dst[0]) * 1000,
    },
}
bpy.ops.export_scene.gltf(filepath=str(out / 'body-export.glb'), export_format='GLB',
                          use_selection=True, export_apply=True)
json.dump(report, open(out / 'body-export.json', 'w'), indent=1, ensure_ascii=False)
print('EXPORT', json.dumps(report, ensure_ascii=False))