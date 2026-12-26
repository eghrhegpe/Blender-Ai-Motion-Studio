"""Render a sunlit still separately from the Workbench animation."""
from pathlib import Path
import bpy

s=bpy.context.scene
s.frame_set(38)
s.render.engine='CYCLES'
s.cycles.samples=16
s.cycles.max_bounces=4
s.cycles.use_denoising=False
s.render.image_settings.file_format='PNG'
s.render.filepath=str(Path(__file__).resolve().parent/'sunset.png')
bpy.ops.render.render(write_still=True)
