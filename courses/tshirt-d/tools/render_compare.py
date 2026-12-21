"""Render eight matched views of any T-shirt variant blend.

Usage:
  blender -b --factory-startup --python courses/tshirt-d/tools/render_compare.py -- <model.blend> <outdir>

All variants use the same Workbench matcap, beige fabric-like object color, camera set,
resolution and cage extraction so screenshots can be compared side by side.
"""
import os
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
blend, outdir = args[0], args[1]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'MATCAP'
sh.studio_light = 'basic_bright.exr'
sh.color_type = 'OBJECT'
sh.show_shadows = True
sh.show_cavity = True
sh.cavity_type = 'BOTH'
sh.curvature_ridge_factor = 1.0
sh.curvature_valley_factor = 1.0
sh.show_object_outline = True
sh.object_outline_color = (0.02, 0.02, 0.025)
sc.display.render_aa = '16'
sc.render.resolution_x = 900
sc.render.resolution_y = 720
sc.render.resolution_percentage = 100
sc.render.film_transparent = False
world = bpy.data.worlds.new('W')
sc.world = world
world.color = (0.045, 0.052, 0.062)
FABRIC = (0.86, 0.82, 0.73, 1)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
for ob in meshes:
    ob.color = FABRIC
    mat = bpy.data.materials.new('Compare_' + ob.name)
    mat.diffuse_color = FABRIC
    ob.data.materials.clear()
    ob.data.materials.append(mat)
cam_data = bpy.data.cameras.new('CompareCam')
cam = bpy.data.objects.new('CompareCam', cam_data)
sc.collection.objects.link(cam)
sc.camera = cam


def setup_cam(loc, target, ortho=None, lens=50, clip=.01):
    cam_data.type = 'ORTHO' if ortho else 'PERSP'
    if ortho:
        cam_data.ortho_scale = ortho
    cam_data.lens = lens
    cam_data.clip_start = clip
    cam_data.clip_end = 20
    cam.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def render(name):
    sc.render.filepath = os.path.join(outdir, name + '.png')
    bpy.ops.render.render(write_still=True)


# Same evaluation cameras for B / B2 / C / D. Model front is -Y.
setup_cam((0, -3, 0.34), (0, 0, 0.34), ortho=1.02)
render('front')
setup_cam((3, 0, 0.34), (0, 0, 0.34), ortho=1.02)
render('side')
setup_cam((0, 3, 0.34), (0, 0, 0.34), ortho=1.02)
render('back')
setup_cam((1.6, -2.4, 1.35), (0, 0, 0.34), ortho=1.05)
render('hero')
setup_cam((0.35, -1.0, 0.95), (0, 0, 0.64), ortho=0.34)
render('neckline')
setup_cam((0.72, -1.1, 0.12), (0.255, 0.0, 0.47), ortho=0.46)
render('armpit')
setup_cam((2.0, -0.65, 0.62), (0.40, 0.0, 0.44), ortho=0.30)
render('cuff')

# Control cage: keep Mirror (and other non-smoothing modifiers), drop Subdivision/Solidify/Bevel,
# evaluate, then draw the evaluated surface as a thin wireframe. All variants yield their control cage.
dg = bpy.context.evaluated_depsgraph_get()
for ob in meshes:
    for m in ob.modifiers:
        m.show_viewport = m.type not in ('SUBSURF', 'SOLIDIFY', 'BEVEL')
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
for ob in meshes:
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    wire = bpy.data.objects.new('WIRE_' + ob.name, me)
    sc.collection.objects.link(wire)
    wire.matrix_world = ob.matrix_world.copy()
    wire.color = (0.55, 0.86, 1.0, 1)
    mat = bpy.data.materials.new('Wire_' + ob.name)
    mat.diffuse_color = wire.color
    me.materials.clear()
    me.materials.append(mat)
    wm = wire.modifiers.new('WF', 'WIREFRAME')
    wm.thickness = 0.0038
    wm.use_replace = True
    wm.use_even_offset = False
    ob.hide_render = True
sh.light = 'FLAT'
sh.show_cavity = False
sh.show_shadows = False
sh.show_object_outline = False
setup_cam((0, -3, 0.38), (0, 0, 0.34), ortho=1.05)
render('cage')
print('RENDER_OK', outdir)