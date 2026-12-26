"""Lightweight tracking shot with stationary distance marks for judging roll."""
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
s.render.fps=12
s.frame_end=96
s.frame_step=2
paint=bpy.data.materials.new('Lane paint')
paint.diffuse_color=(.96,.87,.61,1)
for i in range(-5,15):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(i*.5,-.27,.0005))
    marker=bpy.context.object
    marker.dimensions=(.24,.025,.001)
    marker.data.materials.append(paint)
bpy.ops.render.render(animation=True)
