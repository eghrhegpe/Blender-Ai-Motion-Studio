import bpy,bmesh,numpy as np,json,os,time,sys
from pathlib import Path
from mathutils import Vector
from mathutils.kdtree import KDTree
afile,bfile,output=map(Path,sys.argv[sys.argv.index('--')+1:]);
if output.exists(): raise FileExistsError(output)
def read_model(fp,name=None):
    ts=time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(fp),load_ui=False)
    scene=bpy.context.scene
    obj=bpy.data.objects.get(name) if name else next((o for o in scene.objects if o.type=='MESH' and len(o.data.vertices)==572),None)
    if obj is None: raise RuntimeError(str([(o.name,o.type) for o in scene.objects]))
    deps=bpy.context.evaluated_depsgraph_get()
    eo=obj.evaluated_get(deps);me=eo.to_mesh()
    p=np.array([eo.matrix_world@v.co for v in me.vertices])
    cage=np.array([obj.matrix_world@v.co for v in obj.data.vertices])
    faces=[tuple(f.vertices) for f in me.polygons]
    cog=dict(object=obj.name,cage_count=len(cage),eval_count=len(p),face_count=len(faces),reopen_and_evaluate_s=time.perf_counter()-ts)
    eo.to_mesh_clear()
    return p,cage,faces,cog,obj
start=time.perf_counter()
a,ac,af,ar,_=read_model(afile)
b,bc,bf,br,obj=read_model(bfile,"ABC_Native_Sink")
def distances(a,b):
    tree=KDTree(len(a))
    for i,p in enumerate(a):tree.insert(p,i)
    tree.balance()
    d=[tree.find(p)[2] for p in b]
    return max(d),float(np.sqrt(np.mean(np.square(d))))
def mesh_cmp(a,b):
    return dict(max_a_to_b=distances(b,a)[0],max_b_to_a=distances(a,b)[0],rms_a_to_b=distances(b,a)[1],rms_b_to_a=distances(a,b)[1])
def face_sig(p,f):
    return sorted(tuple(sorted(tuple(np.round(p[i],6)) for i in face)) for face in f)
report=dict(A=ar,B=br,cage=mesh_cmp(ac,bc),evaluated=mesh_cmp(a,b),world_face_coordinate_signature_1um_equal=face_sig(a,af)==face_sig(b,bf))
print("REOPEN",json.dumps(report))


tree=KDTree(len(a))
for i,p in enumerate(a):tree.insert(p,i)
tree.balance()
mapping=[tree.find(p)[1] for p in b]
def keys(faces):
    return sorted(tuple(sorted(f)) for f in faces)
report['vertex_map_one_to_one']=len(set(mapping))==len(a)
report['mapped_face_connectivity_equal']=report['vertex_map_one_to_one'] and keys(af)==keys([[mapping[i] for i in face] for face in bf])
report['saved_B_mesh_objects']=[o.name for o in bpy.context.scene.objects if o.type=='MESH']
output.write_text(json.dumps(report,indent=2))
print("REOPEN_CLEAN",json.dumps(report))
