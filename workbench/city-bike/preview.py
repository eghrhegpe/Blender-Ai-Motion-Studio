"""Lightweight tracking shot with stationary distance marks for judging roll."""
import sys
from pathlib import Path
import bpy

s=bpy.context.scene
s.render.engine='BLENDER_WORKBENCH'
s.display.shading.color_type='MATERIAL'
s.display.render_aa='FXAA'
s.render.resolution_percentage=60
s.render.image_settings.file_format='FFMPEG'
s.render.ffmpeg.format='MPEG4'
s.render.ffmpeg.codec='H264'
s.render.ffmpeg.constant_rate_factor='HIGH'
s.render.filepath=str(Path(__file__).resolve().parent/'roll.mp4')
if "--steer" in sys.argv:
    from mathutils import Vector
    s.camera.location=(2.3,-2.3,2.55)
    s.camera.rotation_euler=(Vector((.06,0,.48))-s.camera.location).to_track_quat("-Z","Y").to_euler()
    s.camera.data.lens=59
    s.render.filepath=str(Path(__file__).resolve().parent/"steer.mp4")
    s.frame_start=97
s.render.fps=12
s.frame_end=s.frame_start+95
if "--ride" in sys.argv:
    s.render.filepath=str(Path(__file__).resolve().parent/("rider.mp4" if "--rider" in sys.argv else "ride.mp4"))
    s.frame_end=144
s.frame_step=2
if "--rider" in sys.argv:
    s.render.fps=24
    s.frame_step=1
    s.render.resolution_percentage=80
if "--ride" not in sys.argv:
    paint=bpy.data.materials.new('Lane paint')
    paint.diffuse_color=(.96,.87,.61,1)
    for i in range(-5,15):
        bpy.ops.mesh.primitive_cube_add(size=1,location=(i*.5,-.27,.0005))
        marker=bpy.context.object
        marker.dimensions=(.24,.025,.001)
        marker.data.materials.append(paint)
bpy.ops.render.render(animation=True)
