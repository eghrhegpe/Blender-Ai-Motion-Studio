"""Append the generated formal tray model to the unchanged K2 room, no modeling."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy
from mathutils import Vector,Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parent))
from sink_study import world_mesh,extent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kitchen",type=Path,required=True)
    p.add_argument("--tray",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--no-render",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(a.kitchen))
    sc=bpy.context.scene
    cup=bpy.data.objects["Cup 1"]
    table=bpy.data.objects["Dining table top"]
    with bpy.data.libraries.load(str(a.tray),link=False) as (src,dst):dst.objects=src.objects
    source=[o for o in dst.objects if o and o.type=="MESH"]
    if len(source)!=1:raise ValueError("Expected one native tray mesh")
    tray=source[0]
    bpy.context.collection.objects.link(tray)
    bpy.context.view_layer.update()
    vs,tris=world_mesh(tray)
    origin=(cup.location.x,cup.location.y,extent(table)[1][2]-min(v[2] for v in vs))
    mat=Matrix.Translation(origin)@Matrix.Rotation(math.radians(15),4,'Z')
    tray.matrix_world=mat@tray.matrix_world
    bpy.context.view_layer.update()
    after,at=world_mesh(tray)
    # A rigid placement of the actual generated model, no vertex rewriting.
    maxerror=max((Vector(q)-mat@Vector(p)).length for p,q in zip(vs,after))
    assert tris==at and maxerror<1e-6
    bvh=BVHTree.FromPolygons(after,at,all_triangles=True)
    hit=bvh.ray_cast((cup.location.x,cup.location.y,origin[2]+.1),(0,0,-1))[0]
    assert hit is not None
    cupmesh=[o for o in cup.children if o.type=="MESH"]
    beforecup=min(extent(o)[0][2] for o in cupmesh)
    cup.location.z+=hit.z-beforecup
    bpy.context.view_layer.update()
    # Direct contact at supporting planes in actual evaluated geometry.
    gap=min(extent(o)[0][2] for o in cupmesh)-hit.z
    assert abs(gap)<1e-6
    report=dict(tray_source_sha256=hashlib.sha256(a.tray.read_bytes()).hexdigest(),
                kitchen_source_sha256=hashlib.sha256(a.kitchen.read_bytes()).hexdigest(),
                rigid_reuse_vertex_error_m=maxerror,tray_table_gap_m=min(p[2] for p in after)-extent(table)[1][2],
                cup_support_gap_m=gap,source_vertex_count=len(vs))
    # Separate detail camera, original room and materials stay editable.
    bpy.ops.object.camera_add(location=(-1.95,-1.72,1.59))
    cam=bpy.context.object;cam.name="Breakfast detail camera"
    cam.rotation_euler=(Vector((-1.01,-.65,.81))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.lens=49;sc.camera=cam
    sc.render.resolution_x=960;sc.render.resolution_y=760;sc.render.resolution_percentage=100
    sc.cycles.samples=48;sc.cycles.use_adaptive_sampling=True;sc.cycles.adaptive_threshold=.05
    sc.render.image_settings.file_format="PNG";sc.render.filepath=str(a.out/"breakfast-detail.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out/"morning-kitchen-tray.blend"))
    if not a.no_render:bpy.ops.render.render(write_still=True)
    (a.out/"placement.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)
if __name__=="__main__":main()
