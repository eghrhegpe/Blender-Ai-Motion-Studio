"""Editable breakfast teapot: native lathe meshes, swept solids and exact Boolean cuts.
This is a creative study, not a formal lesson or a fluid/food-safety claim.
"""
import argparse, json, math, sys, time
from pathlib import Path
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ASSET_SCALE=.92 # scale the designed 0.927 L chamber to ~0.72 L at the reference fill plane

def material(name,color,rough=.3,metal=0):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*color,1)
    mat.use_nodes=True
    principled=mat.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value=(*color,1)
    principled.inputs["Roughness"].default_value=rough
    principled.inputs["Metallic"].default_value=metal
    return mat

def mesh_object(name,verts,faces,collection,mats,indices=None):
    mesh=bpy.data.meshes.new(name+" cage");mesh.from_pydata([tuple(ASSET_SCALE*c for c in v) for v in verts],[],faces);mesh.update()
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
    obj=bpy.data.objects.new(name,mesh);collection.objects.link(obj)
    for mat in mats:mesh.materials.append(mat)
    for i,poly in enumerate(mesh.polygons):
        poly.use_smooth=len(poly.vertices)==4
        if indices:poly.material_index=indices[i]
    return obj

def smooth_profile(profile,substeps=3):
    """Monotone cubic radial interpolation along increasing heights.
    The original stations remain exact; flat base/rim steps are preserved.
    """
    out=[]
    slopes=[(b[0]-a[0])/(b[1]-a[1]) if b[1]>a[1] else None
            for a,b in zip(profile,profile[1:])]
    def slope(a,b):
        if a is None or b is None or a*b<=0:return 0.
        return 2*a*b/(a+b)
    for i,(a,b) in enumerate(zip(profile,profile[1:])):
        out.append(a)
        if slopes[i] is None:continue
        d=b[1]-a[1]
        m0=slope(slopes[i-1],slopes[i]) if i else slopes[i]
        m1=slope(slopes[i],slopes[i+1]) if i+1<len(slopes) else slopes[i]
        for k in range(1,substeps):
            t=k/substeps
            r=(2*t**3-3*t*t+1)*a[0]+(t**3-2*t*t+t)*d*m0+(-2*t**3+3*t*t)*b[0]+(t**3-t*t)*d*m1
            out.append((r,a[1]+t*d))
    return out+[profile[-1]]

def lathe(name,profile,collection,mats,n=96,bands=()):
    verts=[(r*math.cos(2*math.pi*j/n),r*math.sin(2*math.pi*j/n),z) for r,z in profile for j in range(n)]
    faces=[];mi=[]
    for i in range(len(profile)-1):
        z=(profile[i][1]+profile[i+1][1])/2
        for j in range(n):
            k=(j+1)%n;faces.append((i*n+j,i*n+k,(i+1)*n+k,(i+1)*n+j))
            mi.append(int(any(a<z<b for a,b in bands)) if len(mats)>1 else 0)
    faces.extend([tuple(reversed(range(n))),tuple(range((len(profile)-1)*n,len(profile)*n))]);mi.extend([0,0])
    return mesh_object(name,verts,faces,collection,mats,mi)

def bezier(p0,p1,p2,p3,t):
    return (1-t)**3*p0+3*(1-t)**2*t*p1+3*(1-t)*t*t*p2+t**3*p3

def sample_curve(points,num):
    p=list(map(Vector,points))
    return [bezier(*p,i/(num-1)) for i in range(num)]

def sweep(name,path,radii,collection,mat,n=48,oval=1):
    verts=[]
    lateral=Vector((0,1,0))
    for i,(p,r) in enumerate(zip(path,radii)):
        tangent=(path[min(i+1,len(path)-1)]-path[max(i-1,0)]).normalized()
        up=tangent.cross(lateral).normalized()
        for j in range(n):
            theta=2*math.pi*j/n
            verts.append(tuple(p+r*math.cos(theta)*lateral+r*oval*math.sin(theta)*up))
    faces=[]
    for i in range(len(path)-1):
        for j in range(n):
            k=(j+1)%n
            faces.append((i*n+j,i*n+k,(i+1)*n+k,(i+1)*n+j))
    faces.extend([tuple(reversed(range(n))),tuple(range((len(path)-1)*n,len(path)*n))])
    return mesh_object(name,verts,faces,collection,[mat])

