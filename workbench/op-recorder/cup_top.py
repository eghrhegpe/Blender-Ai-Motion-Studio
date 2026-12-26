"""Controlled variant of freehand.py: change only the selection before inset."""
import bmesh
import bpy


def session():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.5, depth=0.8)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    # Use the upper cap, which faces +Z, rather than fixed vertex or face IDs.
    bm = bmesh.from_edit_mesh(bpy.context.object.data)
    top, = [face for face in bm.faces if face.normal.z > .999]
    top.select_set(True)
    bmesh.update_edit_mesh(bpy.context.object.data)
    bpy.ops.mesh.inset(thickness=0.04, depth=0.0)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={'value': (0, 0, -0.68)})
    bpy.ops.object.mode_set(mode='OBJECT')
