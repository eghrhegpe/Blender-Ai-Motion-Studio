"""Generate four deliberate defects in copies of the real A sink; no source overwrite."""
import bpy, bmesh, pathlib, json, sys, time
from mathutils import Vector
from mathutils.bvhtree import BVHTree
source,root=map(pathlib.Path,sys.argv[sys.argv.index('--')+1:])
source=source.resolve(); root.mkdir(parents=True,exist_ok=False)
def load():
    bpy.ops.wm.open_mainfile(filepath=str(source))
    bpy.context.preferences.filepaths.save_version=0
    return next(o for o in bpy.context.scene.objects if o.type=='MESH')
def eval_geom(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
    me.calc_loop_triangles();v=[ob.matrix_world@x.co for x in me.vertices];t=[tuple(x.vertices) for x in me.loop_triangles]
    ev.to_mesh_clear();return v,t
def save(label,mutator):
    ob=load();detail=mutator(ob) or {}
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(root/(label+'.blend')))
    return detail
def thick(ob):
    m=next(m for m in ob.modifiers if m.type=='SOLIDIFY')
    m.thickness=.0036
    return {'thickness_mm':3.6}
def floating(ob):
    ob.location.z+=.010
    return {'offset_mm':10}
def plug(ob):
    v,t=eval_geom(ob)
    tree=BVHTree.FromPolygons(v,t,all_triangles=True)
    x,y=.12,0
    p,n,i,d=tree.ray_cast(Vector((x,y,.5)),Vector((0,0,1)),1)
    assert p is not None
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,p.z-.0095))
    b=bpy.context.object;b.name='underside_interference';b.dimensions=(.012,.012,.02)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return {'defect':'underside box crosses outer shell','ray_hit_z':p.z}
def missing(ob):
    bm=bmesh.new();bm.from_mesh(ob.data)
    selected=[f for f in bm.faces if (ob.matrix_world@f.calc_center_median()).y>.195 and (ob.matrix_world@f.calc_center_median()).z>.865]
    assert selected
    count=len(selected)
    bmesh.ops.delete(bm,geom=selected,context='FACES')
    bm.to_mesh(ob.data);bm.free()
    return {'rear_faces_deleted':count}
cases={}
for n,fn in [('baseline',lambda ob:None),('thickness',thick),('floating',floating),('underside_collision',plug),('missing_rear',missing)]:
    cases[n]=save(n,fn)
(root/'injection.json').write_text(json.dumps(cases,indent=2))
print('ABC_FAULTS',json.dumps(cases))