def boolean(obj,name,op,operand):
    mod=obj.modifiers.new(name,"BOOLEAN");mod.operation=op;mod.solver="EXACT";mod.object=operand
    return mod

def evaluated(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
    me.calc_loop_triangles()
    verts=[ev.matrix_world@v.co for v in me.vertices]
    tris=[tuple(t.vertices) for t in me.loop_triangles]
    bm=bmesh.new();bm.from_mesh(me)
    stats=dict(verts=len(bm.verts),edges=len(bm.edges),faces=len(bm.faces),
               euler=len(bm.verts)-len(bm.edges)+len(bm.faces),
               nonmanifold=sum(not e.is_manifold for e in bm.edges),
               boundary=sum(e.is_boundary for e in bm.edges),volume_m3=bm.calc_volume(signed=True))
    bm.free();ev.to_mesh_clear()
    return verts,tris,stats

def inspect(body,lid,borepath,boremod,cavity_profile):
    bpy.context.view_layer.update()
    verts,tris,stats=evaluated(body);lv,lt,ls=evaluated(lid)
    tree=BVHTree.FromPolygons(verts,tris,all_triangles=True)
    ltree=BVHTree.FromPolygons(lv,lt,all_triangles=True)
    def path_hits(bvh,points):
        hits=[]
        for p,q in zip(points,points[1:]):
            d=q-p
            h=bvh.ray_cast(p,d.normalized(),d.length)[0]
            if h is not None:hits.append(list(h))
        return hits
    # The bore path begins inside the independently carved chamber and ends
    # beyond the spout; test every polyline segment against the evaluated mesh.
    borepath=[p*ASSET_SCALE for p in borepath]
    hits=path_hits(tree,borepath)
    clear=[tree.find_nearest(p)[3] for p in borepath if tree.find_nearest(p)[0] is not None]
    mouth_hits=path_hits(tree,[Vector((0,0,.15))*ASSET_SCALE,Vector((0,0,.024))*ASSET_SCALE])
    boremod.show_viewport=False;bpy.context.view_layer.update()
    nv,nt,_=evaluated(body)
    blocked=path_hits(BVHTree.FromPolygons(nv,nt,all_triangles=True),borepath)
    boremod.show_viewport=True;bpy.context.view_layer.update()
    overlap=tree.overlap(ltree)
    # Integrated volume of the designed cavity profile below 88 mm,
    # not a simulated pour or a calibrated usable capacity.
    volume=0.
    for (r0,z0),(r1,z1) in zip(cavity_profile,cavity_profile[1:]):
        if z0>=.088:break
        if z1==z0:continue
        h=min(z1,.088)-z0; r2=r0+(r1-r0)*h/(z1-z0)
        volume+=math.pi*h*(r0*r0+r0*r2+r2*r2)/3
    allv=verts+lv
    return dict(body=stats,lid=ls,body_lid_bvh_overlap_candidates=len(overlap),
                spout_centerline_intersection_count=len(hits),unbored_negative_control_intersection_count=len(blocked),
                mouth_centerline_intersection_count=len(mouth_hits),minimum_centerline_surface_clearance_mm=min(clear)*1000,
                designed_cavity_below_fill_plane_ml=volume*ASSET_SCALE**3*1e6,fill_plane_mm=88*ASSET_SCALE,
                bounds_mm=[[min(v[k] for v in allv)*1000 for k in range(3)],[max(v[k] for v in allv)*1000 for k in range(3)]])

def camera(scene,name,loc,target,scale):
    data=bpy.data.cameras.new(name);cam=bpy.data.objects.new(name,data);scene.collection.objects.link(cam)
    cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
    data.type="ORTHO";data.ortho_scale=scale;data.clip_end=100;scene.camera=cam
    return cam

def area(scene,name,loc,target,power,size,color):
    data=bpy.data.lights.new(name,"AREA");data.energy=power;data.shape="DISK";data.size=size;data.color=color
    lamp=bpy.data.objects.new(name,data);scene.collection.objects.link(lamp);lamp.location=loc
    lamp.rotation_euler=(Vector(target)-lamp.location).to_track_quat("-Z","Y").to_euler()

def render_previews(scene,out,lid,knob):
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.resolution_x=540;scene.render.resolution_y=400;scene.render.resolution_percentage=100
    sh=scene.display.shading;sh.light="STUDIO";sh.color_type="MATERIAL";sh.show_cavity=True;sh.cavity_type="BOTH"
    sh.show_shadows=True;sh.show_object_outline=True;scene.display.render_aa="8"
    scene.render.image_settings.file_format="PNG"
    cam=camera(scene,"Study camera",(.25,-.43,.24),(0,0,.06),.29)
    for name,position,target,opened in [
        ("shape",(.25,-.43,.24),(0,0,.06),False),
        ("open",(.24,-.33,.41),(0,0,.085),True),
        ("spout",(.40,-.12,.20),(.025,0,.065),False)]:
        cam.location=position;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
        lid.location.z=.065 if opened else 0
        scene.render.filepath=str(out/(name+".png"));bpy.ops.render.render(write_still=True)
    lid.location.z=0

def hero(scene,out):
    # Product shot separate from the reusable asset file.
    bpy.ops.mesh.primitive_plane_add(size=2,location=(0,0,-.0002))
    bpy.context.object.data.materials.append(material("Studio charcoal limestone",(.065,.072,.075),.64))
    camera(scene,"Product camera",(.24,-.39,.23),(0,0,.059),.29)
    for name,loc,power,size,color in [
        ("Key",(-.22,-.25,.42),10,.32,(1,.89,.73)),
        ("Fill",(.28,-.03,.28),4.5,.24,(.78,.89,1)),
        ("Rim",(.03,.28,.35),10,.28,(1,.94,.86))]:
        area(scene,name,loc,(0,0,.055),power,size,color)
    scene.world=bpy.data.worlds.new("Studio");scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(.25,.27,.30,1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value=.20
    scene.view_settings.exposure=-.8
    scene.render.engine="CYCLES";scene.cycles.samples=48;scene.cycles.use_denoising=False;scene.cycles.use_adaptive_sampling=True;scene.cycles.adaptive_threshold=.06
    scene.render.resolution_x=800;scene.render.resolution_y=700;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/"hero.png")
    bpy.ops.render.render(write_still=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--preview",action="store_true");parser.add_argument("--hero",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:]);out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    t=time.perf_counter();bpy.ops.wm.read_factory_settings(use_empty=True);bpy.context.preferences.filepaths.save_version=0
    scene=bpy.context.scene
    collection=bpy.data.collections.new("Breakfast teapot");scene.collection.children.link(collection)
    operations=bpy.data.collections.new("Tea construction solids");collection.children.link(operations)
    root=bpy.data.objects.new("TeaPot_Root",None);collection.objects.link(root)
    ivory=material("Warm ivory porcelain",(.78,.69,.53),.24)
    sage=material("Sage celadon glaze",(.18,.35,.29),.26)
    wood=material("Honey walnut knob",(.22,.09,.035),.42)
    # Three original profile operators: outer vessel, independently designed
    # hollow, and lid. Dimensions in meters, no external geometry imports.
    outer=[(.038,0),(.047,0),(.049,.002),(.052,.005),(.057,.010),(.063,.020),(.067,.033),(.069,.047),(.0685,.060),(.065,.073),(.059,.083),(.052,.090),(.046,.094),(.046,.097),(.047,.099),(.045,.100)]
    cavity=[(.034,.006),(.044,.006),(.049,.009),(.055,.015),(.060,.024),(.063,.035),(.065,.047),(.0645,.060),(.061,.072),(.055,.082),(.048,.090),(.041,.094),(.041,.101),(.041,.105),(.042,.110)]
    body=lathe("Teapot ceramic body",smooth_profile(outer),collection,[ivory,sage],bands=((.002,.010),(.095,.0995)))
    inner=lathe("Cavity operand",smooth_profile(cavity),operations,[ivory])
    path=sample_curve([(.043,0,.055),(.081,0,.052),(.105,0,.090),(.136,0,.117)],24)
    spout=sweep("Spout solid",path,[.017-.006*i/23 for i in range(24)],operations,ivory,n=64)
    # Extend the bore along end tangents; centers match the outer sweep.
    borepath=[path[0]-(path[1]-path[0]).normalized()*.017]+path+[path[-1]+(path[-1]-path[-2]).normalized()*.006]
    radii=[.011]+[.011-.004*i/23 for i in range(24)]+[.007]
    bore=sweep("Spout bore operand",borepath,radii,operations,ivory,n=64)
    hp=sample_curve([(-.043,0,.080),(-.122,0,.105),(-.139,0,.012),(-.049,0,.025)],28)
    handle=sweep("Handle solid",hp,[.0072]*28,operations,ivory,n=40,oval=1.12)
    boolean(body,"01 fuse curved hollow-spout exterior","UNION",spout)
    boolean(body,"02 fuse ceramic handle","UNION",handle)
    boolean(body,"03 open inner chamber","DIFFERENCE",inner)
    boremod=boolean(body,"04 carve connected spout passage","DIFFERENCE",bore)
    lidprofile=[(.006,.108),(.021,.107),(.031,.105),(.035,.102),(.035,.093),(.039,.093),(.039,.1002),(.045,.1002),(.048,.1018),(.048,.104),(.046,.106),(.041,.1085),(.033,.1115),(.022,.114),(.012,.115),(.006,.115)]
    lid=lathe("Independent locating lid",lidprofile,collection,[sage],n=96)
    knob=lathe("Walnut grip",[(.005,.1145),(.007,.115),(.010,.117),(.012,.120),(.011,.123),(.008,.125),(.004,.126),(.001,.126)],collection,[wood],n=64)
    for ob in [body,lid,inner,spout,bore,handle]:ob.parent=root
    knob.parent=lid # one editable lid transform moves its handle, too
    for ob in (inner,spout,bore,handle):ob.hide_render=True;ob.hide_set(True);ob.display_type="WIRE"
    bpy.context.view_layer.update()
    report=inspect(body,lid,borepath,boremod,smooth_profile(cavity))
    grip_before=knob.matrix_world.translation.copy()
    lid.location.z=.065;bpy.context.view_layer.update()
    report["lid_lift_mm"]=65.0
    report["grip_follow_error_mm"]=abs((knob.matrix_world.translation-grip_before).z-.065)*1000
    assert report["grip_follow_error_mm"]<.001
    lid.location.z=0;bpy.context.view_layer.update()
    report["native_build_geometry_and_checks_s"]=time.perf_counter()-t
    report["body_lid_nominal_seating_clearance_axial_mm"]=.2*ASSET_SCALE
    report["material"]="ivory porcelain / celadon / walnut"
    report["source_knowledge"]=["Goblet profile and hollow cavity","Mug native handle and ring topology","Tap curved sweep","K1/K2 rigid placement and contact checks"]
    assert report["body"]["nonmanifold"]==0 and report["lid"]["nonmanifold"]==0,report
    assert report["spout_centerline_intersection_count"]==0 and report["unbored_negative_control_intersection_count"]>0,report
    assert report["mouth_centerline_intersection_count"]==0 and report["body_lid_bvh_overlap_candidates"]==0,report
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    body.select_set(True);bpy.context.view_layer.objects.active=body
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                r=area.spaces.active.region_3d
                r.view_location=(0,0,.055);r.view_distance=.34
                r.view_rotation=Vector((.23,-.43,.18)).to_track_quat("Z","Y")
                r.view_perspective="ORTHO"
                area.spaces.active.shading.color_type="MATERIAL"
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"breakfast-teapot.blend"))
    print("TEAPOT",json.dumps(report),flush=True)
    if args.preview:render_previews(scene,out,lid,knob)
    if args.hero:hero(scene,out)

if __name__=="__main__":main()
