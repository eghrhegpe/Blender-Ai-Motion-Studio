"""Run with Blender on headphones.blend. Distances are in metres."""
from pathlib import Path
import sys
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'modeling-knowledge'))
from mk_lib import bvh_from, evaluated_geometry

scene = bpy.context.scene
objects = scene.objects
slides = [objects['Slide.'+side] for side in 'LR']


def tree(obj):
    return bvh_from(*evaluated_geometry(obj))


scene.frame_set(1)
fixed = {obj.name: tree(obj) for obj in bpy.data.collections['Oak stand'].objects}
guides = {side: [tree(objects[key+'.'+side]) for key in ('Guide','Ferrule')]
          for side in 'LR'}
history = []
for frame in range(1,98):
    scene.frame_set(frame)
    a,b = [o.matrix_world.translation.copy() for o in slides]
    assert max(abs(a.x+b.x),abs(a.y-b.y),abs(a.z-b.z)) < 1e-6
    history.append(a.z)
    for side in 'LR':
        tongue = tree(objects['Tongue.'+side])
        assert not any(tongue.overlap(g) for g in guides[side]), (frame, side)
    if frame in (1,49,97):
        for slide in slides:
            for part in slide.children_recursive:
                if part.type in ('MESH','CURVE'):
                    moving = tree(part)
                    for name, stand in fixed.items():
                        assert not moving.overlap(stand), (frame, part.name, name)
assert abs(history[0]-history[-1]) < 1e-6
assert abs(history[0]-history[48]-.025) < 1e-6
assert max(history)-min(history) < .025001
print('97 samples, mirrored sliders, 25 mm travel, return and stand checks passed')
