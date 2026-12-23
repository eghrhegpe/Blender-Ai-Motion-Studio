"""Independent native evaluated-mesh oracle; run Blender -b -t 2 -P probe.py -- file..."""
import bpy, bmesh, numpy as np, pathlib, sys, time, json
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'engine'))
from topology_math import orientation_conflicts, self_intersections
from geometry_math import triangles_intersect
def geom(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();m.calc_loop_triangles()
    v=[ev.matrix_world@x.co for x in m.vertices];t=[tuple(x.vertices) for x in m.loop_triangles]
    bm=bmesh.new();bm.from_mesh(m)
    topo={'vertices':len(bm.verts),'edges':len(bm.edges),'faces':len(bm.faces),'euler':len(bm.verts)-len(bm.edges)+len(bm.faces),'boundary_edges':sum(e.is_boundary for e in bm.edges),'nonmanifold_edges':sum(not e.is_manifold for e in bm.edges)}
    bm.free();ev.to_mesh_clear()
    return v,t,topo
def analyze(path):
    t0=time.perf_counter();bpy.ops.wm.open_mainfile(filepath=str(path));open_s=time.perf_counter()-t0;t0=time.perf_counter()
    obs=sorted((o for o in bpy.context.scene.objects if o.type=='MESH'),key=lambda x:-len(x.data.vertices));ob=obs[0]
    v,t,topo=geom(ob);arr=np.array(v,dtype=float);tri=np.array(t,dtype=int)
    lo,hi=arr.min(0),arr.max(0);size=hi-lo;center=(lo+hi)/2
    topo['orientation_conflicts']=orientation_conflicts(tri)
    topo['self_intersections']=self_intersections(arr,tri)
    tree=BVHTree.FromPolygons(v,t,all_triangles=True)
    drain=tree.ray_cast(Vector((0,0,1)),Vector((0,0,-1)),1)[0]
    rear=tree.ray_cast(Vector((0,.218,1)),Vector((0,0,-1)),1)[0]
    front=tree.ray_cast(Vector((0,-.218,1)),Vector((0,0,-1)),1)[0]
    cross=0
    for other in obs[1:]:
        vv,tt,_=geom(other)
        othertree=BVHTree.FromPolygons(vv,tt,all_triangles=True)
        for i,j in tree.overlap(othertree):
            if triangles_intersect(tuple(tuple(v[k]) for k in t[i]),tuple(tuple(vv[k]) for k in tt[j])):cross+=1
    checks={'size':bool(np.max(abs(size-np.array([.56,.45,.1912])))<=.0005),
            'center':bool(np.max(abs(center-np.array([0,0,.8044])))<=.0005),
            'topology':all(topo[k]==expected for k,expected in [('euler',0),('boundary_edges',0),('nonmanifold_edges',0),('orientation_conflicts',0),('self_intersections',0)]),
            'bore_open':drain is None,
            'rear_flange':rear is not None and abs(rear.z-.9)<.002,
            'no_crossed_surfaces':cross==0}
    return {'open_s':open_s,'inspect_s':time.perf_counter()-t0,'object':ob.name,'mesh_count':len(obs),'size_mm':(1000*size).tolist(),'center_mm':(1000*center).tolist(),'modifiers':[(m.type,m.thickness if m.type=='SOLIDIFY' else None) for m in ob.modifiers],
            'topology':topo,'drain_hit':list(drain) if drain else None,'rear_hit':list(rear) if rear else None,'front_hit':list(front) if front else None,'cross_triangle_pairs':cross,'checks':checks}
args=sys.argv[sys.argv.index('--')+1:];output=pathlib.Path(args.pop(0));result={}
if output.exists(): raise FileExistsError(output)
for item in args:
    path=pathlib.Path(item)
    key=str(path);result[key]=analyze(path)
    print('ABC_PROBE',key,json.dumps(result[key]),flush=True)
output.write_text(json.dumps(result,ensure_ascii=False,indent=2))
print('ABC_REPORT',output)
