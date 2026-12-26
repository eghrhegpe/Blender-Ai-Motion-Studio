"""Test the clock as a linked collection without saving over the study."""
from pathlib import Path
import bpy
from mathutils import Vector

here = Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(here.parent/'student-study-corner/student-study-corner.blend'))
scene = bpy.context.scene
with bpy.data.libraries.load(str(here/'desk-clock.blend'), link=True) as (src, dst):
    dst.collections = [name for name in src.collections if name != 'Studio']
clock, = dst.collections
instance = bpy.data.objects.new('Desk clock', None)
scene.collection.objects.link(instance)
instance.instance_type = 'COLLECTION'
instance.instance_collection = clock
instance.location = (-.065, .407, .7625)
instance.rotation_euler.z = -.16
scene.frame_set(41)
cam = scene.camera
cam.location = (.19, -.32, 1.09)
cam.rotation_euler = (Vector((-.065,.396,.826))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.ortho_scale = .46
scene.cycles.samples = 32
scene.render.filepath = str(here/'in-room.png')
bpy.ops.render.render(write_still=True)
