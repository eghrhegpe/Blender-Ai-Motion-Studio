"""Isolated experiment: export the editable teapot to GLB with and without UV.
Run Blender on a generated breakfast-teapot.blend, never on the production scene.
"""
import bpy
import sys
from pathlib import Path

out = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
out.mkdir(parents=True, exist_ok=True)
objects = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.hide_render]


def export(name, selection):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in selection:
        o.select_set(True)
    bpy.context.view_layer.objects.active = selection[0]
    bpy.ops.export_scene.gltf(filepath=str(out / name), export_format='GLB',
                             use_selection=True, export_apply=True)


export('original.glb', objects)
dg = bpy.context.evaluated_depsgraph_get()
copies = []
for o in objects:
    mesh = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    copy = bpy.data.objects.new(o.name + ' evaluated UV', mesh)
    bpy.context.collection.objects.link(copy)
    copy.matrix_world = o.matrix_world.copy()
    copies.append(copy)
for o in objects:
    o.hide_set(True)
    o.select_set(False)
for o in copies:
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(island_margin=.015)
    bpy.ops.object.mode_set(mode='OBJECT')
    o.select_set(False)
export('uv.glb', copies)
