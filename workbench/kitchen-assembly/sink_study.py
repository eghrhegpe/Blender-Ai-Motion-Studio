"""K1 native Blender experiment: reuse actual tap replay, resize only cabinet.
Run from repository root: blender -b -t 2 -P ... -- --tap ... --out ...
Research scene, not a fabrication drawing or dependency of the course engine.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from assembly_contract import measure_relations

Z = .91
Y = -.04
T = .018

def material(name, rgb, rough=.4, metal=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    return m

def mesh(name, vertices, faces, material_):
    m = bpy.data.meshes.new(name)
    m.from_pydata(vertices, [], faces)
    m.update()
    bm = bmesh.new()
    bm.from_mesh(m)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(material_)
    return o

def box(name, center, size, m, bevel=0):
    v = [(x*size[0]/2, y*size[1]/2, z*size[2]/2) for x,y,z in
         [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]
    o = mesh(name, v, [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)], m)
    o.location = center
    if bevel:
        b = o.modifiers.new("Edge relief", "BEVEL")
        b.width, b.segments = bevel, 3
        o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return o

def rr(a,b,r,z,y=Y):
    return [(sx*(a-r)+r*math.cos(math.radians(start+i*90/8)),
             y+sy*(b-r)+r*math.sin(math.radians(start+i*90/8)), z)
            for sx,sy,start in [(1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)]
            for i in range(9)]

def circle(r,z,n=36):
    # Same CCW angular ordering as rounded rectangle; drain at bowl center.
    return [(r*math.cos(math.atan2(y-Y,x)),Y+r*math.sin(math.atan2(y-Y,x)),z)
            for x,y,_ in rr(.2,.13,.035,z)]

def ring_solid(name,rings,m):
    n=len(rings[0])
    assert all(len(r)==n for r in rings)
    return mesh(name,[p for r in rings for p in r],
                [(i*n+j,i*n+(j+1)%n,((i+1)%len(rings))*n+(j+1)%n,((i+1)%len(rings))*n+j)
                 for i in range(len(rings)) for j in range(n)],m)

def world_mesh(o):
    g=bpy.context.evaluated_depsgraph_get()
    e=o.evaluated_get(g)
    m=e.to_mesh()
    try:
        m.calc_loop_triangles()
        return ([tuple(e.matrix_world @ v.co) for v in m.vertices],
                [tuple(t.vertices) for t in m.loop_triangles])
    finally:
        e.to_mesh_clear()

def extent(o):
    v,_=world_mesh(o)
    return [[min(p[i] for p in v) for i in range(3)],[max(p[i] for p in v) for i in range(3)]]

def sig(o):
    v,t=world_mesh(o)
    # Coordinates in world space + triangle order; no cosmetic name dependence.
    return hashlib.sha256(json.dumps([v,t],separators=(",",":")).encode()).hexdigest()

def measure(objs, relations):
    bpy.context.view_layer.update()
    return measure_relations(relations,{o.name:world_mesh(o) for o in objs})

def assert_close(value, goal, tol=.00005):
    if abs(value-goal)>tol:
        raise AssertionError((value,goal,tol))

def make(tap,width):
    bpy.ops.wm.open_mainfile(filepath=str(tap))
    sc=bpy.context.scene
    # Replay result is the real six-piece source; do not reconstruct the tap.
    faucet=[o for o in sc.objects if o.type=="MESH"]
    if len(faucet)!=6 or "底座" not in {o.name for o in faucet}:
        raise ValueError("Expected six objects from the native tap course")
    xf=Matrix.Translation((0,.235,Z)) @ Matrix.Rotation(-math.pi/2,4,"Z")
    for o in faucet:
        o.matrix_world=xf @ o.matrix_world
    wood=material("Warm oak",(.35,.19,.085),.48)
    navy=material("Deep pine",(.035,.13,.115),.43)
    inner=material("Natural birch",(.48,.33,.17),.55)
    stone=material("Ivory quartz",(.75,.71,.62),.3)
    steel=material("Brushed steel",(.56,.61,.64),.26,.82)
    dark=material("Graphite",(.055,.065,.062),.3,.4)
    white=material("Warm wall",(.67,.60,.49),.8)
    # Source geometry is editable native meshes; preserve material/geometry.
    left=box("Carcass left",(-width/2+T/2,0,.49),(T,.60,.76),inner)
    right=box("Carcass right",(width/2-T/2,0,.49),(T,.60,.76),inner)
    bottom=box("Carcass bottom",(0,0,.119),(width-2*T,.60,T),inner)
    back=box("Carcass back",(0,.291,.499),(width-2*T,T,.742),inner)
    toe=box("Recessed plinth",(0,.008,.055),(width-.08,.52,.11),navy,.002)
    counter=ring_solid("Quartz worktop",[
        rr(width/2+.02,.325,.012,Z,0),
        rr(.29,.20,.038,Z),
        rr(.29,.20,.038,Z-.04),
        rr(width/2+.02,.325,.012,Z-.04,0)],stone)
    b=counter.modifiers.new("Rounded edge","BEVEL"); b.width=.002;b.segments=3
    counter.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    sink=ring_solid("Sink with drain opening",[
        circle(.023,Z-.188),rr(.235,.148,.045,Z-.188),
        rr(.272,.182,.043,Z-.155),rr(.277,.187,.043,Z+.003),
        rr(.309,.218,.044,Z+.003),rr(.309,.218,.044,Z),
        rr(.280,.190,.043,Z),rr(.275,.185,.043,Z-.155),
        rr(.238,.151,.045,Z-.191),circle(.023,Z-.191)],steel)
    drain=ring_solid("Drain tailpiece",[
        circle(.0228,Z-.188),circle(.0228,.28),circle(.028,.28),circle(.028,Z-.191)],dark)
    doors=[]; handles=[]
    for side in (-1,1):
        # Front gap 4 mm, independent hinges; width change alters panel only.
        hinge=bpy.data.objects.new("Hinge L" if side<0 else "Hinge R",None)
        bpy.context.collection.objects.link(hinge)
        hinge.location=(side*(width/2-.004),-.306,.12)
        d=box("Door L" if side<0 else "Door R",(0,0,0),
              (width/2-.006,.020,.735),navy,.002)
        d.parent=hinge
        d.location=(-side*(width/2-.006)/2,-.010,.375)
        h=box("Pull L" if side<0 else "Pull R",(0,0,0),(.012,.026,.155),steel,.004)
        h.parent=d
        h.location=(-side*(width/4-.047),-.020,.13)
        doors.append((hinge,d));handles.append(h)
    floor=box("Stage floor",(0,0,-.03),(5,5,.06),white)
    wall=box("Stage wall",(0,.56,1.5),(5,.10,3),white)
    splash=box("Oak splashback",(0,.302,1.03),(width+.04,.025,.24),wood,.003)
    bpy.context.view_layer.update()
    return dict(scene=sc,faucet=faucet,left=left,right=right,bottom=bottom,back=back,
                counter=counter,sink=sink,drain=drain,doors=doors,handles=handles)

def resize_cabinet(a, old, new):
    """Native local edit: move sides/hinges, resize board X only, leave opening fixed."""
    delta = (new-old)/2
    for key,side in (("left",-1),("right",1)):
        a[key].location.x += side*delta
    # Panels are local, centered native meshes. X resize does not touch thickness/depth.
    for obj,old_span,new_span in [
        (a["bottom"],old-2*T,new-2*T),(a["back"],old-2*T,new-2*T),
        (bpy.data.objects["Recessed plinth"],old-.08,new-.08),
        (bpy.data.objects["Oak splashback"],old+.04,new+.04)]:
        for v in obj.data.vertices: v.co.x *= new_span/old_span
        obj.data.update()
    for v in a["counter"].data.vertices:
        # Only outer rings (0 and 3); preserve exact cutout and bevel dimensions.
        if v.index//36 in (0,3):
            v.co.x += math.copysign(delta,v.co.x)
    a["counter"].data.update()
    for (h,d),pull,side in zip(a["doors"],a["handles"],(-1,1)):
        h.location.x += side*delta
        d.location.x = -side*(new/2-.006)/2
        for v in d.data.vertices: v.co.x *= (new/2-.006)/(old/2-.006)
        d.data.update()
        pull.location.x = -side*(new/4-.047)
    bpy.context.view_layer.update()

def verify(a,width,negative=False):
    bpy.context.view_layer.update()
    names=("left","right","bottom","back","counter","sink","drain")
    b={n:extent(a[n]) for n in names}
    assert_close(b["right"][1][0]-b["left"][0][0],width)
    for side in ("left","right"):
        assert_close(b[side][1][0]-b[side][0][0],T)
    assert_close(b["bottom"][1][2]-b["bottom"][0][2],T)
    assert_close(b["counter"][1][2]-b["counter"][0][2],.04)
    base=next(o for o in a["faucet"] if o.name=="底座")
    aerator=next(o for o in a["faucet"] if o.name=="起泡器")
    rel=[dict(objects=[base.name,a["counter"].name],type="contact",tol=.0002),
         dict(objects=[a["sink"].name,a["counter"].name],type="contact",tol=.0002),
         dict(objects=[a["sink"].name,a["drain"].name],type="contact",tol=.0005),
         dict(objects=[a["left"].name,a["counter"].name],type="contact",tol=.0002)]
    objs=[base,a["counter"],a["sink"],a["drain"],a["left"]]
    if negative:
        base.location.z+=.012
        bad=measure(objs,rel)
        base.location.z-=.012
        assert not bad[0]["ok"] and bad[0]["distance"]>.010
    # Evaluate the exact native cutout control rings, not just the bowl bounds.
    hole=[tuple(a["counter"].matrix_world @ v.co) for v in a["counter"].data.vertices
          if v.index//36 in (1,2)]
    assert_close(max(v[0] for v in hole)-min(v[0] for v in hole),.58)
    assert_close(max(v[1] for v in hole)-min(v[1] for v in hole),.40)
    hole_sha=hashlib.sha256(json.dumps(hole,separators=(",",":")).encode()).hexdigest()
    rows=measure(objs,rel)
    assert all(r["ok"] for r in rows),rows
    # Exact actual evaluated outlet projection in bowl's rectangular central interior.
    ae=extent(aerator); x=(ae[0][0]+ae[1][0])/2; y=(ae[0][1]+ae[1][1])/2
    assert abs(x)<.235 and abs(y-Y)<.148 and ae[0][2]>Z
    # Aperture is a real hole: vertical BVH ray at two points, no worktop across inlet.
    cv,ct=world_mesh(a["counter"])
    cb=BVHTree.FromPolygons(cv,ct,all_triangles=True)
    assert cb.ray_cast((0,Y,Z+.1),(0,0,-1),.2)[0] is None
    assert cb.ray_cast((0,.235,Z+.1),(0,0,-1),.2)[0] is not None
    sv,st=world_mesh(a["sink"])
    sb=BVHTree.FromPolygons(sv,st,all_triangles=True)
    assert sb.ray_cast((0,Y,Z+.1),(0,0,-1),.5)[0] is None
    assert sb.ray_cast((.10,Y,Z+.1),(0,0,-1),.5)[0] is not None
    # Door swept samples: check against carcass, each other and sink, exact surface
    # triangle intersections; not a continuous physical hinge/handle guarantee.
    obstructions=[a[x] for x in ("left","right","bottom","back","sink","counter","drain")]
    def tree(o):
        v,t=world_mesh(o);return BVHTree.FromPolygons(v,t,all_triangles=True)
    static=[tree(o) for o in obstructions]
    worst=0
    for angle in range(0,96,5):
        for (hinge,_),side in zip(a["doors"],(-1,1)):
            hinge.rotation_euler.z=math.radians(side*angle)
        bpy.context.view_layer.update()
        dtrees=[tree(d) for _,d in a["doors"]]
        htrees=[tree(h) for h in a["handles"]]
        hits=sum(len(t.overlap(s)) for t in dtrees+htrees for s in static)
        hits+=len(dtrees[0].overlap(dtrees[1]))+len(htrees[0].overlap(htrees[1]))
        hits+=len(dtrees[0].overlap(htrees[1]))+len(dtrees[1].overlap(htrees[0]))
        worst=max(worst,hits)
    for h,_ in a["doors"]: h.rotation_euler.z=0
    bpy.context.view_layer.update()
    assert worst==0, worst
    return dict(width_m=width,carcass_thickness_m=T,worktop_thickness_m=.04,
                measured_bounds=b,cutout_control_sha256=hole_sha,relations=rows,door_samples=20,max_door_overlap_pairs=worst,
                outlet_xy=[x,y],fixed_hashes={o.name:sig(o) for o in [*a["faucet"],a["sink"],a["drain"]]},
                floating_tap_negative_mm=bad[0]["distance"]*1000 if negative else None)

def camera(a,output,open_doors=False):
    sc=a["scene"]
    if open_doors:
        for (h,_),side in zip(a["doors"],(-1,1)):
            h.rotation_euler.z=math.radians(side*65)
    if sc.camera:
        for ob in list(sc.objects):
            if ob.type in ("CAMERA","LIGHT"):
                bpy.data.objects.remove(ob,do_unlink=True)
    bpy.ops.object.camera_add(location=(1.65,-2.65,1.95))
    cam=bpy.context.object
    cam.rotation_euler=(Vector((0,0,.66))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=2.05
    sc.camera=cam
    for loc,power,size in [((-1.6,-2.1,3),480,3),((1.8,-.4,2.4),280,2),((0,1,2.2),180,1.5)]:
        bpy.ops.object.light_add(type="AREA",location=loc)
        ob=bpy.context.object;ob.data.energy=power;ob.data.shape="DISK";ob.data.size=size
        ob.rotation_euler=(Vector((0,0,.6))-ob.location).to_track_quat("-Z","Y").to_euler()
    sc.render.engine="CYCLES";sc.cycles.samples=48;sc.cycles.use_denoising=False
    sc.render.resolution_x=800;sc.render.resolution_y=720;sc.render.resolution_percentage=100
    if sc.world is None: sc.world=bpy.data.worlds.new("Studio environment")
    sc.world.color=(.22,.22,.22)
    sc.render.image_settings.file_format="PNG";sc.render.filepath=str(output)
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    for h,_ in a["doors"]: h.rotation_euler.z=0
    bpy.context.view_layer.update()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--tap",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--no-render",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    args.out.mkdir(parents=True,exist_ok=False)
    reports=[]
    a=make(args.tap,.90)
    for w in (.90,1.05):
        if reports:
            resize_cabinet(a,.90,1.05)
        r=verify(a,w,negative=True)
        if reports:
            assert r["fixed_hashes"]==reports[0]["fixed_hashes"]
            assert r["cutout_control_sha256"]==reports[0]["cutout_control_sha256"]
        if not args.no_render:
            camera(a,args.out/f"cabinet-{int(w*1000)}.png",open_doors=w>1)
        file=args.out/f"cabinet-{int(w*1000)}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(file))
        # Second case is an in-place edit of the first, not a rebuilt assembly.
        r["native_objects"] = sorted(o.name for o in a["scene"].objects if o.type=="MESH")
        reports.append(r)
    for r in reports:
        bpy.ops.wm.open_mainfile(filepath=str(args.out/f"cabinet-{int(r['width_m']*1000)}.blend"))
        o=bpy.data.objects
        assert {name:sig(o[name]) for name in r["fixed_hashes"]}==r["fixed_hashes"]
        restored=dict(faucet=[o[name] for name in r["fixed_hashes"]
                             if name not in ("Sink with drain opening","Drain tailpiece")],
                      left=o["Carcass left"],right=o["Carcass right"],
                      bottom=o["Carcass bottom"],back=o["Carcass back"],
                      counter=o["Quartz worktop"],sink=o["Sink with drain opening"],
                      drain=o["Drain tailpiece"],doors=[(o["Hinge "+s],o["Door "+s]) for s in "LR"],
                      handles=[o["Pull "+s] for s in "LR"])
        replay=verify(restored,r["width_m"])
        assert replay["fixed_hashes"]==r["fixed_hashes"]
        assert replay["cutout_control_sha256"]==r["cutout_control_sha256"]
        r["reopen_hashes_match"]=True
        r["reopen_assembly_pass"]=True
    assert reports[0]["native_objects"]==reports[1]["native_objects"]
    (args.out/"report.json").write_text(json.dumps(dict(blender=bpy.app.version_string,
        tap_sha256=hashlib.sha256(args.tap.read_bytes()).hexdigest(),cases=reports),indent=2),encoding="utf8")
    print("K1 PASS")
if __name__=="__main__":
    main()
