"""Inspect the evaluated, editable teapot; exact triangle-pair audit on shared engine primitives."""
import argparse, json, sys, time
from pathlib import Path
import bpy, bmesh
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"engine"))
from geometry_math import triangles_intersect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--model",type=Path,required=True);p.add_argument("--out",type=Path);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(a.model.resolve()))
    checks={}
    for name in ("Teapot ceramic body","Independent locating lid","Walnut grip"):
        t0=time.perf_counter()
        ob=bpy.data.objects[name];ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();m.calc_loop_triangles()
        v=[tuple(ev.matrix_world@x.co) for x in m.vertices];tr=[tuple(x.vertices) for x in m.loop_triangles]
        deg=sum(x.area<1e-12 for x in m.loop_triangles)
        tree=BVHTree.FromPolygons(v,tr,all_triangles=True)
        hits=sum(triangles_intersect(tuple(v[k] for k in tr[i]),tuple(v[k] for k in tr[j])) for i,j in tree.overlap(tree) if i<j and not (set(tr[i])&set(tr[j])))
        bm=bmesh.new();bm.from_mesh(m);nonman=sum(not e.is_manifold for e in bm.edges);bm.free();ev.to_mesh_clear()
        checks[name]=dict(triangles=len(tr),tiny_triangles_below_1e_12m2=deg,nonmanifold_edges=nonman,nonadjacent_surface_intersections=hits,seconds=time.perf_counter()-t0)
    if a.out:
        with a.out.open("x",encoding="utf8") as f:json.dump(checks,f,indent=2)
    print(json.dumps(checks,ensure_ascii=False,indent=2))
    if any(s["nonmanifold_edges"] or s["nonadjacent_surface_intersections"] for s in checks.values()):raise SystemExit(1)

if __name__=="__main__":main()
