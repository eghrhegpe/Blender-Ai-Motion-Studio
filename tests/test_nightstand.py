# test-suite: manual
"""blender --factory-startup -b model.blend --python-exit-code 1 -P test_nightstand.py"""
import bpy,bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
objs=sorted([o for o in bpy.context.scene.objects if o.type=='MESH'],key=lambda o:o.name)
assert len(objs)==4
def tree(o,dy=0):
    return BVHTree.FromPolygons([o.matrix_world@v.co+Vector((0,dy,0)) for v in o.data.vertices],[list(f.vertices) for f in o.data.polygons])
for o in objs:
    bm=bmesh.new()
    bm.from_mesh(o.data)
    assert all(e.is_manifold for e in bm.edges)
    bm.free()
    print(o.name,tuple(round(x,5) for x in o.dimensions),tuple(round(x,5) for x in o.location))
up,low,body,top=[bpy.data.objects[n] for n in ('上层抽屉','下层抽屉','柜体','顶板')]
def zspan(o):
    z=[(o.matrix_world @ v.co).z for v in o.data.vertices]
    return min(z), max(z)
# An object may retain its native rotation after shell reuse. Local dimensions
# and object origin are not a world-space height/clearance measurement.
assert abs(zspan(top)[1]-.54)<1e-5
assert abs(zspan(up)[0]-zspan(low)[1]-.01)<1e-5
assert abs(low.location.y-up.location.y-.14)<1e-5
assert not tree(body).overlap(tree(low))
others=[tree(o) for o in (body,low,top)]
for mm in range(141):
    moving=tree(up,mm/1000)
    assert all(not t.overlap(moving) for t in others),mm
print('141 positions OK')
