"""Test the headphones as a linked collection without saving over the study."""
from pathlib import Path
import bpy
from mathutils import Vector

here = Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(here.parent/'student-study-corner/student-study-corner.blend'))
scene = bpy.context.scene
with bpy.data.libraries.load(str(here/'headphones.blend'), link=True) as (src, dst):
    dst.collections = [name for name in src.collections if name in ('NAGI Headphones', 'Oak stand')]
assert len(dst.collections) == 2
for group in dst.collections:
    instance = bpy.data.objects.new(group.name, None)
    scene.collection.objects.link(instance)
    instance.instance_type = 'COLLECTION'
    instance.instance_collection = group
    instance.location = (-.068, .424, .8175)
    instance.rotation_euler.z = -.31
scene.frame_set(49)
cam = scene.camera
cam.location = (.19, -.32, 1.09)
cam.rotation_euler = (Vector((-.068,.424,.90))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.ortho_scale = .58
scene.cycles.samples = 20
scene.render.filepath = str(here/'in-room.png')
bpy.ops.render.render(write_still=True)
