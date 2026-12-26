"""blender -b glasses-study.blend -P check_fold.py"""
import bpy
from mathutils.bvhtree import BVHTree

scene=bpy.context.scene
parts=bpy.data.collections['01 · Eyewear · editable parts'].objects
def tree(o):
    e=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=e.to_mesh()
    t=BVHTree.FromPolygons([e.matrix_world @ v.co for v in mesh.vertices],[f.vertices[:] for f in mesh.polygons])
    e.to_mesh_clear()
    return t

fixed={o:tree(o) for o in parts if o.type!='EMPTY' and not o.parent}
contacts={}
for frame in range(91,142):
    scene.frame_set(frame)
    moving={o:tree(o) for o in parts if o.parent}
    for o,t in moving.items():
        for p,u in (fixed|moving).items():
            if o.parent==p.parent or p.parent and o.name>p.name: continue
            if t.overlap(u): contacts.setdefault((o.name,p.name),[]).append(frame)
for pair,frames in contacts.items():
    print(pair, min(frames),max(frames),len(frames))
