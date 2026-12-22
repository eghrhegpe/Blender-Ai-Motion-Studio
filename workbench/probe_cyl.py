import bpy, math
bpy.ops.wm.read_factory_settings(use_empty=True)
print('ENGINES', [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items])
for n in (8,24,32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n)
    ob=bpy.context.object
    best=max(ob.data.polygons, key=lambda p: p.normal.x if abs(p.normal.z)<0.1 else -9)
    c=best.center
    ang=math.degrees(math.atan2(c.y,c.x))
    print('N',n,'closest side face center angle to +X:',round(ang,3),'normal',[round(x,3) for x in best.normal])
    bpy.data.objects.remove(ob,do_unlink=True)
