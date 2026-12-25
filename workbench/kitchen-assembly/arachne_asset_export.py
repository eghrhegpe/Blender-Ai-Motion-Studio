"""Export one object from a scene as a GLB that Arachne can edit.

The teapot probe needed a zero-area cleanup and a forced Smart UV because the
boolean body had slivers and no UV at all. A garment usually already carries
UV, so this version only projects a UV layer when the mesh has none, and only
removes faces below an explicit area floor.

    blender -b <scene.blend> -P arachne_asset_export.py -- <object> <outdir>
            [--single] [--area 1e-12]

Output is always <outdir>/body-export.glb so the existing quad / faces / rebuild
scripts keep working unchanged.
"""
import bpy, bmesh, json, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index('--') + 1:]
target, out = args[0], Path(args[1]).resolve()
single = '--single' in args
# An existing UV layer is always kept and a missing one is always projected;
# there is no switch, so do not advertise a --keep-uv flag.
floor = 1e-12
if '--area' in args:
    floor = float(args[args.index('--area') + 1])
out.mkdir(parents=True, exist_ok=True)

src_obj = bpy.data.objects.get(target)
if src_obj is None:
    src_obj = next((o for o in bpy.context.scene.objects
                    if o.type == 'MESH' and o.name.startswith(target)), None)
if src_obj is None:
    raise SystemExit('no mesh object matching ' + target)

dg = bpy.context.evaluated_depsgraph_get()
mesh = bpy.data.meshes.new_from_object(src_obj.evaluated_get(dg))
copy = bpy.data.objects.new(src_obj.name + ' for arachne', mesh)
bpy.context.collection.objects.link(copy)
copy.matrix_world = src_obj.matrix_world.copy()

vw = copy.matrix_world
before = (len(mesh.vertices), len(mesh.polygons))
def uv_is_meaningful(me):
    """A uv layer can exist and still be useless.

    Collar_HumanRoute in collar-knowledge-assets.blend carries a UVMap where
    every loop sits at (0, 0). Keeping it would hand Arachne a degenerate
    layout, so treat it as absent and project one.
    """
    if not me.uv_layers:
        return False, 0
    pts = {(round(d.uv[0], 5), round(d.uv[1], 5)) for d in me.uv_layers[0].data}
    return len(pts) > 2, len(pts)


had_uv, uv_unique_before = uv_is_meaningful(mesh)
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
min_area_before = areas[0]

# capture labels before the merge overwrites them
material_names_before = [m.name for m in mesh.materials] if len(mesh.materials) else ['default']
face_material_before = [p.material_index for p in mesh.polygons]

if single:
    for p in mesh.polygons:
        p.material_index = 0
    while len(mesh.materials) > 1:
        mesh.materials.pop(index=len(mesh.materials) - 1)

for o in bpy.context.scene.objects:
    o.select_set(False)
    o.hide_set(o is not copy)
copy.select_set(True)
bpy.context.view_layer.objects.active = copy

if not had_uv:
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(island_margin=.015)
    bpy.ops.object.mode_set(mode='OBJECT')

dst = snapshot(mesh)
A = BVHTree.FromPolygons(src[0], src[1])
B = BVHTree.FromPolygons(dst[0], dst[1])
report = {
    'object': src_obj.name,
    'single_material': single,
    'had_uv': had_uv, 'uv_projected': not had_uv,
    'uv_unique_values_before': uv_unique_before,
    'vertices_before': before[0], 'polygons_before': before[1],
    'vertices_after': len(mesh.vertices), 'polygons_after': len(mesh.polygons),
    'removed_thin_faces': len(thin),
    'min_area_m2_before': min_area_before, 'min_area_m2_after': min_area_after,
    'area_threshold_m2': floor,
    'source_faces_per_material': material_faces,
    # Scope: source mesh vs the cleaned copy handed to Arachne, measured on
    # vertices before export. It says nothing about autoQuad or about the mesh
    # rebuilt from the output GLB - use arachne_roundtrip_audit.py for that.
    'export_prep_surface_error_mm': {
        'a_to_b': max(B.find_nearest(q)[3] for q in src[0]) * 1000,
        'b_to_a': max(A.find_nearest(q)[3] for q in dst[0]) * 1000,
        'scope': 'export preparation only',
    },
}
bpy.ops.export_scene.gltf(filepath=str(out / 'body-export.glb'), export_format='GLB',
                          use_selection=True, export_apply=True)

# `--single` is a transport requirement of autoQuad, not an edit. Keep the
# per-face material label in the GLB so the rebuild can restore it instead of
# guessing; a face group whose triangles disagree is reported, not assigned.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from arachne_glb_material_extras import annotate_materials
annotated = annotate_materials(out / 'body-export.glb', mesh,
                               material_names_before, face_material_before)
if annotated:
    report['material_extras'] = annotated
json.dump(report, open(out / 'body-export.json', 'w'), indent=1, ensure_ascii=False)
print('EXPORT', json.dumps(report, ensure_ascii=False))