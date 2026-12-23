"""Rigidly place the independently created native teapot in K2; do not remodel."""
import argparse, hashlib, json, math, sys, time
from pathlib import Path
import bpy
from mathutils import Matrix,Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"engine"))
from sink_study import world_mesh,extent
from geometry_math import triangles_intersect

def bbox(v):
    return [[min(p[k] for p in v) for k in range(3)],[max(p[k] for p in v) for k in range(3)]]
def aabb_overlap(a,b):
    return all(a[0][k]<=b[1][k] and b[0][k]<=a[1][k] for k in range(3))
def match(a,b):
    kd=KDTree(len(a))
    for i,p in enumerate(a):kd.insert(Vector(p),i)
    kd.balance()
    return max(kd.find(Vector(p))[2] for p in b)
def crossings(a,b):
    v,t=a;w,u=b
    if not aabb_overlap(bbox(v),bbox(w)):return 0
    av=BVHTree.FromPolygons(v,t,all_triangles=True);bv=BVHTree.FromPolygons(w,u,all_triangles=True)
    return sum(triangles_intersect(tuple(v[k] for k in t[i]),tuple(w[k] for k in u[j])) for i,j in av.overlap(bv))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kitchen",type=Path,required=True);p.add_argument("--teapot",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--no-render",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(a.kitchen.resolve()))
    scene=bpy.context.scene;table=bpy.data.objects["Dining table top"]
    old_meshes=[o for o in scene.objects if o.type=="MESH" and not o.hide_render]
    # Append the entire independently authored collection, including the hidden
    # original Boolean operands and parent relationships (all remain editable).
    with bpy.data.libraries.load(str(a.teapot.resolve()),link=False) as (src,dst):
        assert "Breakfast teapot" in src.collections
        dst.collections=["Breakfast teapot"]
    c=dst.collections[0];scene.collection.children.link(c)
    for ob in c.all_objects:
        if ob.name in ("Cavity operand","Spout solid","Spout bore operand","Handle solid"):
            ob.hide_set(True);ob.hide_render=True
    root=bpy.data.objects["TeaPot_Root"]
    visible=[bpy.data.objects[n] for n in ("Teapot ceramic body","Independent locating lid","Walnut grip")]
    bpy.context.view_layer.update()
    original={o.name:world_mesh(o) for o in visible}
    lo,hi=extent(table);top=hi[2]
    # Place beside (not inside) the 322mm breakfast tray. Spout is angled toward
    # the tray; the existing cups, flowers, furniture and materials are untouched.
    baseline_min=min(p[2] for v,t in original.values() for p in v)
    transform=Matrix.Translation((-.725,-.925,top-baseline_min))@Matrix.Rotation(math.radians(150),4,"Z")
    root.matrix_world=transform@root.matrix_world
    bpy.context.view_layer.update()
    placed={o.name:world_mesh(o) for o in visible}
    errors={}
    for name,(v,t) in original.items():
        w,u=placed[name];expected=[transform@Vector(p) for p in v]
        errors[name]={"vertices":[len(v),len(w)],"triangles":[len(t),len(u)],
                      "two_way_vertex_error_m":max(match(expected,w),match(w,expected))}
        assert len(v)==len(w) and errors[name]["two_way_vertex_error_m"]<2e-6,errors[name]
    placed_box=bbox([q for v,t in placed.values() for q in v])
    assert all(lo[k]<placed_box[0][k] and placed_box[1][k]<hi[k] for k in (0,1)),placed_box
    gap=placed_box[0][2]-top;assert abs(gap)<1e-6,gap
    nearby={}
    for other in old_meshes:
        if other==table:continue
        # Exact candidate verification only for objects whose evaluated bounds
        # intersect the teapot's total world-space bounds.
        if not aabb_overlap(extent(other),placed_box):continue
        geo=world_mesh(other)
        n=sum(crossings(pot,geo) for pot in placed.values())
        nearby[other.name]=n
    assert all(n==0 for n in nearby.values()),nearby
    report=dict(kitchen_source_sha256=hashlib.sha256(a.kitchen.read_bytes()).hexdigest(),
                teapot_source_sha256=hashlib.sha256(a.teapot.read_bytes()).hexdigest(),
                bounds_m=placed_box,support_gap_m=gap,rigid_vertex_match=errors,
                nearby_cross_triangle_pairs=nearby,placement_seconds=time.perf_counter()-start)
    # Reopen test with the actual saved, fully editable room, not just the source.
    bpy.ops.object.camera_add(location=(-1.63,-1.58,1.33))
    cam=bpy.context.object;cam.name="Breakfast tea camera";cam.rotation_euler=(Vector((-.91,-.76,.85))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.lens=52;scene.camera=cam
    scene.render.resolution_x=900;scene.render.resolution_y=700;scene.render.resolution_percentage=100
    scene.render.engine="CYCLES";scene.cycles.samples=36;scene.cycles.use_denoising=False;scene.cycles.use_adaptive_sampling=True;scene.cycles.adaptive_threshold=.06
    scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/"breakfast-tea.png")
    bpy.context.preferences.filepaths.save_version=0
    asset=out/"morning-kitchen-teapot.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(asset))
    bpy.ops.wm.open_mainfile(filepath=str(asset));scene=bpy.context.scene
    report["reopen_vertex_error_m"]={}
    for name,(v,t) in placed.items():
        w,u=world_mesh(bpy.data.objects[name]);err=max(match(v,w),match(w,v))
        report["reopen_vertex_error_m"][name]=err;assert err<2e-6
    (out/"placement.json").write_text(json.dumps(report,indent=2)+"\n")
    print("PLACED",json.dumps(report),flush=True)
    if not a.no_render:
        t=time.perf_counter();bpy.ops.render.render(write_still=True)
        report["render_seconds"]=time.perf_counter()-t
        (out/"placement.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
