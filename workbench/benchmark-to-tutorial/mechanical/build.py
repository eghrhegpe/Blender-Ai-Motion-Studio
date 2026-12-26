"""Run in a fresh Blender process. Design coordinates and Blender units are mm."""
import json
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

OUT = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = .001
scene.unit_settings.length_unit = 'MILLIMETERS'
scene.render.engine = 'CYCLES'
scene.cycles.samples = 18
scene.cycles.use_denoising = False
scene.render.resolution_x = 950
scene.render.resolution_y = 710
scene.render.resolution_percentage = 100
scene.render.use_file_extension = True
scene.world = bpy.data.worlds.new('Studio')
scene.world.color = (.18, .22, .3)
scene.render.film_transparent = True
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.file_format = 'PNG'
scene.render.use_persistent_data = False
log = []


def box(name, low, high):
    a, b = Vector(low), Vector(high)
    bpy.ops.mesh.primitive_cube_add(size=2, location=(a+b)/2)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = b-a
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def drill(name, a, b, diameter):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=diameter/2,
                                        depth=(b-a).length, location=(a+b)/2)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()
    return obj


def snapshot(label):
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bm = bmesh.new()
    bm.from_mesh(evaluated.data)
    volume = bm.calc_volume(signed=True)
    bad = sum(not e.is_contiguous for e in bm.edges)
    log.append(dict(step=label, faces=len(bm.faces), volume_mm3=round(volume, 3),
                    non_contiguous_edges=bad))
    bm.free()
    print(log[-1])
    assert not bad and volume > 0
    if len(log) > 1:
        assert (log[-1]["volume_mm3"] - log[-2]["volume_mm3"]) * (1 if label.startswith("UNION") else -1) > 0


def feature(tool, operation='DIFFERENCE'):
    tool.display_type = 'WIRE'
    tool.hide_render = True
    tool.hide_set(True)
    mod = body.modifiers.new(tool.name, 'BOOLEAN')
    mod.operation = operation
    mod.solver = 'EXACT'
    mod.object = tool
    snapshot(operation+' '+tool.name)
    return mod


outline = [(0, 0), (132, 0), (132, 42), (96, 78), (0, 78)]
mesh = bpy.data.meshes.new('XZ section')
mesh.from_pydata([(x, y, z) for y in (0, 86) for x, z in outline], [],
                 [list(range(5)), list(reversed(range(5, 10)))] +
                 [(i, i+5, (i+1)%5+5, (i+1)%5) for i in range(5)])
body = bpy.data.objects.new('JX-03', mesh)
scene.collection.objects.link(body)
paint = bpy.data.materials.new('Petrol blue')
paint.diffuse_color = (.055, .32, .39, 1)
paint.metallic = .36
paint.roughness = .32
mesh.materials.append(paint)
snapshot('XZ prism')

plate = box('Flange', (-12, -10, 0), (144, 96, 12))
bm = bmesh.new()
bm.from_mesh(plate.data)
for point, radius, segments in [((-12, -10, 6), 2, 16), ((27, -10, 0), 1, 1)]:
    p = Vector(point) - plate.location
    edge = next(e for e in bm.edges if e.calc_length() > 5 and
                abs(sum((v.co-p).length for v in e.verts)-e.calc_length()) < .0001)
    bmesh.ops.bevel(bm, geom=[edge], offset=radius, segments=segments,
                    affect='EDGES', profile=.5)
bm.to_mesh(plate.data)
bm.free()
feature(plate, 'UNION')
feature(box('Left', (10, 12, 12), (56, 74, 68)))
feature(box('Right', (64, 12, 12), (112, 74, 48)))
feature(drill('Transfer', (55, 43, 34), (65, 43, 34), 18))
feature(drill('Return', (84, 73, 30), (84, 87, 30), 18))
feature(drill('Boss', (32, -6, 38), (32, 1, 38), 34), 'UNION')
feature(drill('Inlet', (32, -7, 38), (32, 13, 38), 22))
normal = Vector((1, 0, 1)).normalized()
mouth = Vector((114, 43, 60))
feature(drill('Pressure', mouth+normal, mouth-42*normal, 12))
feature(box('Drain', (22, 36, -1), (42, 50, 13)))
for y in [20, 66]:
    feature(drill('Thread pilot', (6, y, 62), (6, y, 79), 5))
for x in [-6, 138]:
    for y in [-4, 90]:
        feature(drill('Mount', (x, y, -1), (x, y, 13), 7))

# Measure first intersections in the evaluated body, in its identity frame.
ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
checks = {}
def probe(name, p, direction, expected):
    hit, location, _, _ = ev.ray_cast(p, direction)
    distance = (location-Vector(p)).length if hit else None
    assert (distance is None if expected is None else
            hit and abs(distance-expected) < .01), (name, distance)
    checks[name] = round(distance, 4) if hit else 'clear'


probe('Inlet to rear wall', (32,-10,38), (0,1,0), 84)
probe('Transfer to right wall', (32,43,34), (1,0,0), 80)
probe('Return to front wall', (84,90,30), (0,-1,0), 78)
probe('Slanted bore to floor', mouth+normal, -normal, 1+48*2**.5)
probe('Drain to ceiling', (32,43,-5), (0,0,1), 73)
probe('Blind hole bottom', (6,20,80), (0,0,-1), 18)
for x in [-6,138]:
    for y in [-4,90]:
        probe(f'Mount {x},{y}', (x,y,-1), (0,0,1), None)

cut = feature(box('Section Y43', (-20,-20,-5), (150,43,90)))
(OUT/'trace.json').write_text(json.dumps(dict(blender=bpy.app.version_string,
                              stages=log, uncut_ray_distances_mm=checks), indent=2)+'\n')
target = Vector((66,43,32))
def point_at(obj):
    obj.rotation_euler = (target-obj.location).to_track_quat('-Z','Y').to_euler()


for pos, power in [((-65,-165,245), 1300000), ((255,120,220), 910000),
                   ((110,-160,75), 450000)]:
    bpy.ops.object.light_add(type='AREA', location=pos)
    lamp = bpy.context.object
    lamp.data.energy = power
    lamp.data.size = 140
    point_at(lamp)
    lamp.hide_set(True)
bpy.ops.object.camera_add()
cam = scene.camera = bpy.context.object
cam.data.type = 'ORTHO'
cam.data.clip_end = 2000
cam.hide_set(True)
bpy.ops.object.select_all(action='DESELECT')
body.select_set(True)
bpy.context.view_layer.objects.active = body
for section in (True, False):
    cam.location = (66,-320,32) if section else (270,-300,241)
    cam.data.ortho_scale = 180 if section else 216
    point_at(cam)
    cut.show_viewport = cut.show_render = section
    scene.render.filepath = str(OUT / ('section.png' if section else 'valve.png'))
    bpy.ops.render.render(write_still=True)
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        view = area.spaces.active
        view.region_3d.view_location = target
        view.region_3d.view_distance = 223
        view.region_3d.view_rotation = cam.rotation_euler.to_quaternion()
        view.shading.color_type = 'MATERIAL'
scene.render.filepath = '//valve.png'
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'valve.blend'), compress=True)
