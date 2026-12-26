"""Test framing, road width and environment occlusion at each integer frame."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view

scene=bpy.context.scene
objects=scene.objects
verts=[]
faces=[]
for coll in scene.collection.children:
    if coll.name[:2] not in ('01','02','03','04'):
        continue
    for obj in coll.objects:
        if obj.type!="MESH":
            continue
        offset=len(verts)
        verts.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend([offset+i for i in p.vertices] for p in obj.data.polygons)
street=BVHTree.FromPolygons(verts,faces)
scene.frame_set(145)
along=objects['Travel'].location.xy.normalized()
across=Vector((-along.y,along.x))
max_offset=0
margin=1
for f in range(1,146):
    scene.frame_set(f)
    eye=scene.camera.matrix_world.translation
    targets=[objects['Helmet'].matrix_world @ Vector((0,0,.18)),
             objects['Seat contact'].matrix_world.translation]
    for side in ('Rear','Front'):
        axle=objects[side+' wheel'].matrix_world.translation
        max_offset=max(max_offset,abs(across.dot(axle.xy)))
        targets.extend((axle,axle+Vector((0,0,-.31))))
    for target in targets:
        point=world_to_camera_view(scene,scene.camera,target)
        margin=min(margin,point.x,1-point.x,point.y,1-point.y)
        ray=target-eye
        assert street.ray_cast(eye,ray.normalized(),ray.length)[0] is None,(f,target)
print('Closest wheel centre to kerb',2.67-max_offset,'m; min frame margin',margin)
assert max_offset+.335<2.67 and margin>.025
