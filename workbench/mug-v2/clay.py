"""灰模多视角检查：无头 Blender 读取 model.blend，输出造型对比用的素模渲染。"""
import bpy, math, sys, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out_dir = os.path.abspath(argv[0])
os.makedirs(out_dir, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(argv[1]))

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 900
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass

# 中性灰世界
world = bpy.data.worlds.new("ClayWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.16, 0.17, 0.19, 1)
bg.inputs[1].default_value = 0.6

# 素模材质：覆盖所有网格
clay = bpy.data.materials.new("Clay")
clay.use_nodes = True
bsdf = clay.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.72, 0.70, 0.67, 1)
bsdf.inputs["Roughness"].default_value = 0.52
for ob in list(scene.objects):
    if ob.type == 'MESH':
        ob.data.materials.clear()
        ob.data.materials.append(clay)
        for p in ob.data.polygons:
            p.use_smooth = True

# 地面
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.002))
floor = bpy.context.object
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True
fb = fm.node_tree.nodes.get("Principled BSDF")
fb.inputs["Base Color"].default_value = (0.10, 0.105, 0.115, 1)
fb.inputs["Roughness"].default_value = 0.7
floor.data.materials.append(fm)

# 灯光：主光 + 补光 + 轮廓光
def area(name, loc, energy, size, target):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy
    data.size = size
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob

area("Key", (3.5, -4.5, 5.0), 900, 4.0, (0.3, 0, 1.0))
area("Fill", (-4.0, -3.0, 2.5), 260, 5.0, (0.3, 0, 1.0))
area("Rim", (1.0, 4.5, 3.5), 420, 3.0, (0.3, 0, 1.1))

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

def shoot(name, loc, target, ortho=None, lens=70):
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if ortho:
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = ortho
    else:
        cam_data.type = 'PERSP'
        cam_data.lens = lens
    scene.render.filepath = os.path.join(out_dir, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", scene.render.filepath, flush=True)

shoot("side_ortho", (0.35, -8.0, 1.05), (0.35, 0, 1.05), ortho=3.25)
shoot("front_ortho", (8.0, 0.0, 1.05), (0.35, 0, 1.05), ortho=3.25)
shoot("threequarter", (4.0, -4.2, 2.55), (0.35, 0, 1.0), lens=72)
shoot("back_threequarter", (-3.6, -3.9, 2.3), (0.0, 0, 1.0), lens=72)
shoot("top", (1.6, -1.8, 5.4), (0.30, 0, 1.0), lens=72)
