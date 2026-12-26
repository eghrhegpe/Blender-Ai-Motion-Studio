"""Measure tyre clearance and estimate tread slip from saved world transforms."""
from math import degrees
import bpy
import numpy as np
from mathutils import Vector

s=bpy.context.scene
o=s.objects
wheels=[o[side+' Whitewall'] for side in ('Front','Rear')]
vertices={w:np.array([tuple(v.co) for v in w.data.vertices]) for w in wheels}
samples={w:[] for w in wheels}
bank=[]
heading=[]
for f in range(1,146):
    s.frame_set(f)
    bank.append(degrees(o['Ground correction'].rotation_euler.x))
    heading.append(degrees(o['Travel'].rotation_euler.z))
    for w in wheels:
        m=w.matrix_world.copy()
        row=np.array(m[2])
        v=vertices[w]
        z=v @ row[:3]+row[3]
        p=m @ Vector(v[z.argmin()])
        samples[w].append((m,p))
    for sign in (-1,1):
        assert o['Pedal '+str(sign)].matrix_world.translation.z>.06
print('Bank',min(bank),max(bank),'yaw',min(heading),max(heading))
assert min(bank)<-10 and max(bank)>10 and max(heading)>30
assert abs(heading[-1])<1
for w,records in samples.items():
    heights=[p.z*1000 for _,p in records]
    distance=sum((b.translation-a.translation).length
                 for (a,_),(b,_) in zip(records,records[1:]))
    residual=[]
    for i in range(1,len(records)-1):
        prev=records[i-1][0]
        nxt=records[i+1][0]
        m,p=records[i]
        # Central differences in position and orientation. Only horizontal
        # residual is relevant; a discrete tread vertex is rarely at nadir.
        dq=nxt.to_quaternion() @ prev.to_quaternion().inverted()
        if dq.w<0:
            dq.negate()
        velocity=(nxt.translation-prev.translation+dq.axis.cross(p-m.translation)*dq.angle)/2
        residual.append(velocity.xy.length*1000)
    print(w.name,'m',distance,'clearance mm',min(heights),max(heights),
          'peak horizontal residual mm/frame',max(residual))
    assert max(map(abs,heights))<.1
    assert max(residual)<1
