"""KAZE evaluated motion and stationary wheel clearances."""
import bpy
import sys
from pathlib import Path
from math import tau, radians
import numpy as np
from mathutils import Vector, Matrix

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'modeling-knowledge'))
from mk_lib import bvh_from, evaluated_geometry

s=bpy.context.scene
s.frame_set(1)
o=s.objects
trees={name:bvh_from(*evaluated_geometry(o[name])) for name in
       ('Front Whitewall','Rear Whitewall','Mudguard','Mudguard.001')}
clashes=[]
for name in ['Chassis','Market basket','Guards and lamps']:
    for part in bpy.data.collections[name].objects:
        if part.type not in ('MESH','CURVE'):
            continue
        tree=bvh_from(*evaluated_geometry(part))
        for target,other in trees.items():
            if name=='Guards and lamps' and target.startswith('Mudguard'):
                continue
            if tree.overlap(other):
                clashes.append((part.name,target))
print('Clearance intersections',clashes)
for frame in range(1,98):
    s.frame_set(frame)
    theta=(frame-1)*2*tau/96
    for side,x in [('Rear',-.54),('Front',.54)]:
        wheel=o[side+' wheel']
        assert abs(wheel.matrix_world.translation.x-x-.335*theta)<1e-5
        assert abs(wheel.rotation_euler.y-theta)<1e-5
    assert abs(o['Crank spindle'].rotation_euler.y-theta/2)<1e-5
    for sign in (-1,1):
        m=o['Pedal '+str(sign)].matrix_world
        assert (m.to_3x3()@Vector((0,0,1))-Vector((0,0,1))).length<1e-5
        assert m.translation.z>.12
print('Motion OK: 97 frames')
assert not clashes

# Verify the saved linkage independently of the animation channels.
root=o['Travel']
fork=o['Steering']
front=o['Front wheel']
attached=[front,o['Lamp shell'],o['Swept bar'],o['Mudguard.001'],
          *bpy.data.collections['Market basket'].objects]
rest={part:part.matrix_world.copy() for part in attached}
origin=fork.matrix_world.copy()
travel=root.matrix_world.translation.copy()
tire=o['Front Whitewall']
vertices=np.array([tuple(v.co) for v in tire.data.vertices])
heights=[]
for frame in range(97,194):
    s.frame_set(frame)
    angle=radians(root['steering_deg'])
    if frame in (97,121,169,193):
        assert abs(angle-radians({97:0,121:30,169:-30,193:0}[frame]))<1e-6
    assert (root.matrix_world.translation-travel).length<1e-6
    rotation=origin @ Matrix.Rotation(angle,4,'Z') @ origin.inverted()
    compensation=o['Ground correction'].matrix_world
    expected=compensation @ Matrix.Translation(-compensation.translation) @ rotation
    for part in attached:
        assert np.allclose(part.matrix_world,expected @ rest[part],atol=3e-6), (part.name,frame)
    if (frame-97)%8==0:
        tubes=[bvh_from(*evaluated_geometry(o[key])) for key in ('Cradle','Step through','Seat tube')]
        for part in (tire,o['Mudguard.001']):
            surface=bvh_from(*evaluated_geometry(part))
            assert not any(surface.overlap(tube) for tube in tubes), (part.name,frame)
    row=np.array(tire.matrix_world[2])
    heights.append((vertices @ row[:3]).min()+row[3])
print('Tyre ground range (mm)',min(heights)*1000,max(heights)*1000)
assert max(map(abs,heights)) < .0005
