import bpy, sys, os
from mathutils import Vector

out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(sys.argv[sys.argv.index("--") + 2]))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 900
scene.render.resolution_y = 900
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.35, 0.37, 0.40, 1)
bg.inputs[1].default_value = 1.0
mat = bpy.data.materials.new("Glaze")
mat.use_nodes = True
b = mat.node_tree.nodes.get("Principled BSDF")
b.inputs["Base Color"].default_value = (0.72, 0.36, 0.20, 1)
b.inputs["Roughness"].default_value = 0.12
b.inputs["Metallic"].default_value = 0.0
for ob in scene.objects:
    if ob.type == 'MESH':
        ob.data.materials.clear(); ob.data.materials.append(mat)
        for p in ob.data.polygons: p.use_smooth = True

def area(name, loc, energy, size, target):
    data = bpy.data.lights.new(name, 'AREA'); data.energy = energy; data.size = size
    o = bpy.data.objects.new(name, data); scene.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()

area("Key", (3.5, -4.5, 5.0), 1200, 1.2, (0.3, 0, 1.0))
area("Fill", (-4.0, -3.0, 2.5), 300, 3.0, (0.3, 0, 1.0))
area("Rim", (1.0, 4.5, 3.5), 500, 1.5, (0.3, 0, 1.1))
cam_data = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam.location = (4.0, -4.2, 2.55); cam_data.lens = 72
cam.rotation_euler = (Vector((0.35, 0, 1.0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(out, "glossy_threequarter.png")
bpy.ops.render.render(write_still=True)
print("DONE", flush=True)
