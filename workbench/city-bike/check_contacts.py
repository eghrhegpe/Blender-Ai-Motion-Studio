"""Report evaluated rider vs bicycle surface overlaps, grouped by part."""
from collections import defaultdict
from mathutils import Vector
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

scene=bpy.context.scene
groups=bpy.data.collections
def surfaces(collection):
    return [obj for obj in groups[collection].all_objects if obj.type in {'MESH','CURVE'}]

rider=surfaces('Sora • rider')
bike=surfaces('KAZE')
hits=defaultdict(set)
for f in range(1,146):
    scene.frame_set(f)
    deps=bpy.context.evaluated_depsgraph_get()
    base=scene.objects['Ground correction'].matrix_world.inverted()
    matrices={}
    trees={}

    def bounds(objects):
        boxes=[]
        for obj in objects:
            ev=obj.evaluated_get(deps)
            m=base @ ev.matrix_world
            matrices[obj]=m
            boxes.append([tuple(m @ Vector(v)) for v in ev.bound_box])
        boxes=np.asarray(boxes)
        return boxes.min(1),boxes.max(1)

    def tree(obj):
        if obj not in trees:
            ev=obj.evaluated_get(deps)
            mesh=ev.to_mesh()
            try:
                mesh.transform(matrices[obj])
                mesh.calc_loop_triangles()
                trees[obj]=BVHTree.FromPolygons([v.co for v in mesh.vertices],
                    [t.vertices for t in mesh.loop_triangles],all_triangles=True)
            finally:
                ev.to_mesh_clear()
        return trees[obj]

    lo,hi=bounds(rider)
    lower,upper=bounds(bike)
    for i,j in zip(*np.where(((hi[:,None]>=lower)&(lo[:,None]<=upper)).all(2))):
        a,b=rider[i],bike[j]
        if tree(a).overlap(tree(b)):
            hits[a.name,b.name].add(f)
for pair,frames in sorted(hits.items()):
    print(*pair,len(frames))
unexpected={pair for pair in hits if not (
    pair[0].startswith('Outsole') and pair[1].startswith('Tread'))}
assert not unexpected, unexpected
print('145 frames: no unexpected rider/bike surface crossings')
