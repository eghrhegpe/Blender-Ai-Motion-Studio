"""KAZE evaluated motion and stationary wheel clearances."""
import bpy
import sys
from pathlib import Path
from math import tau
from mathutils import Vector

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
