"""Check saved transforms against independent handlebar, saddle and pedal landmarks."""
import bpy
from mathutils import Vector as V
from bpy_extras.object_utils import world_to_camera_view

s=bpy.context.scene
o=s.objects
s.frame_set(1)
start=o['Steering'].matrix_world.inverted()
maxima={}
def error(key,a,b):
    maxima[key]=max(maxima.get(key,0),(a-b).length)

for f in range(1,146):
    s.frame_set(f)
    base=o['Ground correction'].matrix_world
    error('seat',o['Seat contact'].matrix_world.translation,base @ V((.275,0,.565)))
    for sign,side in [(1,'L'),(-1,'R')]:
        grip=o['Steering'].matrix_world @ start @ V((.2315,sign*.2445,1.055))
        error('hand',o['Grip.'+side].matrix_world.translation,grip)
        sole=o['Pedal '+str(sign)].matrix_world @ V((0,0,.009))
        error('shoe',o['Sole.'+side].matrix_world.translation,sole)
        for upper,lower,length1,length2,endpoint in [
            ('Thigh','Shin',.425,.415,sole+base.to_3x3() @ V((-.077,0,.076))),
            ('Sleeve','Forearm',.294,.27,grip+o['Steering'].matrix_world.to_3x3() @ V((-.031,0,.034)))]:
            a,b=[o[name+'.'+side].matrix_world for name in (upper,lower)]
            error(upper,a @ V((0,0,length1)),b.translation)
            error(lower,b @ V((0,0,length2)),endpoint)
    p=world_to_camera_view(s,s.camera,o['Helmet'].matrix_world @ V((-.02,0,.186)))
    assert .01<p.y<.99,(f,p)
print('Max landmark errors (m)',maxima)
assert max(maxima.values())<.00001
