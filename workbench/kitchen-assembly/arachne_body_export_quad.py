"""Export the rebuilt quad body alone as GLB, for the paint round-trip."""
import bpy, sys

out = sys.argv[sys.argv.index('--') + 1]
obj = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and 'quads' in o.name)
for o in bpy.context.view_layer.objects:
    o.select_set(o is obj)
    o.hide_set(o is not obj)
bpy.context.view_layer.objects.active = obj
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_apply=True)
print('EXPORTED', out)