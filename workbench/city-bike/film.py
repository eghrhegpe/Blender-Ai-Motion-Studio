"""Export the saved street take, omitting the animation's endpoint."""
from pathlib import Path
import bpy

scene=bpy.context.scene
scene.frame_end=144
scene.render.image_settings.file_format='FFMPEG'
scene.render.ffmpeg.format='MPEG4'
scene.render.ffmpeg.codec='H264'
scene.render.ffmpeg.constant_rate_factor='HIGH'
scene.render.filepath=str(Path(__file__).resolve().parent/'street.mp4')
bpy.ops.render.render(animation=True)
