"""Optional upstream check in Blender 5.1.2; no save and no geometry changes."""
import bpy
from mathutils import Vector

assert bpy.app.version[:3] == (5,1,2)
s=bpy.context.scene
print('Blender',bpy.app.version_string,'objects',len(s.objects),'cameras',len(bpy.data.cameras))
print('external libraries',len(bpy.data.libraries),'images',[(i.name,i.source) for i in bpy.data.images][:12])
print('text blocks',len(bpy.data.texts))
cam=s.objects['STILL_04']
print(cam.name,tuple(cam.location),cam.data.lens,'mm')
for obj in sorted(s.objects,key=lambda o:o.name):
    if 'PropagationCloche' in obj.name:
        points=[obj.matrix_world @ Vector(v) for v in obj.bound_box]
        spans=[round(1000*(max(p[i] for p in points)-min(p[i] for p in points)),3) for i in range(3)]
        print(obj.name,obj.active_material.name,spans,'mm')
